# PROJECT STATUS

**Project:** Network Guardian  
**Date:** 2026-12-26  
**Current stage:** QUEST007 address-state visibility follow-up implemented; Windows CI passed (94/94), owner-side recheck pending  
**Active development branch:** `dev/quest-001-diagnostic-core`  
**Latest QUEST007 Windows CI:** code commit `6d032f1721b37b737e9a27f2d93a6c6cb30f5e3b`, run `51859249947`: compilation passed, live Windows network collector smoke test passed, and 92/92 unit tests passed. The new IPv6 collector fields are covered by unit tests; owner-side live validation remains pending.

## QUEST007 follow-up — IPv6 address-state visibility and numeric-enum correction

The owner supplied a fresh Windows 10 GUI report after the numeric `NL_DAD_STATE` correction. The report now shows `address_state_raw: "4"` as `preferred` and `"3"` as `deprecated`; raw values are retained and counts are grouped by canonical state. The diagnosis changes from the earlier false `no_usable_address` to `no_default_route`, consistent with the stable empty IPv6 route table and Windows Find-NetRoute result. The active non-link-local address is ULA (`fdfd::/64`), not a global IPv6 address; link-local addresses are local-scope only. Thus the correction fixes state interpretation; it does not restore IPv6 Internet routing. Windows CI run `51860260910` passed compilation, live collector smoke test, and 96/96 unit tests. Owner-side GUI verification is complete; local compileall and full unit-suite rerun remain pending.

## QUEST 007 — IPv6 configuration and cause-of-no-route diagnosis (implemented; owner GUI verification complete)

- The IPv6 collector now gathers Get-NetAdapterBinding state for the ms_tcpip6 binding on each adapter, IPv6 interface connection state, and assigned IPv6 addresses with AddressState.
- Address analysis excludes unspecified, loopback, multicast, and non-preferred addresses. Link-local fe80:: addresses are counted separately and are not treated as Internet-capable unicast addresses. Unique-local fc00::/7 addresses are recognized separately from global/other unicast.
- The diagnosis distinguishes:
  - ipv6_disabled — every observed active adapter has an explicit disabled IPv6 binding.
  - no_usable_address — no preferred non-link-local IPv6 unicast address is present on active interfaces.
  - no_default_route — a usable IPv6 unicast address exists but no IPv6 default route or destination-specific route is selected.
  - gateway_no_reply — one ICMPv6 probe to the selected default-route next hop received no response; confidence is low and this is not proof of gateway failure.
  - gateway_reply / route_present — a route exists, with or without a responding gateway probe.
  - unknown — incomplete, conflicting, or unverified evidence.
- A scoped ping target is used for link-local next hops. On-link routes with next hop :: are not pinged as gateways.
- Initial/final snapshots now include IPv6 interfaces, addresses, adapter binding states, adapters, and routes. A changed or unverified snapshot suppresses cause conclusions.
- GUI displays the diagnosis reason, explanation, and confidence alongside the existing IPv6 route analysis.
- Regression tests cover disabled bindings, link-local-only addressing, missing default route, destination-specific route, gateway response/no-response, and unstable snapshots.
- The implementation is committed to the active development branch. Windows CI run 51859249947 passed compilation, the live Windows network collector smoke test, and 92/92 unit tests. Owner-side Windows 10 verification of the new IPv6 configuration diagnosis remains pending.

## QUEST 006 — IPv6 diagnostics (route implementation and follow-up fixes owner-verified)

- Windows DNS Client independently resolves A and AAAA. The owner supplied reports confirming an AAAA answer for ipv6.google.com with no A answer, and both A/AAAA answers for google.com.
- IPv6 TCP/TLS and HTTPS/HTTP use validated numeric AAAA addresses, while TLS SNI and certificate validation retain the original hostname.
- IPv6 route collection now reads the active IPv6 route table, per-interface metrics, IPv6 default routes, and the destination-specific Windows Find-NetRoute result.
- Destination routing uses IPv6 longest-prefix match. RouteMetric + InterfaceMetric are compared only when complete and unambiguous; cross-interface ties and incomplete metrics remain unknown.
- The IPv6 split-tunnel pair ::/1 and 8000::/1 is reported separately.
- The table-derived route is compared with Find-NetRoute and correlated with already detected VPN tunnel interfaces. This is route selection evidence, not proof of external VPN egress.
- Initial/final adapter and IPv6-route fingerprints are compared. An unstable snapshot suppresses route and VPN conclusions; an unavailable comparison is marked unverified.
- Windows error 10051 is reported as `no_route` even when the numeric socket helper wraps the original Winsock exception; the original exception is retained as the cause.
- When system DNS has no IPv4 A-records, IPv4 HTTP/HTTPS checks are skipped and return `not_available` rather than a misleading `getaddrinfo` failure.
- GUI shows IPv6 destination route, default route, split tunnel, Find-NetRoute agreement, VPN correlation, and snapshot consistency.
- Regression tests cover longest-prefix, metric choice and ties, split tunnel, missing route, unstable snapshots, and Windows network-unreachable classification.
- Owner's two Windows 10 reports (2026-12-26) show AAAA answers for both IPv6-only and dual-stack targets, stable IPv6 snapshots, no matching IPv6 route, and `Find-NetRoute` network-unreachable. The dual-stack report confirms IPv4 HTTP 301 and TLS 1.3 remain successful through the separately selected IPv4 path.
- The latest reports therefore verify the IPv6 route-table collector and follow-up fixes on the owner's Windows 10. Wrapped 10051 classification and skipped IPv4 checks were confirmed in the fresh GUI reports.

