# Supply-Chain Traceability Platform

A blockchain-style supply-chain traceability platform in **pure Python (stdlib only, zero dependencies)**:
register suppliers, products and batches, record every custody handover as a validated state
transition, hand customers a **signed QR provenance payload** they can verify, keep a
**hash-chained, tamper-evident audit log**, run **compliance checks** and **recall workflows**,
and score suppliers transparently. Includes a REST API, a web demo UI, a CLI, JSON persistence,
and a Solidity `TraceabilityRegistry` contract for anchoring audit hashes on-chain.

> Demo data in this repo is fictional and labelled as such. The Solidity contract is
> **unaudited and for testnet/educational use only** — do not deploy to mainnet without an audit.

## The problem

When a contaminated food batch or a counterfeit component reaches a shelf, most supply chains
cannot answer three questions quickly: *where did this batch come from, who handled it, and what
else is affected?* Records sit in spreadsheets and siloed ERPs, QR codes on packaging are usually
unsigned URLs anyone can copy, and audit trails can be quietly edited after the fact.

This platform models the core of a modern traceability system — the same primitives used in
food-safety (FSMA 204-style), pharma serialisation and anti-counterfeit programmes — in a small,
readable, fully tested codebase:

- **Custody as a state machine** — a batch cannot jump from `registered` to `delivered`;
  invalid transitions are rejected with a typed `409 Conflict`.
- **Signed QR provenance** — payloads are HMAC-SHA256 signed and expiry-bound; verification
  also reports live batch status and whether the batch is under an open recall.
- **Hash-chained audit log** — every mutation appends an entry committing to the previous
  entry's SHA-256 hash. Editing, deleting or reordering history breaks verification.
- **On-chain anchoring (optional)** — `TraceabilityRegistry.sol` anchors batch hashes,
  custody events and the audit head hash, so provenance can be verified publicly without
  putting commercial data on-chain.

## Features

| Area | What is implemented |
|---|---|
| Registration | Suppliers (unique email, certifications), products (unique SKU), batches (quantity, origin, manufacture/expiry validation) |
| Custody chain | 8 event types, enforced transition graph, actor/location/temperature capture, full provenance timeline |
| QR provenance | Signed payload generation + verification (signature, expiry, recall status), ready to encode with any QR renderer |
| Audit log | Append-only SHA-256 hash chain, verification endpoint, tamper/deletion detection |
| Compliance | Supplier certification, expiry, cold-chain 2–8 °C readings (no readings = check fails, never silently passes), open-recall checks with per-check detail |
| Recalls | Open/resolve workflow, severity levels, duplicate-open-recall protection, QR reflects recall state |
| Supplier scoring | Transparent 0–100 score (on-time 40 + quality 40 + compliance 20) with grade A–D and component breakdown |
| API | REST JSON API on stdlib `http.server` (threaded), typed errors, body-size limit, structured logging |
| Web demo UI | Dashboard: stats, batch provenance timeline, compliance, QR generate/verify, supplier scores |
| CLI | `demo`, `serve`, `stats`, `suppliers`, `provenance`, `qr`, `verify-qr`, `verify-audit` |
| Persistence | Thread-safe JSON store with atomic replace (tmp + fsync + rename); in-memory mode for tests |
| Smart contract | `contracts/TraceabilityRegistry.sol` — registrar roles, batch registration, custody anchoring, recalls (unaudited/testnet) |

## Architecture

```
supply_chain/
  models.py      dataclasses: Supplier, Product, Batch, CustodyEvent, Recall
  service.py     TraceabilityService — all business rules & validation
  audit.py       hash-chained append-only audit log
  qr_payload.py  HMAC-signed QR provenance payloads
  scoring.py     supplier scoring (pure function)
  store.py       thread-safe atomic JSON persistence
  server.py      REST API + static web UI (stdlib http.server)
  cli.py         argparse CLI
  demo_data.py   labelled fictional seed data
  web/index.html vanilla-JS demo dashboard (no build step)
contracts/TraceabilityRegistry.sol
tests/           45 unittest tests (service, audit, QR, compliance, recalls, API, persistence)
examples/        runnable demo + sample JSON
```

