# Contributing

Thanks for your interest. This is a stdlib-only Python project — please keep it that way (no new runtime dependencies without discussion in an issue first).

1. Fork, create a branch, make your change with tests.
2. Run `python -m unittest discover -s tests -v` — all tests must pass.
3. Keep validation/error handling consistent: raise the typed errors in `supply_chain/errors.py`.
4. Never commit real supplier/customer data or secrets; demo data must be labelled fictional.
5. Solidity changes: keep the unaudited/testnet warning intact.
