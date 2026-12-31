import logging, re
from datetime import datetime, timezone
from .audit import AuditLog
from .errors import ValidationError, NotFoundError, ConflictError
from .models import Supplier, Product, Batch, CustodyEvent, Recall, now_iso
from .qr_payload import make_payload, verify_payload
from .scoring import supplier_score
from .store import JsonStore
log=logging.getLogger("supply_chain")
EVENT_TYPES={"manufactured","quality_check","shipped","received","stored","delivered","returned","destroyed"}
# Allowed next custody states; terminal states have no outgoing transitions.
TRANSITIONS={"registered":{"manufactured","quality_check"},"manufactured":{"quality_check","shipped","stored"},
 "quality_check":{"shipped","stored","destroyed"},"shipped":{"received"},"received":{"stored","shipped","delivered"},
 "stored":{"shipped","delivered","destroyed"},"delivered":{"returned"},"returned":{"stored","destroyed"},"destroyed":set()}
EMAIL=re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
def req(d,*fields):
    if not isinstance(d,dict): raise ValidationError("request body must be a JSON object")
    for f in fields:
        if d.get(f) in (None,""): raise ValidationError(f"missing required field: {f}")
def req_str(d,f):
    v=d.get(f)
    if not isinstance(v,str) or not v.strip(): raise ValidationError(f"{f} must be a non-empty string")
    return v.strip()
def req_int(v,f):
    if isinstance(v,bool) or not isinstance(v,int):
        # accept integral strings from CLI-ish callers, reject 1.5 truncation
        try:
            if str(v).strip()!=str(int(str(v).strip())): raise ValueError
            return int(str(v).strip())
        except (TypeError,ValueError): raise ValidationError(f"{f} must be a whole number")
    return v