## QUEST 005 — Destination-specific IPv4 route analysis

**Core path verified on the owner's Windows 10 on 2026-12-26.** With VPN disabled, the target-specific table analysis and Windows Find-NetRoute both selected the Ethernet interface and agreed (`match`); VPN correlation was `no`. With Happ TUN enabled, both selected the tunnel interface and agreed (`match`); VPN correlation was `yes`. Both snapshots were `stable`. The target resolved to different IPv4 addresses in the two runs, so the comparison confirms route selection for each actual DNS answer, not a fixed-IP A/B test.

- The target domain is resolved before network-interface collection.
- The first resolved IPv4 A-record is passed to Windows `Find-NetRoute`; no fallback destination is silently substituted when resolution fails.
- Windows DNS Client (`Resolve-DnsName`) now queries A and AAAA independently. This replaces Winsock `getaddrinfo` for system DNS results after the owner demonstrated that Python 3.14 returned Winsock 11004 for IPv6 even though PowerShell resolved AAAA. IPv4 addresses remain the route-analysis input; IPv6 addresses are reported separately. An IPv6-only result is classified as `no_ipv4_records`, not `nxdomain`.
- The normalized IPv4 route table is analyzed with longest-prefix match. For equally specific candidates, the sum of RouteMetric and InterfaceMetric is compared only when all required metrics are present. Cross-interface ties or incomplete metrics remain `unknown`.
- The table-derived interface is compared with the interface returned by Windows Find-NetRoute. The report distinguishes `match`, `mismatch`, and `unverified`.
- The destination-selected interface is correlated with detected VPN interfaces, without claiming external VPN egress.
- GUI displays the resolved destination, table analysis, Find-NetRoute agreement, and VPN correlation. If there is no IPv4 destination, it explicitly says Find-NetRoute was not run; IPv6 DNS answers are shown separately.
- Unit tests cover longest-prefix selection, equal-metric ambiguity, unstable snapshots, and invalid destination input.
- Initial implementation passed Windows CI: compile, live collector smoke-test, and 65/65 unit tests (run `51848912707`). Owner has now verified the main destination-specific route path in the GUI with VPN disabled and enabled. The owner checked available routes and found no meaningful more-specific public Internet prefix to test. The owner also checked `ipv6.google.com`: system DNS and Cloudflare returned an AAAA answer and no A answer. The code now distinguishes IPv6-only DNS results from NXDOMAIN and clarifies skipped IPv4 route lookup. A follow-up replaced Winsock resolution with independent Windows DNS Client A/AAAA queries; CI run `51854952501` passed compilation, live collector smoke test, and the unit-test step. Owner verification of the new resolver is pending. Only the first A-record is analyzed; multiple-address fan-out and IPv6 route selection remain deferred.

## Owner verification — 2026-12-26

- `python -m compileall -q src tests` completed without errors.
- `python -m unittest discover -s tests -v`: **59/59 passed** on the pre-QUEST 005 code (2026-12-26).
- Owner confirmed GUI works correctly.
- VPN-on and VPN-off reports supplied on 2026-12-25 showed `stable` snapshots and expected interface selection.
- After QUEST 005, owner supplied destination-specific GUI reports (2026-12-26): both snapshots `stable`; table analysis matched `Find-NetRoute`; Ethernet selected without VPN and Happ TUN selected with VPN; VPN correlation `no` / `yes`.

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
- The owner confirmed that the GUI works correctly and remains responsive (2026-12-26).
- The owner verified the GUI after QUEST 003/004 changes and confirmed it works correctly.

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
- Route-object, Get-NetIPInterface, and netsh metric observations are cross-checked; disagreement is treated as unknown, not resolved by preference.
- Find-NetRoute is a separate Windows decision for 1.1.1.1 and does not prove all destinations use the same interface or prove successful VPN egress.

## Snapshot consistency

- The PowerShell collector reads adapters and IPv4 routes again at the end of collection and compares normalized fingerprints with the initial snapshot.
- If adapters or routes changed, the result is marked `unstable_snapshot`; VPN state and route-selection conclusions are suppressed and the overall collection is marked partial.
- If the final comparison cannot be performed, the snapshot is marked `unverified`; this is not treated as proof of stability.
- This is a start/end consistency check, not an atomic Windows network snapshot. A transient change that occurs and reverts between the two reads can still escape detection.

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

