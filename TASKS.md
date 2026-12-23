# TASKS

## QUEST 001 — Diagnostic Core

### Implemented
- [x] Create isolated development branch.
- [x] Add command-line entry point.
- [x] Detect default gateway and local IPv4.
- [x] Check gateway ICMP response with safe interpretation.
- [x] Check external TCP connectivity.
- [x] Resolve target domain through system DNS.
- [x] Check HTTPS/TLS handshake.
- [x] Check HTTP response status.
- [x] Add repeated TCP connection stability sample.
- [x] Produce readable and JSON reports.
- [x] Add unit tests for core checks.

### Verified by owner
- [x] Initial four-test suite passed on Windows 10 / Python 3.14.7.
- [x] Initial live gateway, TCP, DNS, and TLS checks succeeded.

### Awaiting verification after latest update
- [ ] Pull latest `dev/quest-001-diagnostic-core`.
- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Run `python main.py` and inspect HTTP + stability checks.
- [ ] Run `python main.py --json`.
- [ ] Test with internet unavailable and record results.
- [ ] Fix any issues revealed by real execution.

### Later improvements
- [ ] Improve DNS diagnostics and identify resolver details where possible.
- [ ] Add reliable latency and packet-loss measurements with clear methodology.
- [ ] Add route analysis.
- [ ] Add timeout and failure scenario tests.
- [ ] Review and merge the completed quest into `main`.
