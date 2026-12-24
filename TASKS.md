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
- [x] Add bounded Windows `tracert` route check and parsing.
- [x] Run core unit tests and owner live diagnostics.
- [x] Preserve human-readable and JSON report modes.

## QUEST 002 — DNS Diagnostics

**Status: COMPLETE — implemented, tested, and verified on owner's Windows 10 / Python 3.14.7 (2026-12-24).**

- [x] Discover configured IPv4 DNS servers per Windows interface.
- [x] Test DNS through the Windows system resolver.
- [x] Send a direct UDP A-record query to Cloudflare `1.1.1.1:53`.
- [x] Parse DNS response IDs, flags, NXDOMAIN, A records, and malformed responses.
- [x] Compare system and independent DNS answers without treating CDN differences as faults.
- [x] Add DNS unit tests.
- [x] Owner verified **20/20 tests passed** and live DNS results.

### Deferred hardening (Testing stage)
- [ ] Consider IPv6 DNS server discovery and AAAA queries.
- [ ] Add explicit DNS SERVFAIL/refused and malformed-packet tests.
- [ ] Test DNS behavior when direct UDP/53 is blocked or internet access is unavailable.

## Stage 2 — Windows Interface

### Implemented in the development branch
- [x] Select PySide6 as the desktop GUI toolkit.
- [x] Add a separate GUI launcher (`python gui.py`).
- [x] Add a main window with target input and Run Diagnostics action.
- [x] Run the diagnostic core in a background QThread so the window does not block.
- [x] Add an ordinary-user overview for internet, DNS, website, and gateway checks.
- [x] Add an expert tab with the complete JSON report.
- [x] Show configured DNS servers alongside Windows interface names.
- [x] Preserve the existing CLI and JSON entry point.

### Owner verification still required
- [ ] Install GUI dependency with `python -m pip install -r requirements.txt`.
- [ ] Launch with `python gui.py` on Windows.
- [ ] Run diagnostics from the GUI and confirm the window remains responsive.
- [ ] Confirm the expert view includes the VPN/tunnel interface and its DNS settings.
- [ ] Re-run `python -m unittest discover -s tests -v`.
- [ ] Review GUI layout at the owner's Windows display scaling.

## Later improvements

- [ ] Improve VPN/interface classification using explicit adapter metadata; do not infer VPN status from interface name alone.
- [ ] Persistent diagnostic history.
- [ ] Continuous connection monitoring and notifications.
- [ ] Reliable latency and packet-loss measurements with a documented method.
- [ ] Access analysis based on multiple independent signals.
- [ ] Expand testing across different Windows network configurations.
- [ ] Package a public MVP installer.
