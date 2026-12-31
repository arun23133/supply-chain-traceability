import json, tempfile, unittest
from pathlib import Path
from supply_chain import TraceabilityService, AuditLog, supplier_score
from supply_chain.demo_data import seed_demo
from supply_chain.errors import ValidationError, NotFoundError, ConflictError
from supply_chain.qr_payload import make_payload, verify_payload
from supply_chain.store import JsonStore

def fresh():
    svc=TraceabilityService(qr_secret="test-secret")
    s=svc.register_supplier({"name":"Acme Foods","country":"IN","contact_email":"a@acme.example","certifications":["ISO 22000"]})
    p=svc.register_product({"name":"Oil","sku":"OIL-1","category":"food","supplier_id":s["id"]})
    b=svc.create_batch({"product_id":p["id"],"quantity":100,"origin":"Belagavi","manufactured_at":"2026-01-01T00:00:00+00:00","expires_at":"2027-01-01T00:00:00+00:00"})
    return svc,s,p,b

class TestRegistration(unittest.TestCase):
    def test_supplier_product_batch_flow(self):
        svc,s,p,b=fresh(); self.assertEqual(svc.stats()["batches"],1); self.assertTrue(b["id"].startswith("bat_"))
    def test_invalid_email_rejected(self):
        svc=TraceabilityService()
        with self.assertRaises(ValidationError): svc.register_supplier({"name":"X","country":"IN","contact_email":"nope"})
    def test_duplicate_supplier_email_conflict(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ConflictError): svc.register_supplier({"name":"Y","country":"IN","contact_email":"a@acme.example"})
    def test_duplicate_sku_conflict(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ConflictError): svc.register_product({"name":"Oil2","sku":"OIL-1","category":"food","supplier_id":s["id"]})
    def test_product_unknown_supplier(self):
        svc=TraceabilityService()
        with self.assertRaises(NotFoundError): svc.register_product({"name":"X","sku":"S","category":"c","supplier_id":"sup_missing"})
    def test_batch_nonpositive_quantity(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ValidationError): svc.create_batch({"product_id":p["id"],"quantity":0,"origin":"X","manufactured_at":"2026-01-01T00:00:00+00:00"})
    def test_batch_expiry_before_manufacture(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ValidationError): svc.create_batch({"product_id":p["id"],"quantity":1,"origin":"X","manufactured_at":"2026-06-01T00:00:00+00:00","expires_at":"2026-01-01T00:00:00+00:00"})
    def test_missing_field(self):
        svc=TraceabilityService()
        with self.assertRaises(ValidationError): svc.register_supplier({"name":"X"})

class TestCustody(unittest.TestCase):
    def test_valid_chain_and_provenance(self):
        svc,s,p,b=fresh()
        for et in ["manufactured","quality_check","shipped","received","stored","delivered"]:
            svc.record_custody(b["id"],{"event_type":et,"actor":"op","location":"Loc"})
        prov=svc.provenance(b["id"]); self.assertEqual(len(prov["events"]),6); self.assertEqual(prov["batch"]["status"],"delivered")
    def test_invalid_transition_rejected(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ConflictError): svc.record_custody(b["id"],{"event_type":"delivered","actor":"op","location":"L"})
    def test_unknown_event_type(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ValidationError): svc.record_custody(b["id"],{"event_type":"teleported","actor":"op","location":"L"})
    def test_temperature_range_validated(self):
        svc,s,p,b=fresh(); svc.record_custody(b["id"],{"event_type":"manufactured","actor":"op","location":"L"})
        with self.assertRaises(ValidationError): svc.record_custody(b["id"],{"event_type":"shipped","actor":"op","location":"L","temperature_c":500})
    def test_provenance_unknown_batch(self):
        svc=TraceabilityService()
        with self.assertRaises(NotFoundError): svc.provenance("bat_missing")
    def test_return_flow(self):
        svc,s,p,b=fresh()
        for et in ["manufactured","shipped","received","delivered","returned","destroyed"]:
            svc.record_custody(b["id"],{"event_type":et,"actor":"op","location":"L"})
        self.assertEqual(svc.provenance(b["id"])["batch"]["status"],"destroyed")

