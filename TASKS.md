# TASKS

## QUEST 001 — Diagnostic Core

### Implemented and verified on owner's Windows 10 / Python 3.14.7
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
- [x] Add bounded Windows `tracert` route check.
- [x] Preserve raw hop text and extract hop IPv4 address and response count.
- [x] Handle route timeout and command failure separately.
- [x] Parse Windows Russian millisecond output.
- [x] Count a hop as responding only when response times are parsed.
- [x] Run unit tests — **12/12 passed** on 2026-12-24.
- [x] Run live diagnostics — gateway, external TCP, stability, DNS, TLS, HTTP, and route parsing succeeded.
- [x] Verify route output on Windows — one hop parsed, three responses.

### Remaining verification
- [ ] Re-run `python main.py --json` after the latest route parser correction.
- [ ] Test behavior when internet access is unavailable.
- [ ] Add further timeout and failure scenario tests.
- [ ] Review and merge the completed quest into `main` only after review.

## QUEST 002 — DNS Diagnostics

- [ ] Identify DNS servers configured in Windows.
- [ ] Test DNS resolution through the Windows system resolver.
- [ ] Test an independent resolver (initially Cloudflare 1.1.1.1).
- [ ] Compare returned addresses and timings carefully; different CDN answers alone are not a fault.
- [ ] Distinguish timeout, NXDOMAIN, connection failure, and successful resolution.
- [ ] Add unit tests for success and failure cases.
- [ ] Verify on the owner's Windows machine.

## Later improvements

- [ ] Windows GUI with ordinary-user and expert modes.
- [ ] Persistent diagnostic history.
- [ ] Continuous connection monitoring and notifications.
- [ ] Reliable latency and packet-loss measurements with a documented method.
- [ ] Access analysis based on multiple independent signals.
- [ ] Expand testing across different Windows network configurations.
- [ ] Package a public MVP installer.
