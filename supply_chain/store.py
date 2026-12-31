import json, os, threading
from pathlib import Path
class JsonStore:
    """Thread-safe JSON persistence with atomic replace (write tmp, fsync, rename)."""
    def __init__(self,path=None):
        self.path=Path(path) if path else None; self.lock=threading.RLock()
        self.data={"suppliers":{},"products":{},"batches":{},"events":[],"recalls":{},"audit":[]}
        if self.path and self.path.exists(): self.load()
    def load(self):
        try:
            loaded=json.loads(self.path.read_text())
        except (OSError,json.JSONDecodeError) as exc:
            raise ValueError(f"data file {self.path} is corrupt/unreadable: {exc}") from exc
        if not isinstance(loaded,dict):
            raise ValueError(f"data file {self.path} must contain a JSON object")
        for k in self.data:
            v=loaded.get(k,self.data[k])
            if type(v) is not type(self.data[k]):
                raise ValueError(f"data file {self.path}: field {k!r} has the wrong type")
            self.data[k]=v
    def save(self):
        if not self.path: return
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(self.path.suffix+".tmp")
        tmp.write_text(json.dumps(self.data,indent=2,sort_keys=True))
        with open(tmp,"rb") as fh: os.fsync(fh.fileno())
        tmp.replace(self.path)
