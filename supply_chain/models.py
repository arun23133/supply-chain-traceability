from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import uuid
def now_iso(): return datetime.now(timezone.utc).isoformat()
def new_id(prefix): return f"{prefix}_{uuid.uuid4().hex[:12]}"
@dataclass
class Supplier:
    name:str; country:str; contact_email:str; certifications:list=field(default_factory=list)
    id:str=field(default_factory=lambda:new_id("sup")); status:str="active"
    deliveries:int=0; on_time:int=0; defects:int=0; units:int=0; incidents:int=0; created_at:str=field(default_factory=now_iso)
    def to_dict(self): return asdict(self)
@dataclass
class Product:
    name:str; sku:str; category:str; supplier_id:str; unit:str="unit"; description:str=""
    id:str=field(default_factory=lambda:new_id("prd")); created_at:str=field(default_factory=now_iso)
    def to_dict(self): return asdict(self)
@dataclass
class Batch:
    product_id:str; quantity:int; origin:str; manufactured_at:str; expires_at:str|None=None
    id:str=field(default_factory=lambda:new_id("bat")); status:str="registered"; created_at:str=field(default_factory=now_iso)
    def to_dict(self): return asdict(self)
@dataclass
class CustodyEvent:
    batch_id:str; event_type:str; actor:str; location:str; note:str=""; temperature_c:float|None=None
    id:str=field(default_factory=lambda:new_id("evt")); occurred_at:str=field(default_factory=now_iso)
    def to_dict(self): return asdict(self)
@dataclass
class Recall:
    batch_id:str; reason:str; severity:str; initiated_by:str
    id:str=field(default_factory=lambda:new_id("rec")); status:str="open"; created_at:str=field(default_factory=now_iso); resolved_at:str|None=None; resolution:str=""
    def to_dict(self): return asdict(self)