- GitHub Actions for commit `fc0ce0f` (run `51845173975`) passed compilation, the live PowerShell collector smoke-test (`status: ok`, 6 adapters on the CI runner), and **59/59 unit tests** on Windows Server 2025 / Python 3.14.11 (2026-12-25).
- Earlier CI for commit `cac6a31` also passed 48/48 tests; the newer 59-test run supersedes it for the current implementation.
- CI is not a substitute for running the expanded suite on the owner's Windows 10 machine or validating the owner's actual routing behavior.

## Current limitations

- Third-party VPN detection is heuristic; absence of a detected adapter is not proof that no VPN or proxy is active.
- A Windows VPN profile without an adapter mapping cannot be correlated to route selection.
- Only the first IPv4 A-record and first IPv6 AAAA-record are used for destination route checks. Multiple-address fan-out is deferred.
- IPv6 Find-NetRoute is a destination-specific Windows decision only; full IPv6 route-table longest-prefix/metric and split-tunnel analysis, VPN correlation, and snapshot consistency are not implemented.
- Independent UDP DNS comparison still queries A records only. Local HTTP/SOCKS proxy detection, DNS/WebRTC leak checks, and external VPN egress verification are deferred.
- Snapshot consistency is checked by comparing adapter and IPv4-route fingerprints at the start and end of collection. It is not atomic and can miss a transient change that reverts before the final read.

## Next action

Run `git pull origin dev/quest-001-diagnostic-core`, then `python -m compileall -q src tests` and `python -m unittest discover -s tests -v` on the owner's Windows 10 installation. Launch the GUI and test `ipv6.google.com`; expect `status: no_ipv4_records`, `addresses: []`, and a non-empty `ipv6_addresses`. After owner verification, close QUEST 005 and begin QUEST 006 — IPv6 route selection.

Run from the project root:

```bat
cd /d E:\GitHub\NetworkGuardian
python -m compileall -q src tests
python -m unittest discover -s tests -v
python gui.py
```

## Verification boundary

GitHub CI validates code on a clean Windows runner. It cannot verify the owner's actual adapters, VPN core, routing table, or local GUI behavior. The two supplied reports are owner-provided live observations, not proof of successful external VPN egress.

### DNS family-isolation follow-up (2026-12-26)

The owner confirmed that PowerShell resolves an AAAA record for `ipv6.google.com`, while Python 3.14.7 `socket.getaddrinfo` returns Winsock 11004 for IPv6 on both `google.com` and `ipv6.google.com`. `check_dns` now queries A and AAAA independently through Windows DNS Client (`Resolve-DnsName`). Regression tests cover IPv4-only, IPv6-only, dual-stack, NXDOMAIN, timeout, and malformed output. Windows CI run `51854952501` passed compilation, live collector smoke test, and unit tests. Owner-side Windows 10 verification remains pending.


## QUEST 006 — initial IPv6 implementation (verification pending)

Implemented on the development branch:
- IPv6 TCP connect by validated numeric AAAA address, avoiding the observed Python/Winsock hostname-resolution failure.
- IPv6 TLS with original hostname SNI and normal certificate verification.
- IPv6 HTTPS page request.
- Windows Find-NetRoute lookup for the first AAAA destination.
- IPv6 tracert -6 for IPv6-only targets; IPv4 route tracing remains tracert -4.
- GUI display for IPv6 HTTPS, HTTP, and route lookup.
- Regression tests for transport, missing AAAA, route input/PowerShell output, traceroute family, and IPv6-only orchestration.

**Not yet verified:** Windows CI for the new commit and owner-side Windows 10 tests. This is not yet a full IPv6 route-table implementation: route metrics, longest-prefix selection, split tunnel, VPN correlation, snapshot consistency, and multiple AAAA addresses remain pending.


## IPv6 AddressState correction — 2026-12-26

A review of the owner's latest Windows 10 report identified a representation mismatch: PowerShell JSON supplied AddressState as numeric NL_DAD_STATE values, while the analyzer compared only textual names. The analyzer now normalizes all five Windows values (0 Invalid, 1 Tentative, 2 Duplicate, 3 Deprecated, 4 Preferred), preserves the raw value for audit, and counts by normalized state. The GUI displays both normalized and raw state values. Regression tests cover all five numeric values and textual/numeric Preferred equivalence. Windows CI run 51860260910 passed compilation, the live Windows collector smoke test, and 96/96 unit tests. Owner-side Windows 10 verification remains pending; no claim is made that the IPv6 route itself has been restored.


## IPv6 Router Advertisement investigation — 2026-12-26

The owner investigated whether missing IPv6 routing is caused by absent Router Advertisements, firewall filtering, the LAN router, or the ISP. Current evidence is inconclusive: DNS AAAA resolution works, but prior Windows route-table and Find-NetRoute checks found no usable IPv6 route. Firewall rule inspection has not established ICMPv6 RA blocking. The supplied PktMon text export contains IPv4/ARP packet records and IPv6 component metadata, but no identifiable IPv6 Ethernet frames or ICMPv6 RA/RS/NS/NA records. This is a limitation of the supplied capture/export, not proof that RA are absent from the network. Continue with a verified physical-Ethernet capture and keep raw packet logs/private identifiers out of the public repository. Full record: `docs/SESSION_NOTES_2026-12-26_IPV6_RA.md`.
