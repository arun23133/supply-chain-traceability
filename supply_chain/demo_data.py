"""Seed labelled DEMO data (fictional) so the UI/API can be explored instantly."""
from datetime import datetime,timedelta,timezone
def seed_demo(svc):
    if svc.store.data["suppliers"]: return svc.stats()
    s=svc.register_supplier({"name":"Demo Farms Cooperative","country":"IN","contact_email":"ops@demo-farms.example","certifications":["ISO 22000","FSSAI"]},actor="demo-seed")
    svc.record_delivery(s["id"],{"units":10000,"defects":42,"on_time":True},actor="demo-seed")
    svc.record_delivery(s["id"],{"units":8000,"defects":30,"on_time":True},actor="demo-seed")
    p=svc.register_product({"name":"Demo Cold-Pressed Groundnut Oil 1L","sku":"DEMO-OIL-1L","category":"food","supplier_id":s["id"]},actor="demo-seed")
    now=datetime.now(timezone.utc)
    b=svc.create_batch({"product_id":p["id"],"quantity":5000,"origin":"Belagavi, Karnataka (demo)",
                        "manufactured_at":(now-timedelta(days=30)).isoformat(),
                        "expires_at":(now+timedelta(days=180)).isoformat()},actor="demo-seed")
    for et,loc,temp in [("manufactured","Demo Plant, Belagavi",None),("quality_check","Demo QA Lab",None),
                        ("shipped","Belagavi -> Bengaluru (demo)",5.5),("received","Demo DC, Bengaluru",4.8),
                        ("stored","Demo Cold Store, Bengaluru",5.1)]:
        svc.record_custody(b["id"],{"event_type":et,"actor":"demo-operator","location":loc,"temperature_c":temp},actor="demo-seed")
    return {"supplier_id":s["id"],"product_id":p["id"],"batch_id":b["id"],**svc.stats()}