def parse_dt(v,field):
    try: dt=datetime.fromisoformat(str(v).replace("Z","+00:00"))
    except ValueError: raise ValidationError(f"invalid ISO-8601 datetime for {field}: {v}")
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
class TraceabilityService:
    def __init__(self,store=None,qr_secret="dev-only-change-me",qr_ttl_seconds=31536000):
        self.store=store or JsonStore(); self.qr_secret=qr_secret; self.qr_ttl=qr_ttl_seconds
        self.audit=AuditLog(self.store.data["audit"])
    def _persist(self):
        self.store.data["audit"]=self.audit.entries; self.store.save()
    def _get(self,coll,key,label):
        v=self.store.data[coll].get(key)
        if not v: raise NotFoundError(f"{label} not found: {key}")
        return v
    # suppliers ---------------------------------------------------------
    def register_supplier(self,d,actor="api"):
        req(d,"name","country","contact_email")
        name,country,email=req_str(d,"name"),req_str(d,"country"),req_str(d,"contact_email")
        if not EMAIL.match(email): raise ValidationError("invalid contact_email")
        certs=d.get("certifications") or []
        if not isinstance(certs,list) or not all(isinstance(c,str) and c.strip() for c in certs):
            raise ValidationError("certifications must be a list of non-empty strings")
        s=Supplier(name=name,country=country,contact_email=email,certifications=[c.strip() for c in certs])
        with self.store.lock:
            if any(x["contact_email"].lower()==email.lower() for x in self.store.data["suppliers"].values()):
                raise ConflictError("supplier with this contact_email already exists")
            self.store.data["suppliers"][s.id]=s.to_dict(); self.audit.append("supplier.registered",s.id,actor,{"name":s.name}); self._persist()
        return s.to_dict()
    def record_delivery(self,supplier_id,d,actor="api"):
        if not isinstance(d,dict): raise ValidationError("request body must be a JSON object")
        units=req_int(d.get("units",0),"units"); defects=req_int(d.get("defects",0),"defects")
        if units<=0 or defects<0 or defects>units: raise ValidationError("units must be >0 and 0<=defects<=units")
        for f in ("on_time","incident"):
            if f in d and not isinstance(d[f],bool): raise ValidationError(f"{f} must be a boolean")
        with self.store.lock:
            s=self._get("suppliers",supplier_id,"supplier")
            s["deliveries"]+=1; s["units"]+=units; s["defects"]+=defects
            if d.get("on_time",True): s["on_time"]+=1
            if d.get("incident"): s["incidents"]+=1
            self.audit.append("supplier.delivery",supplier_id,actor,{"units":units,"defects":defects}); self._persist()
        return {**s,"score":supplier_score(s)}
    def list_suppliers(self): return [{**s,"score":supplier_score(s)} for s in self.store.data["suppliers"].values()]
    # products & batches -------------------------------------------------
    def register_product(self,d,actor="api"):
        req(d,"name","sku","category","supplier_id")
        p=Product(name=req_str(d,"name"),sku=req_str(d,"sku"),category=req_str(d,"category"),
                  supplier_id=req_str(d,"supplier_id"),unit=str(d.get("unit","unit")),
                  description=str(d.get("description","")))
        with self.store.lock:
            self._get("suppliers",p.supplier_id,"supplier")
            if any(x["sku"]==p.sku for x in self.store.data["products"].values()):
                raise ConflictError(f"SKU already exists: {p.sku}")
            self.store.data["products"][p.id]=p.to_dict(); self.audit.append("product.registered",p.id,actor,{"sku":p.sku}); self._persist()
        return p.to_dict()
    def create_batch(self,d,actor="api"):
        req(d,"product_id","quantity","origin","manufactured_at")
        qty=req_int(d["quantity"],"quantity")
        if qty<=0: raise ValidationError("quantity must be positive")
        mfg=parse_dt(d["manufactured_at"],"manufactured_at")
        if d.get("expires_at") and parse_dt(d["expires_at"],"expires_at")<=mfg: raise ValidationError("expires_at must be after manufactured_at")
        b=Batch(product_id=req_str(d,"product_id"),quantity=qty,origin=req_str(d,"origin"),
                manufactured_at=d["manufactured_at"],expires_at=d.get("expires_at"))
        with self.store.lock:
            self._get("products",b.product_id,"product")
            self.store.data["batches"][b.id]=b.to_dict(); self.audit.append("batch.created",b.id,actor,{"quantity":qty}); self._persist()
        return b.to_dict()
    # custody ------------------------------------------------------------
    def record_custody(self,batch_id,d,actor="api"):
        req(d,"event_type","actor","location")
        et=d["event_type"]
        if et not in EVENT_TYPES: raise ValidationError(f"unknown event_type: {et}")
        temp=d.get("temperature_c")
        if temp is not None:
            if isinstance(temp,bool):
                raise ValidationError("temperature_c must be a number")
            try: temp=float(temp)
            except (TypeError,ValueError): raise ValidationError("temperature_c must be a number")
            if temp!=temp or temp in (float("inf"),float("-inf")) or not (-60<=temp<=80):
                raise ValidationError("temperature_c out of plausible range")
        occurred=d.get("occurred_at") or now_iso()
        occurred_dt=parse_dt(occurred,"occurred_at")
        with self.store.lock:
            b=self._get("batches",batch_id,"batch")
            if et not in TRANSITIONS.get(b["status"],set()):
                raise ConflictError(f"invalid custody transition {b['status']} -> {et}")
            if occurred_dt<parse_dt(b["manufactured_at"],"manufactured_at"):
                raise ValidationError("occurred_at cannot be before manufactured_at")
            prev=[e for e in self.store.data["events"] if e["batch_id"]==batch_id]
            if prev and occurred_dt<parse_dt(prev[-1]["occurred_at"],"occurred_at"):
                raise ValidationError("occurred_at cannot be before the previous custody event")
            ev=CustodyEvent(batch_id=batch_id,event_type=et,actor=req_str(d,"actor"),
                            location=req_str(d,"location"),note=str(d.get("note","")),
                            temperature_c=temp,occurred_at=occurred)
            self.store.data["events"].append(ev.to_dict()); b["status"]=et
            self.audit.append("custody."+et,batch_id,actor,{"location":ev.location}); self._persist()
        return ev.to_dict()
    def provenance(self,batch_id):
        b=self._get("batches",batch_id,"batch"); p=self._get("products",b["product_id"],"product")
        s=self._get("suppliers",p["supplier_id"],"supplier")
        events=[e for e in self.store.data["events"] if e["batch_id"]==batch_id]
        recalls=[r for r in self.store.data["recalls"].values() if r["batch_id"]==batch_id]
        return {"batch":b,"product":p,"supplier":{**s,"score":supplier_score(s)},"events":events,
                "recalls":recalls,"compliance":self.compliance(batch_id),"audit":self.audit.verify()}
    def compliance(self,batch_id):
        b=self._get("batches",batch_id,"batch"); p=self._get("products",b["product_id"],"product"); s=self._get("suppliers",p["supplier_id"],"supplier")
        events=[e for e in self.store.data["events"] if e["batch_id"]==batch_id]
        checks=[]
        checks.append({"check":"supplier_certified","passed":bool(s.get("certifications")),"detail":", ".join(s.get("certifications") or []) or "no certifications on file"})
        expired=bool(b.get("expires_at") and parse_dt(b["expires_at"],"expires_at")<datetime.now(timezone.utc))
        checks.append({"check":"not_expired","passed":not expired,"detail":b.get("expires_at") or "no expiry set"})
        temps=[e["temperature_c"] for e in events if e.get("temperature_c") is not None]
        checks.append({"check":"cold_chain_2_to_8c",
                       "passed":bool(temps) and all(2<=t<=8 for t in temps),
                       "detail":(f"{len(temps)} temperature readings, range {min(temps)}..{max(temps)}C"
                                 if temps else "no temperature readings recorded")})
        open_recall=any(r["batch_id"]==batch_id and r["status"]=="open" for r in self.store.data["recalls"].values())
        checks.append({"check":"no_open_recall","passed":not open_recall,"detail":"open recall" if open_recall else "none"})
        return {"batch_id":batch_id,"compliant":all(c["passed"] for c in checks),"checks":checks}
    # QR -----------------------------------------------------------------
    def qr_for_batch(self,batch_id):
        b=self._get("batches",batch_id,"batch"); p=self._get("products",b["product_id"],"product")
        return make_payload(b,p,self.qr_secret,self.qr_ttl)
    def verify_qr(self,payload):
        result=verify_payload(payload,self.qr_secret)
        if result["valid"]:
            bid=result["body"]["batch_id"]
            result["batch_status"]=self.store.data["batches"].get(bid,{}).get("status","unknown")
            result["recalled"]=any(r["batch_id"]==bid and r["status"]=="open" for r in self.store.data["recalls"].values())
        return result
    # recalls ------------------------------------------------------------
    def initiate_recall(self,d,actor="api"):
        req(d,"batch_id","reason","severity","initiated_by")
        if d["severity"] not in ("low","medium","high","critical"): raise ValidationError("severity must be low|medium|high|critical")
        r=Recall(batch_id=req_str(d,"batch_id"),reason=req_str(d,"reason"),severity=d["severity"],
                 initiated_by=req_str(d,"initiated_by"))
        with self.store.lock:
            self._get("batches",r.batch_id,"batch")
            if any(x["batch_id"]==r.batch_id and x["status"]=="open" for x in self.store.data["recalls"].values()):
                raise ConflictError("an open recall already exists for this batch")
            self.store.data["recalls"][r.id]=r.to_dict(); self.audit.append("recall.opened",r.id,actor,{"batch_id":r.batch_id,"severity":r.severity}); self._persist()
        return r.to_dict()
    def resolve_recall(self,recall_id,d,actor="api"):
        req(d,"resolution")
        with self.store.lock:
            r=self._get("recalls",recall_id,"recall")
            if r["status"]!="open": raise ConflictError("recall is not open")
            r["status"]="resolved"; r["resolved_at"]=now_iso(); r["resolution"]=req_str(d,"resolution")
            self.audit.append("recall.resolved",recall_id,actor,{}); self._persist()
        return r
    def stats(self):
        return {"suppliers":len(self.store.data["suppliers"]),"products":len(self.store.data["products"]),
                "batches":len(self.store.data["batches"]),"custody_events":len(self.store.data["events"]),
                "open_recalls":sum(1 for r in self.store.data["recalls"].values() if r["status"]=="open"),
                "audit":self.audit.verify()}
