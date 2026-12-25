# PROJECT STATUS

**Project:** Network Guardian  
**Date:** 2026-12-25  
**Current stage:** QUEST 004.1.1 — VPN false-positive correction (implementation committed; two owner live reports received; expanded local test suite still pending)  
**Active development branch:** `dev/quest-001-diagnostic-core`  
**Latest verified development baseline:** `e11b69581f316fff0fd7a7588c38fc14da153370` (the branch is 12 commits ahead of this baseline; see branch history)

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

- Multiple /0 routes on different interfaces are compared only when both `RouteMetric` and `InterfaceMetric` are present for every candidate.
- InterfaceMetric is collected through `Get-NetIPInterface`; if absent, the collector also parses the numeric `Met` column from `netsh interface ipv4 show interfaces`.
- The selected metric source is exposed in adapter and route data and displayed in the GUI.
- Conflicting observations for one interface are not resolved by choosing one value; the metric remains unknown.
- If every /0 candidate belongs to the same known interface, the interface can be selected even when metrics are incomplete. This does not claim a unique next hop.
- If candidates belong to different interfaces and metrics are missing or tied across interfaces, the result remains `unknown`.
- Effective metric is calculated as RouteMetric + InterfaceMetric; missing values are never replaced with zero or a sentinel.
- The implementation does not rely on the formatted `EffectiveMetric` display field as a guaranteed property of the underlying `MSFT_NetRoute` CIM object.
- Find-NetRoute is a separate Windows decision for 1.1.1.1 and does not prove all destinations use the same interface or prove successful VPN egress.

## Owner live verification — 2026-12-25

The owner supplied two complete «Сеть и VPN» reports from the same Windows 10 machine: one with Happ/Xray TUN enabled and one with it disabled.

### Report with VPN enabled
- VPN state: `likely_active`, confidence `medium`; active virtual adapter with a recognized tunnel-driver description was detected.
- The adapter list includes an Up Happ Tunnel adapter with IPv4 address and tunnel DNS configured.
- The /0 table analysis returns `unknown`, because the Happ default-route candidate has RouteMetric 0 but no InterfaceMetric; the candidates therefore cannot be compared safely.
- Destination-specific `Find-NetRoute` for 1.1.1.1 returns `yes` and interface index 39, matching the Happ Tunnel adapter in that report.
- Radmin remains separately identified as an overlay network and is not classified as an Internet VPN.
- The hidemy.name OpenVPN adapter is Disconnected and does not cause the active VPN classification.

**Interpretation:** Windows selects the Happ interface for the specific destination 1.1.1.1 according to Find-NetRoute. This is strong evidence of destination-specific routing through the tunnel, but it does not prove successful external proxy/VPN egress or that every destination uses the tunnel. The general /0 selection remains unknown due to incomplete metrics.

### Report with VPN disabled
- VPN state: `not_detected`, confidence `limited`.
- The /0 route analysis selects Ethernet interface index 8.
- Find-NetRoute for 1.1.1.1 also selects interface index 8.
- Happ Tunnel is absent from the adapter list in this snapshot.
- Radmin remains Up but is displayed only as an overlay network; it does not trigger VPN detection.
- The hidemy.name OpenVPN adapter remains Disconnected.

**Interpretation:** Both independent route checks agree on Ethernet when the Internet VPN is disabled. The VPN-state detector also distinguishes the two supplied snapshots as expected.

### Remaining owner verification
- [x] Supply one report with Happ/Xray TUN enabled.
- [x] Supply one report with Happ/Xray TUN disabled.
- [x] Confirm that Radmin does not independently trigger Internet VPN detection in either report.
- [ ] Run `python -m compileall -q src tests` on the owner's Windows 10 installation.
- [ ] Run the complete expanded unit suite on the owner's Windows 10 installation.
- [ ] Verify the GUI remains responsive during a complete diagnostic run.
- [x] Add an independent fallback parser for the numeric interface metric reported by `netsh interface ipv4 show interfaces`; it is used only when `Get-NetIPInterface` has no value.
- [x] Preserve metric provenance in route/adapter results and show it in the GUI.
- [x] Reject conflicting per-interface metric observations rather than selecting one arbitrarily.
- [x] Allow a unique interface to be identified when every /0 candidate belongs to that same interface, even if route metrics are incomplete.
- [ ] Verify on the owner's Windows 10 whether `netsh` supplies the missing Happ metric. If both Windows sources omit it, retain `unknown` for competing interfaces.

## CI verification boundary

- GitHub Actions on Windows Server 2025 / Python 3.14.11 previously passed compilation, the live PowerShell collector smoke-test (`status: ok`, 8 adapters), and **48/48 unit tests** for commit `cac6a31` (2026-12-24).
- This historical CI result is not a substitute for running the expanded suite on the owner's Windows 10 machine or for validating the owner's actual routing behavior.
- Do not claim that the latest branch head has passed CI unless its exact workflow run is checked.

## Current limitations

- Third-party VPN detection is heuristic; absence of a detected adapter is not proof that no VPN or proxy is active.
- A Windows VPN profile without an adapter mapping cannot be correlated to route selection.
- /0 table analysis does not cover every destination; Find-NetRoute currently checks only 1.1.1.1.
- IPv6 route selection, local HTTP/SOCKS proxy detection, DNS/WebRTC leak checks, and external VPN egress verification are deferred.
- Collection is sequential in one PowerShell process; a network change during collection can still produce a mixed-time snapshot. Snapshot-consistency hardening is a separate follow-up task.

## Next action

The two owner-provided live reports have been recorded. Next, run the expanded test suite locally and investigate the missing Happ InterfaceMetric. Do not start QUEST 005 until these checks are complete.

Run from the project root:

```bat
cd /d E:\GitHub\NetworkGuardian
python -m compileall -q src tests
python -m unittest discover -s tests -v
python gui.py
```

## Verification boundary

GitHub CI validates code on a clean Windows runner. It cannot verify the owner's actual adapters, VPN core, routing table, or local GUI behavior. The two supplied reports are owner-provided live observations, not proof of successful external VPN egress.