class TestAuditAndQr(unittest.TestCase):
    def test_audit_chain_valid(self):
        svc,s,p,b=fresh(); self.assertTrue(svc.audit.verify()["valid"])
    def test_audit_tamper_detected(self):
        log=AuditLog(); log.append("a","e1","op"); log.append("b","e2","op")
        log.entries[0]["details"]={"tampered":True}
        self.assertFalse(log.verify()["valid"])
    def test_audit_deletion_detected(self):
        log=AuditLog()
        for i in range(3): log.append("a",f"e{i}","op")
        del log.entries[1]; self.assertFalse(log.verify()["valid"])
    def test_qr_round_trip(self):
        svc,s,p,b=fresh(); qr=svc.qr_for_batch(b["id"])
        r=svc.verify_qr(qr["payload"]); self.assertTrue(r["valid"]); self.assertEqual(r["body"]["sku"],"OIL-1")
    def test_qr_tampered_signature(self):
        svc,s,p,b=fresh(); qr=svc.qr_for_batch(b["id"])
        bad=qr["payload"][:-2]+"aa"; self.assertFalse(svc.verify_qr(bad)["valid"])
    def test_qr_wrong_secret(self):
        payload=make_payload({"id":"bat_1","origin":"X","manufactured_at":"2026-01-01","expires_at":None},{"sku":"S","name":"N"},"secret-a")["payload"]
        self.assertFalse(verify_payload(payload,"secret-b")["valid"])
    def test_qr_expired(self):
        payload=make_payload({"id":"bat_1","origin":"X","manufactured_at":"2026-01-01","expires_at":None},{"sku":"S","name":"N"},"k",ttl_seconds=10,now=1000)["payload"]
        r=verify_payload(payload,"k",now=2000); self.assertEqual(r["reason"],"expired")
    def test_qr_malformed(self):
        with self.assertRaises(ValidationError): verify_payload("not-a-payload","k")

class TestComplianceRecallScoring(unittest.TestCase):
    def test_compliance_passes_with_cold_chain(self):
        svc=TraceabilityService(qr_secret="k"); info=seed_demo(svc)
        self.assertTrue(svc.compliance(info["batch_id"])["compliant"])
    def test_compliance_fails_without_certification(self):
        svc=TraceabilityService()
        s=svc.register_supplier({"name":"NoCert","country":"IN","contact_email":"n@x.example"})
        p=svc.register_product({"name":"X","sku":"X1","category":"food","supplier_id":s["id"]})
        b=svc.create_batch({"product_id":p["id"],"quantity":1,"origin":"O","manufactured_at":"2026-01-01T00:00:00+00:00"})
        self.assertFalse(svc.compliance(b["id"])["compliant"])
    def test_recall_lifecycle_and_qr_flag(self):
        svc,s,p,b=fresh()
        r=svc.initiate_recall({"batch_id":b["id"],"reason":"contamination","severity":"critical","initiated_by":"qa"})
        self.assertTrue(svc.verify_qr(svc.qr_for_batch(b["id"])["payload"])["recalled"])
        svc.resolve_recall(r["id"],{"resolution":"destroyed stock"})
        self.assertEqual(svc.stats()["open_recalls"],0)
    def test_duplicate_open_recall_conflict(self):
        svc,s,p,b=fresh(); svc.initiate_recall({"batch_id":b["id"],"reason":"r","severity":"high","initiated_by":"qa"})
        with self.assertRaises(ConflictError): svc.initiate_recall({"batch_id":b["id"],"reason":"r2","severity":"low","initiated_by":"qa"})
    def test_recall_bad_severity(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ValidationError): svc.initiate_recall({"batch_id":b["id"],"reason":"r","severity":"mega","initiated_by":"qa"})
    def test_supplier_score_new_is_neutral(self):
        self.assertEqual(supplier_score({"deliveries":0})["grade"],"new")
    def test_supplier_score_excellent(self):
        sc=supplier_score({"deliveries":10,"on_time":10,"defects":0,"units":10000,"incidents":0})
        self.assertEqual(sc["score"],100.0); self.assertEqual(sc["grade"],"A")
    def test_supplier_score_poor(self):
        sc=supplier_score({"deliveries":10,"on_time":2,"defects":2000,"units":10000,"incidents":4})
        self.assertEqual(sc["grade"],"D")
    def test_record_delivery_validation(self):
        svc,s,p,b=fresh()
        with self.assertRaises(ValidationError): svc.record_delivery(s["id"],{"units":10,"defects":11})

class TestPersistenceAndDemo(unittest.TestCase):
    def test_json_persistence_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            path=str(Path(td)/"data.json")
            svc=TraceabilityService(JsonStore(path),qr_secret="k"); info=seed_demo(svc)
            svc2=TraceabilityService(JsonStore(path),qr_secret="k")
            self.assertEqual(svc2.stats()["batches"],1); self.assertTrue(svc2.audit.verify()["valid"])
            self.assertEqual(svc2.provenance(info["batch_id"])["product"]["sku"],"DEMO-OIL-1L")
    def test_seed_demo_idempotent(self):
        svc=TraceabilityService(); seed_demo(svc); seed_demo(svc)
        self.assertEqual(svc.stats()["suppliers"],1)

if __name__=="__main__": unittest.main()