Design choices: the service layer is transport-agnostic (API, CLI and tests call the same
methods); errors are typed (`ValidationError` 422, `NotFoundError` 404, `ConflictError` 409)
and mapped to HTTP status codes in one place; configuration comes from environment variables.

## Quickstart

Requires Python 3.10+. No dependencies to install.

```bash
git clone <this-repo> && cd supply-chain-traceability

# 1) Seed labelled demo data and print provenance + QR verification
python -m supply_chain --data /tmp/sct-demo.json demo

# 2) Run the API + web demo UI
python -m supply_chain serve --seed-demo --port 8765
# open http://127.0.0.1:8765

# 3) Run the tests
python -m unittest discover -s tests -v
```

Real output from step 1 (IDs/hashes differ per run):

```
Custody chain:
  manufactured   Demo Plant, Belagavi
  quality_check  Demo QA Lab
  shipped        Belagavi -> Bengaluru (demo)
  received       Demo DC, Bengaluru
  stored         Demo Cold Store, Bengaluru
Compliance: {"compliant": true, "checks": [{"check": "supplier_certified", "passed": true,
  "detail": "ISO 22000, FSSAI"}, {"check": "cold_chain_2_to_8c", "passed": true,
  "detail": "3 temperature readings, range 4.8..5.5C"}, ...]}
Supplier score: {"score": 98.4, "grade": "A", "components": {"on_time": 40.0,
  "quality": 38.4, "compliance": 20}, "defect_rate": 0.004}
QR verification: {"valid": true, "reason": "ok", ..., "batch_status": "stored", "recalled": false}
Audit: {"valid": true, "entries": 10, "head_hash": "3fcc23e7..."}
```

## API reference

| Method | Path | Description |
|---|---|---|
| GET | `/health`, `/api/stats` | Service stats + audit verification |
| GET/POST | `/api/suppliers` | List (with scores) / register supplier |
| POST | `/api/suppliers/{id}/deliveries` | Record a delivery (feeds scoring) |
| GET/POST | `/api/products`, `/api/batches` | List / register |
| POST | `/api/batches/{id}/custody` | Record a custody event |
| GET | `/api/batches/{id}/provenance` | Batch + product + supplier + events + compliance |
| GET | `/api/batches/{id}/compliance` | Compliance checks |
| GET | `/api/batches/{id}/qr` | Signed QR payload for the batch |
| POST | `/api/qr/verify` | Verify a scanned payload |
| GET/POST | `/api/recalls`, POST `/api/recalls/{id}/resolve` | Recall workflow |
| GET | `/api/audit`, `/api/audit/verify` | Audit entries / chain verification |

```bash
curl -s -X POST localhost:8765/api/suppliers -H 'Content-Type: application/json' \
  -d '{"name":"Acme Foods","country":"IN","contact_email":"ops@acme.example","certifications":["ISO 22000"]}'
```

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `SCT_HOST` / `SCT_PORT` | `127.0.0.1` / `8765` | API bind address |
| `SCT_DATA` | `data/traceability.json` | JSON persistence file |
| `SCT_QR_SECRET` | `dev-only-change-me` | HMAC secret for QR payloads — **set a real secret in production** |
| `SCT_QR_TTL` | `31536000` | QR payload lifetime, seconds |

Docker: `docker build -t traceability . && docker run -p 8765:8765 -e SCT_QR_SECRET=<your-secret> traceability`

## Smart contract

`contracts/TraceabilityRegistry.sol` (Solidity ^0.8.24, no external imports) provides registrar
roles, batch registration, custody-event anchoring with the off-chain audit head hash, and
recall flagging. **Unaudited, testnet/educational only.** It compiles cleanly
with solc 0.8.26 (optimizer enabled, no warnings); that is not an audit —
review and test with Foundry/Hardhat before any deployment.

## Roadmap

- [ ] EPCIS 2.0 event export/import for interoperability
- [ ] Per-unit serialisation (item-level QR) in addition to batch-level
- [ ] Postgres store backend behind the same service interface
- [ ] Role-based API keys / OAuth for multi-organisation custody
- [ ] Anchor audit head hash to the contract automatically on a schedule
- [ ] GS1 Digital Link URI format for QR payloads

## Author

Built by **Arun Patil** — Web3/blockchain & fintech. MIT licensed; see `LICENSE` and `CONTRIBUTING.md`.
