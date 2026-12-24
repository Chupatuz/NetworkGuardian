# PROJECT STATUS

**Project:** Network Guardian  
**Date:** 2026-12-25  
**Current stage:** QUEST 004.1.1 — VPN false-positive correction (implementation committed; CI passed; owner verification pending)  
**Active development branch:** `dev/quest-001-diagnostic-core`  
**Latest base before this work:** `e11b69581f316fff0fd7a7588c38fc14da153370`

## Implemented

### Diagnostic core
- Windows IPv4 default gateway and local IPv4 detection.
- Gateway ICMP check with safe interpretation.
- External TCP connectivity and repeated TCP setup-time samples.
- System DNS resolution, configured DNS servers, independent Cloudflare UDP/53 A query, and answer comparison.
- HTTPS/TLS, HTTP status, and bounded Windows traceroute.
- Human-readable and JSON reports.

### Windows GUI
- PySide6 GUI with target input, overview cards, background QThread diagnostics, expert JSON, and «Сеть и VPN» tab.
- The owner previously confirmed that the GUI window opens.
- Full end-to-end GUI verification after QUEST 003/004 changes remains pending.

### Network interfaces and VPN
- Windows adapters, addresses, DNS, gateways, default routes, and IPv4 routes are collected and joined by interface index.
- VPN state is independent from route selection: `confirmed`, `likely_active`, `not_detected`, or `unknown`.
- Radmin VPN/Famatech overlay networking is displayed separately and does not by itself count as an Internet VPN tunnel; Teredo and generic WAN Miniports are also excluded as standalone VPN signals.
- Active Windows VPN profiles are mapped only to an existing adapter by an explicit verified interface index or exact profile-name/alias match.
- A connected Windows profile can remain `confirmed` while route use remains `unknown` if its adapter cannot be mapped.
- VPN profile enumeration is considered complete only when both per-user and all-user queries succeed. A positive connected result from either query is still evidence of an active profile.
- IPv4 route analysis reports /0, a split /1 pair, and destination-specific Find-NetRoute for 1.1.1.1 separately.

## Route metric rules

- Multiple /0 routes are compared only when both `RouteMetric` and `InterfaceMetric` are present for every candidate.
- Effective metric is calculated as their sum; missing values are not replaced with zero or a sentinel.
- A tie or incomplete metrics yields `unknown`.
- The implementation does not rely on `EffectiveMetric` shown by PowerShell formatting: it is not guaranteed to be a property of the underlying `MSFT_NetRoute` CIM object.
- Find-NetRoute is a separate Windows decision for 1.1.1.1 and does not prove all destinations use the same interface or prove successful VPN egress.

## Verification

**Owner environment:** Windows 10 / Python 3.14.7.

- The original 20-test suite passed on the owner's machine before QUEST 003/004 changes.
- GitHub Actions on Windows Server 2025 / Python 3.14.11: `compileall` passed, the live PowerShell collector smoke-test returned `status: ok` with 8 adapters, and **48/48 unit tests passed** for commit `cac6a31` (2026-12-24). The collector timeout is 20 seconds to tolerate cold Windows PowerShell/module startup.
- The owner still needs to run the expanded suite locally and inspect the actual Windows VPN/route collection and GUI report.
- The owner previously reported successful TCP, DNS, TLS 1.3, and HTTP 200 in a live diagnostic run.
- Gateway ping did not receive a reply in that run; this alone is not evidence of gateway failure.
- No local IP addresses or private interface identifiers are stored in public project documentation.

## Current limitations

- Third-party VPN detection is heuristic; absence of a detected adapter is not proof that no VPN or proxy is active.
- A Windows VPN profile without an adapter mapping cannot be correlated to route selection.
- /0 table analysis does not cover every destination; Find-NetRoute currently checks only 1.1.1.1.
- IPv6 route selection, local HTTP/SOCKS proxy detection, DNS/WebRTC leak checks, and external VPN egress verification are deferred.
- Collection is sequential in one PowerShell process; a network change during collection can still produce a mixed-time snapshot. Snapshot-consistency hardening is a separate follow-up task.

## Next action

Pull the development branch and run:

```bat
cd /d E:\GitHub\NetworkGuardian
python -m compileall -q src tests
python -m unittest discover -s tests -v
python gui.py
```

Then inspect «Сеть и VPN» and provide the complete test output plus any unexpected GUI/PowerShell results. Do not start the next planned feature until this verification is complete.

## Verification boundary

The GitHub CI workflow validates Python compilation and the unit suite on a clean Windows runner. It cannot verify the owner's actual adapters, VPN core, routing table, or local GUI behavior.
