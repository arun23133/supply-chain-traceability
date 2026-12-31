import argparse, json, logging, sys
from .config import Config
from .demo_data import seed_demo
from .errors import TraceabilityError
from .server import serve
from .service import TraceabilityService
from .store import JsonStore
def build_service(args):
    cfg=Config.from_env()
    return TraceabilityService(JsonStore(args.data or cfg.data_path),qr_secret=cfg.qr_secret),cfg
def main(argv=None):
    logging.basicConfig(level=logging.INFO,format="%(levelname)s %(name)s %(message)s")
    ap=argparse.ArgumentParser(prog="supply-chain",description="Blockchain-style supply-chain traceability platform")
    ap.add_argument("--data",help="JSON data file (default: SCT_DATA or data/traceability.json)")
    sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("demo",help="seed labelled demo data and print provenance + QR verification")
    s=sub.add_parser("serve",help="run REST API + web demo UI"); s.add_argument("--port",type=int)
    s.add_argument("--host"); s.add_argument("--seed-demo",action="store_true")
    sub.add_parser("stats"); sub.add_parser("verify-audit"); sub.add_parser("suppliers")
    p=sub.add_parser("provenance"); p.add_argument("batch_id")
    q=sub.add_parser("qr"); q.add_argument("batch_id")
    v=sub.add_parser("verify-qr"); v.add_argument("payload")
    args=ap.parse_args(argv)
    try:
        if args.cmd=="serve":
            cfg=Config.from_env()
            cfg=Config(host=args.host or cfg.host,port=args.port or cfg.port,
                       data_path=args.data or cfg.data_path,qr_secret=cfg.qr_secret,
                       qr_ttl_seconds=cfg.qr_ttl_seconds,max_body_bytes=cfg.max_body_bytes)
            serve(cfg,seed=args.seed_demo); return 0
        svc,_=build_service(args)
        if args.cmd=="demo":
            info=seed_demo(svc); print(json.dumps(info,indent=2))
            bid=info.get("batch_id") or next(iter(svc.store.data["batches"]))
            prov=svc.provenance(bid)
            print("\nCustody chain:")
            for e in prov["events"]: print(f"  {e['event_type']:<14} {e['location']}")
            print("Compliance:",json.dumps(prov["compliance"]))
            print("Supplier score:",json.dumps(prov["supplier"]["score"]))
            qr=svc.qr_for_batch(bid); print("\nQR payload:",qr["payload"])
            print("QR verification:",json.dumps(svc.verify_qr(qr["payload"])))
            print("Audit:",json.dumps(svc.audit.verify()))
        elif args.cmd=="stats": print(json.dumps(svc.stats(),indent=2))
        elif args.cmd=="verify-audit": print(json.dumps(svc.audit.verify(),indent=2))
        elif args.cmd=="suppliers": print(json.dumps(svc.list_suppliers(),indent=2))
        elif args.cmd=="provenance": print(json.dumps(svc.provenance(args.batch_id),indent=2))
        elif args.cmd=="qr": print(json.dumps(svc.qr_for_batch(args.batch_id),indent=2))
        elif args.cmd=="verify-qr": print(json.dumps(svc.verify_qr(args.payload),indent=2))
        return 0
    except (TraceabilityError,ValueError) as e:
        print(f"error: {e}",file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
