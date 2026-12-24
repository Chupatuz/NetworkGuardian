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
- [x] Re-run `python main.py --json` after the latest route parser correction (owner verified 2026-12-24).
- [ ] Test behavior when internet access is unavailable.
- [ ] Add further timeout and failure scenario tests.
- [ ] Review and merge the completed quest into `main` only after review.

## QUEST 002 — DNS Diagnostics

<escape>**Status: COMPLETE — implemented, tested, and verified on owner's Windows 10 / Python 3.14.7 (2026-12-24).**</escape>

### Implemented and verified on owner's Windows 10 / Python 3.14.7 (2026-12-24)
- [x] Identify configured IPv4 DNS servers per Windows interface using PowerShell `Get-DnsClientServerAddress`.
- [x] Test DNS resolution through the Windows system resolver and classify common name/temporary/network errors.
- [x] Send a direct UDP A-record query to Cloudflare `1.1.1.1:53` using only the Python standard library.
- [x] Parse DNS response IDs, response flags, NXDOMAIN, A records, and malformed responses.
- [x] Compare system and independent resolver answers without treating CDN/geographic differences as faults.
- [x] Add unit tests for resolver configuration parsing, system DNS failures, independent DNS success/NXDOMAIN/timeout, and answer differences.
- [x] Run unit tests on the owner's Windows machine — **20/20 passed**.
- [x] Verify live DNS diagnostics and inspect JSON output on the owner's Windows machine — system DNS and Cloudflare both returned the same two IPv4 addresses.

### Deferred hardening (can be handled in the Testing stage)
- [ ] Consider IPv6 DNS server discovery and AAAA queries.
- [ ] Add explicit DNS SERVFAIL/refused and malformed-packet tests.
- [ ] Test DNS behavior when direct UDP/53 is blocked or internet access is unavailable.

## NEXT — Stage 2: Windows Interface

- [ ] Choose GUI toolkit and document the dependency decision.
- [ ] Create a main window without changing the diagnostic core's public behavior.
- [ ] Add a Run Diagnostics action and display progress/results.
- [ ] Present ordinary-user results clearly; keep raw details available in an expert view.
- [ ] Preserve the existing CLI and JSON output.

## Later improvements

- [ ] Windows GUI with ordinary-user and expert modes.
- [ ] Persistent diagnostic history.
- [ ] Continuous connection monitoring and notifications.
- [ ] Reliable latency and packet-loss measurements with a documented method.
- [ ] Access analysis based on multiple independent signals.
- [ ] Expand testing across different Windows network configurations.
- [ ] Package a public MVP installer.
