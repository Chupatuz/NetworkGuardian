# TASKS

## QUEST 001 — Diagnostic Core

### Implemented and locally verified
- [x] Create isolated development branch.
- [x] Add command-line entry point.
- [x] Detect default gateway and local IPv4.
- [x] Check gateway ICMP response with safe interpretation.
- [x] Check external TCP connectivity.
- [x] Resolve target domain through system DNS.
- [x] Check HTTPS/TLS handshake.
- [x] Check HTTP response status.
- [x] Add repeated TCP connection stability sample.
- [x] Produce readable report.
- [x] Run latest unit test suite on Windows 10 / Python 3.14.7 — 6/6 passed.
- [x] Run live diagnostics — gateway, external TCP, DNS, TLS, and HTTP checks succeeded.
- [x] Confirm stability sample — 5/5 TCP attempts succeeded in the recorded run.

### Remaining in QUEST 001
- [ ] Verify JSON mode after the latest update.
- [ ] Test behavior when internet access is unavailable.
- [ ] Add timeout and failure scenario tests.
- [ ] Improve DNS diagnostics and identify resolver details where possible.
- [ ] Add route analysis.
- [ ] Review measurement terminology and avoid presenting TCP failures as packet loss.
- [ ] Review and merge the completed quest into `main`.

### Later improvements
- [ ] Add reliable latency and packet-loss measurements with a clearly documented method.
- [ ] Expand testing across different Windows network configurations.
