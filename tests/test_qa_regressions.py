import unittest
from supply_chain import TraceabilityService
from supply_chain.errors import ValidationError, ConflictError
from supply_chain.qr_payload import verify_payload

class TestQARegressions(unittest.TestCase):
    def svc(self):
        return TraceabilityService(qr_secret="test-secret")
    def test_certifications_string_rejected(self):
        with self.assertRaises(ValidationError):
            self.svc().register_supplier({"name": "A", "country": "IN",
                "contact_email": "a@b.co", "certifications": "ISO"})
    def test_duplicate_email_case_insensitive(self):
        s = self.svc()
        s.register_supplier({"name": "A", "country": "IN", "contact_email": "a@b.co"})
        with self.assertRaises(ConflictError):
            s.register_supplier({"name": "B", "country": "IN", "contact_email": "A@B.CO"})
    def test_fractional_quantity_rejected(self):
        s = self.svc()
        sup = s.register_supplier({"name": "A", "country": "IN", "contact_email": "a@b.co"})
        prod = s.register_product({"name": "P", "sku": "S1", "category": "food", "supplier_id": sup["id"]})
        with self.assertRaises(ValidationError):
            s.create_batch({"product_id": prod["id"], "quantity": 1.5, "origin": "X",
                            "manufactured_at": "2026-01-01T00:00:00+00:00"})
    def test_qr_malformed_body(self):
        with self.assertRaises(ValidationError):
            verify_payload("WzFd.AAAA", "secret")  # body is a JSON list
    def test_no_temperature_readings_not_compliant(self):
        s = self.svc()
        sup = s.register_supplier({"name": "A", "country": "IN", "contact_email": "a@b.co",
                                   "certifications": ["ISO"]})
        prod = s.register_product({"name": "P", "sku": "S1", "category": "food", "supplier_id": sup["id"]})
        b = s.create_batch({"product_id": prod["id"], "quantity": 10, "origin": "X",
                            "manufactured_at": "2026-01-01T00:00:00+00:00"})
        checks = {c["check"]: c["passed"] for c in s.compliance(b["id"])["checks"]}
        self.assertFalse(checks["cold_chain_2_to_8c"])
if __name__ == "__main__":
    unittest.main()
