"""Run the full traceability flow with labelled DEMO (fictional) data.
Usage: python examples/demo.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from supply_chain import TraceabilityService
from supply_chain.demo_data import seed_demo
svc = TraceabilityService(qr_secret="demo-secret")
info = seed_demo(svc)
prov = svc.provenance(info["batch_id"])
print("Product :", prov["product"]["name"])
print("Supplier:", prov["supplier"]["name"], "| score", prov["supplier"]["score"])
for e in prov["events"]:
    print(f"  custody: {e['event_type']:<14} {e['location']}")
print("Compliant:", prov["compliance"]["compliant"])
qr = svc.qr_for_batch(info["batch_id"])
print("QR verify:", json.dumps(svc.verify_qr(qr["payload"])["valid"]))
print("Audit    :", svc.audit.verify())
