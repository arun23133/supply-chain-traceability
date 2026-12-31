import os
from dataclasses import dataclass
@dataclass(frozen=True)
class Config:
    host:str="127.0.0.1"; port:int=8765; data_path:str="data/traceability.json"
    qr_secret:str="dev-only-change-me"; qr_ttl_seconds:int=86400*365; max_body_bytes:int=262144
    @classmethod
    def from_env(cls):
        try:
            port=int(os.getenv("SCT_PORT","8765")); ttl=int(os.getenv("SCT_QR_TTL","31536000"))
        except ValueError as exc:
            raise ValueError("SCT_PORT and SCT_QR_TTL must be integers") from exc
        if not 1<=port<=65535: raise ValueError("SCT_PORT must be 1..65535")
        if ttl<=0: raise ValueError("SCT_QR_TTL must be positive")
        return cls(host=os.getenv("SCT_HOST","127.0.0.1"),port=port,
        data_path=os.getenv("SCT_DATA","data/traceability.json"),qr_secret=os.getenv("SCT_QR_SECRET","dev-only-change-me"),
        qr_ttl_seconds=ttl)
