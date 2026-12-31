import hashlib, json
from .models import now_iso
GENESIS="0"*64
def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def entry_hash(prev,payload): return hashlib.sha256((prev+canonical(payload)).encode()).hexdigest()
class AuditLog:
    """Append-only hash-chained log: each entry commits to the previous hash,
    so editing/deleting/reordering history breaks verification."""
    def __init__(self,entries=None): self.entries=list(entries or [])
    def append(self,action,entity_id,actor,details=None):
        prev=self.entries[-1]["hash"] if self.entries else GENESIS
        payload={"seq":len(self.entries)+1,"ts":now_iso(),"action":action,"entity_id":entity_id,"actor":actor,"details":details or {},"prev_hash":prev}
        payload["hash"]=entry_hash(prev,{k:v for k,v in payload.items() if k!="hash"})
        self.entries.append(payload); return payload
    def verify(self):
        prev=GENESIS
        for i,e in enumerate(self.entries,1):
            if not isinstance(e,dict): return {"valid":False,"failed_at_seq":i,"entries":len(self.entries)}
            if e.get("seq")!=i or e.get("prev_hash")!=prev: return {"valid":False,"failed_at_seq":i,"entries":len(self.entries)}
            expect=entry_hash(prev,{k:v for k,v in e.items() if k!="hash"})
            if expect!=e.get("hash"): return {"valid":False,"failed_at_seq":i,"entries":len(self.entries)}
            prev=e["hash"]
        return {"valid":True,"failed_at_seq":None,"entries":len(self.entries),"head_hash":prev}
