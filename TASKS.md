# TASKS

## QUEST 001 — Diagnostic Core

### Implemented and previously verified
- [x] Create isolated development branch.
- [x] Add command-line entry point.
- [x] Detect default gateway and local IPv4.
- [x] Check gateway ICMP response with safe interpretation.
- [x] Check external TCP connectivity.
- [x] Resolve target domain through the system resolver.
- [x] Check HTTPS/TLS handshake.
- [x] Check HTTP response status.
- [x] Add repeated TCP connection stability sample.
- [x] Produce readable report.
- [x] Run previous unit test suite on Windows 10 / Python 3.14.7 — 6/6 passed.
- [x] Run previous live diagnostics — gateway, external TCP, DNS, TLS, and HTTP checks succeeded.
- [x] Confirm previous stability sample — 5/5 TCP attempts succeeded.

### Implemented in latest update — awaiting owner verification
- [x] Add bounded Windows `tracert` route check.
- [x] Preserve raw hop text and extract responding hop count and IPv4 address.
- [x] Add an explicit timeout result for route tracing.
- [x] Reject invalid stability sample counts instead of dividing by zero.
- [x] Remove unsupported `-q` option from the Windows `tracert` command.
- [x] Distinguish a failed tracert command with empty output from filtered hop responses.
- [ ] Run expanded unit test suite — expected 10 tests.
- [ ] Run live diagnostics and inspect the route output.
- [ ] Verify JSON mode after the latest update.
- [ ] Test behavior when internet access is unavailable.

### Remaining in QUEST 001
- [ ] Improve DNS diagnostics and identify resolver details where possible.
- [ ] Add further timeout and failure scenario tests.
- [ ] Review measurement terminology and avoid presenting TCP failures as packet loss.
- [ ] Review and merge the completed quest into `main`.

### Later improvements
- [ ] Add reliable latency and packet-loss measurements with a clearly documented method.
- [ ] Expand testing across different Windows network configurations.
