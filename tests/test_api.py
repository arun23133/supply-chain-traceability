import json, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from supply_chain import TraceabilityService
from supply_chain.config import Config
from supply_chain.demo_data import seed_demo
from supply_chain.server import make_handler
class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc=TraceabilityService(qr_secret="k"); cls.info=seed_demo(cls.svc)
        cls.httpd=ThreadingHTTPServer(("127.0.0.1",0),make_handler(cls.svc,Config()))
        cls.port=cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.httpd.shutdown()
    def req(self,method,path,body=None):
        data=json.dumps(body).encode() if body is not None else None
        r=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",data=data,method=method,headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(r,timeout=5) as resp: return resp.status,json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e: return e.code,json.loads(e.read() or b"{}")
    def test_health(self):
        code,body=self.req("GET","/health"); self.assertEqual(code,200); self.assertEqual(body["status"],"ok")
    def test_provenance_endpoint(self):
        code,body=self.req("GET",f"/api/batches/{self.info['batch_id']}/provenance")
        self.assertEqual(code,200); self.assertEqual(len(body["events"]),5)
    def test_create_supplier_via_api(self):
        code,body=self.req("POST","/api/suppliers",{"name":"API Co","country":"IN","contact_email":"api@co.example"})
        self.assertEqual(code,201)
    def test_validation_error_shape(self):
        code,body=self.req("POST","/api/suppliers",{"name":"Bad"})
        self.assertEqual(code,422); self.assertIn("error",body)
    def test_not_found(self):
        code,body=self.req("GET","/api/batches/bat_nope/provenance"); self.assertEqual(code,404)
    def test_qr_verify_endpoint(self):
        code,qr=self.req("GET",f"/api/batches/{self.info['batch_id']}/qr"); self.assertEqual(code,200)
        code,body=self.req("POST","/api/qr/verify",{"payload":qr["payload"]}); self.assertTrue(body["valid"])
    def test_audit_verify_endpoint(self):
        code,body=self.req("GET","/api/audit/verify"); self.assertTrue(body["valid"])
if __name__=="__main__": unittest.main()
