import json, logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, unquote
from .config import Config
from .errors import TraceabilityError, ValidationError
from .service import TraceabilityService
from .store import JsonStore
log=logging.getLogger("supply_chain.server")
WEB=Path(__file__).parent/"web"/"index.html"
def make_handler(svc,config):
    class Handler(BaseHTTPRequestHandler):
        server_version="Traceability/1.0"
        def log_message(self,fmt,*args): log.info("%s - %s",self.address_string(),fmt%args)
        def _send(self,code,body,ctype="application/json"):
            raw=body if isinstance(body,bytes) else json.dumps(body).encode()
            self.send_response(code); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(raw)))
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY"); self.send_header("Referrer-Policy","no-referrer")
            self.end_headers(); self.wfile.write(raw)
        def _body(self):
            try: n=int(self.headers.get("Content-Length") or 0)
            except ValueError: raise ValidationError("invalid Content-Length")
            if n<0 or n>config.max_body_bytes: raise ValidationError("request body too large")
            if n==0: return {}
            try: data=json.loads(self.rfile.read(n))
            except json.JSONDecodeError: raise ValidationError("body must be valid JSON")
            if not isinstance(data,dict): raise ValidationError("body must be a JSON object")
            return data
        def do_GET(self):
            path=unquote(urlparse(self.path).path).rstrip("/") or "/"
            try:
                if path=="/": return self._send(200,WEB.read_bytes(),"text/html; charset=utf-8")
                if path=="/health": return self._send(200,{"status":"ok",**svc.stats()})
                if path=="/api/stats": return self._send(200,svc.stats())
                if path=="/api/suppliers": return self._send(200,svc.list_suppliers())
                if path=="/api/products": return self._send(200,list(svc.store.data["products"].values()))
                if path=="/api/batches": return self._send(200,list(svc.store.data["batches"].values()))
                if path=="/api/recalls": return self._send(200,list(svc.store.data["recalls"].values()))
                if path=="/api/audit": return self._send(200,svc.audit.entries)
                if path=="/api/audit/verify": return self._send(200,svc.audit.verify())
                parts=path.split("/")
                if len(parts)==5 and parts[1:3]==["api","batches"] and parts[4]=="provenance":
                    return self._send(200,svc.provenance(parts[3]))
                if len(parts)==5 and parts[1:3]==["api","batches"] and parts[4]=="qr":
                    return self._send(200,svc.qr_for_batch(parts[3]))
                if len(parts)==5 and parts[1:3]==["api","batches"] and parts[4]=="compliance":
                    return self._send(200,svc.compliance(parts[3]))
                return self._send(404,{"error":"not found","path":path})
            except TraceabilityError as e: return self._send(e.status,{"error":str(e)})
            except Exception: log.exception("unhandled"); return self._send(500,{"error":"internal error"})
        def do_POST(self):
            path=unquote(urlparse(self.path).path).rstrip("/") or "/"
            try:
                d=self._body(); parts=path.split("/")
                if path=="/api/suppliers": return self._send(201,svc.register_supplier(d))
                if path=="/api/products": return self._send(201,svc.register_product(d))
                if path=="/api/batches": return self._send(201,svc.create_batch(d))
                if path=="/api/recalls": return self._send(201,svc.initiate_recall(d))
                if path=="/api/qr/verify":
                    if not d.get("payload"): raise ValidationError("payload required")
                    return self._send(200,svc.verify_qr(d["payload"]))
                if len(parts)==5 and parts[1:3]==["api","batches"] and parts[4]=="custody":
                    return self._send(201,svc.record_custody(parts[3],d))
                if len(parts)==5 and parts[1:3]==["api","suppliers"] and parts[4]=="deliveries":
                    return self._send(200,svc.record_delivery(parts[3],d))
                if len(parts)==5 and parts[1:3]==["api","recalls"] and parts[4]=="resolve":
                    return self._send(200,svc.resolve_recall(parts[3],d))
                return self._send(404,{"error":"not found","path":path})
            except TraceabilityError as e: return self._send(e.status,{"error":str(e)})
            except Exception: log.exception("unhandled"); return self._send(500,{"error":"internal error"})
    return Handler
def serve(config=None,seed=False):
    config=config or Config.from_env()
    if config.qr_secret=="dev-only-change-me":
        log.warning("SCT_QR_SECRET is the dev default; set a real secret before any non-local use")
    svc=TraceabilityService(JsonStore(config.data_path),qr_secret=config.qr_secret,qr_ttl_seconds=config.qr_ttl_seconds)
    if seed:
        from .demo_data import seed_demo; print("Demo seed:",seed_demo(svc))
    httpd=ThreadingHTTPServer((config.host,config.port),make_handler(svc,config))
    print(f"Traceability platform on http://{config.host}:{config.port}  (Ctrl+C to stop)")
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close()
