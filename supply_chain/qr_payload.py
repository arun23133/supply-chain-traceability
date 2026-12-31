import base64, hashlib, hmac, json, time
from .audit import canonical
from .errors import ValidationError
def _b64(b): return base64.urlsafe_b64encode(b).decode().rstrip("=")
def _unb64(s): return base64.urlsafe_b64decode(s+"="*(-len(s)%4))
def make_payload(batch,product,secret,ttl_seconds=31536000,now=None):
    if not secret: raise ValidationError("QR secret must not be empty")
    if int(ttl_seconds)!=ttl_seconds or int(ttl_seconds)<=0:
        raise ValidationError("ttl_seconds must be a positive whole number")
    """Signed provenance payload suitable for encoding into a QR code by any
    QR renderer. Format: base64url(json).base64url(hmac-sha256)."""
    issued=int(now if now is not None else time.time())
    body={"v":1,"batch_id":batch["id"],"sku":product["sku"],"product":product["name"],
          "origin":batch["origin"],"manufactured_at":batch["manufactured_at"],
          "expires_at":batch.get("expires_at"),"iat":issued,"exp":issued+int(ttl_seconds)}
    raw=canonical(body).encode(); sig=hmac.new(secret.encode(),raw,hashlib.sha256).digest()
    return {"payload":_b64(raw)+"."+_b64(sig),"body":body}
def verify_payload(payload,secret,now=None):
    if not isinstance(payload,str) or payload.count(".")!=1:
        raise ValidationError("malformed QR payload")
    try: raw_b64,sig_b64=payload.split(".",1); raw=_unb64(raw_b64); sig=_unb64(sig_b64); body=json.loads(raw)
    except Exception: raise ValidationError("malformed QR payload")
    if not isinstance(body,dict):
        raise ValidationError("malformed QR payload")
    expect=hmac.new(secret.encode(),raw,hashlib.sha256).digest()
    if not hmac.compare_digest(sig,expect): return {"valid":False,"reason":"bad_signature","body":body}
    ts=int(now if now is not None else time.time())
    exp,iat=body.get("exp"),body.get("iat")
    if not isinstance(exp,(int,float)) or isinstance(exp,bool):
        return {"valid":False,"reason":"malformed","body":body}
    if isinstance(iat,(int,float)) and not isinstance(iat,bool) and iat>ts+300:
        return {"valid":False,"reason":"issued_in_future","body":body}
    if exp<ts: return {"valid":False,"reason":"expired","body":body}
    return {"valid":True,"reason":"ok","body":body}
