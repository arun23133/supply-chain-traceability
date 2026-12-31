def supplier_score(s):
    """Transparent 0-100 score. No deliveries yet -> neutral 50 with grade 'new'."""
    if s.get("deliveries",0)==0: return {"score":50.0,"grade":"new","components":{"on_time":None,"quality":None,"compliance":None}}
    on_time=s["on_time"]/s["deliveries"]*40
    defect_rate=(s["defects"]/s["units"]) if s.get("units") else 0
    quality=max(0.0,40*(1-min(defect_rate*10,1)))  # 10% defects -> 0 quality points
    compliance=max(0.0,20-5*s.get("incidents",0))
    total=round(on_time+quality+compliance,2)
    grade="A" if total>=85 else "B" if total>=70 else "C" if total>=50 else "D"
    return {"score":total,"grade":grade,"components":{"on_time":round(on_time,2),"quality":round(quality,2),"compliance":round(compliance,2)},"defect_rate":round(defect_rate,6)}
