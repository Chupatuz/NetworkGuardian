# HANDOFF — Network Guardian

This file is the continuity note for continuing work. The repository and committed files are the source of truth; do not rely on chat memory alone.

## Repository

- Repository: https://github.com/Chupatuz/NetworkGuardian
- Main branch: `main`
- Active development branch: `dev/quest-001-diagnostic-core`
- Owner's local project directory: `E:\GitHub\NetworkGuardian`
- Do not develop directly on `main` and do not merge automatically.

## Owner's environment

- Windows 10
- Python 3.14.7
- pip 26.2.1
- Git 2.54.0.windows.1

## Current stage

**QUEST 007 — IPv6 configuration and cause-of-no-route diagnosis implemented; numeric AddressState correction passed Windows CI (96/96) and is confirmed by the owner's fresh Windows 10 GUI report. Owner-side compileall and full local test rerun remain pending.** QUEST006 transport, DNS-family, and route-table behavior has been verified in the owner's Windows 10 reports, including the follow-up no-A and wrapped WinError 10051 fixes. The owner verified VPN-off and VPN-on route selection on Windows 10 (2026-12-26): table analysis and Find-NetRoute agreed in both reports and snapshots were stable. The owner confirmed that PowerShell resolves an AAAA record for `ipv6.google.com`, while Python 3.14.7 Winsock `getaddrinfo` fails to return IPv6 for both `google.com` and `ipv6.google.com`. The implementation queries A/AAAA through Windows DNS Client (`Resolve-DnsName`). The owner has now confirmed IPv6-only and dual-stack DNS, stable IPv6 route snapshots with no matching route, and successful IPv4 transport for the dual-stack target. A follow-up preserves wrapped WinError 10051 for `no_route` classification and skips IPv4 HTTP/HTTPS when there is no A-record.

### Latest owner report review and follow-up

The owner supplied two stable reports for `ipv6.google.com` and `google.com`. Both show valid DNS (IPv6-only and dual-stack respectively), working IPv4, WinError 10051 for IPv6 transport, no IPv6 route in the route table, and Windows Find-NetRoute reporting no route. QUEST007 diagnosis reports no Preferred non-link-local IPv6 unicast addresses. The separate adapter summary lists link-local addresses on Ethernet/Radmin/Teredo and an ULA on Radmin; this is not necessarily contradictory because the diagnosis previously counted only `AddressState=Preferred` while the adapter summary did not expose address states.

Follow-up commit `42635638f05db5c79d0922776ebc8d9a1477ff0e` expands the diagnosis to return the complete IPv6 address inventory, address states, prefix metadata, active-interface membership, address-state counts, assigned-unicast vs Preferred counts, and active interfaces with unknown IPv6 binding evidence. GUI commit `f111ea80cf84b7c58ebe29108fa9b4dbd7265ad2` displays the summary. Windows CI run `51859777632` passed compilation, live collector smoke test, and 94/94 unit tests. The owner has now provided the expanded `ipv6_configuration_diagnosis` section; the numeric-state correction is confirmed in the live GUI report. The remaining owner check is a local compileall and full unit-suite rerun.

## Current implementation

### Diagnostic core

- `main.py` remains the CLI entry point.
- `src/network_guardian/diagnostic_core.py` contains the existing diagnostics and `run_diagnostics(target)`. It resolves the target domain first and passes the first resolved IPv4 address into the Windows route collector.
- System DNS resolves A and AAAA independently through Windows DNS Client (`Resolve-DnsName`), returning IPv4 in `addresses` and IPv6 in `ipv6_addresses`. IPv6-only targets use `no_ipv4_records` instead of `nxdomain`.
- QUEST006 adds separate IPv6 HTTPS/TLS and HTTP checks using numeric AAAA addresses, while preserving hostname SNI and certificate validation; full IPv6 route-table longest-prefix/metric analysis; default/split-route checks; destination-specific Find-NetRoute comparison; VPN correlation; snapshot consistency; and `tracert -6` for IPv6-only targets.
- If the system DNS response has no IPv4 A-records, IPv4 HTTP/HTTPS are skipped with `not_available`; IPv6 checks continue independently. Wrapped Winsock 10051 errors are classified as `no_route`.
- QUEST007 collects IPv6 adapter-binding state (`ms_tcpip6`), IPv6 interface connection state, and assigned IPv6 addresses. It distinguishes disabled IPv6 binding, no usable non-link-local unicast address, missing route, gateway ICMPv6 no-reply (low confidence), gateway reply, and unknown. It never treats a single ICMPv6 timeout as proof that a gateway is unreachable.
- IPv6 snapshot consistency now includes adapters, routes, interface state, addresses, and IPv6 binding state. GUI shows the diagnosis reason and confidence.
- QUEST007 Windows CI run 51859249947 (code commit 6d032f1) passed compilation, the existing live Windows network collector smoke test, and 92/92 unit tests. The new IPv6 collector fields are covered by unit tests; owner-side live validation of the IPv6 binding/address/gateway data remains the next step.
- Configured DNS servers, independent Cloudflare UDP/53 A query and answer comparison.
- External TCP, repeated TCP setup-time sample, HTTPS/TLS, HTTP, gateway ping, and bounded Windows `tracert`.
- Human-readable and JSON report modes.

### Windows GUI

- `requirements.txt`: PySide6 dependency.
- `gui.py`: desktop launcher.
- `src/network_guardian/gui.py`: main window, background QThread worker, overview, «Сеть и VPN», and expert JSON tabs.
- Owner previously confirmed the window opens. The supplied VPN-on/off reports confirm that the network/VPN tab is producing live adapter and route data. The owner confirmed that the GUI works correctly and remains responsive (2026-12-26).

### VPN and IPv4 routing

- VPN state values: `confirmed`, `likely_active`, `not_detected`, and `unknown`.
- Radmin VPN/Famatech is an overlay LAN adapter and is not sufficient evidence of an Internet-routing VPN tunnel. It remains visible in the adapter list as a separate network indicator. Teredo and generic Windows WAN Miniports are not standalone VPN evidence.
- `confirmed` means Windows returned an active VPN profile; it does not prove that route selection uses that profile.
- A profile is correlated only to an existing adapter by a verified InterfaceIndex or exact profile-name/adapter-name/alias match.
- If an active profile is not mapped, route-use correlation remains `unknown`.
- If no Internet-VPN signal is detected and the selected route is known, route use is `no` (meaning no detected VPN interface is selected, not proof that no proxy/undetected tunnel exists).
- Both per-user and all-user VPN profile queries must succeed before an empty result is treated as a complete profile inventory. A connected result from either query is enough to confirm an active profile.
- IPv4 routing reports /0 table analysis, split /1 analysis, and destination-specific routing separately. Find-NetRoute receives the first IPv4 address resolved for the user-entered target; when DNS yields no IPv4 address, this destination check is skipped rather than falling back to 1.1.1.1.
- The GUI shows IPv6 DNS answers separately and explains that Find-NetRoute was not executed when no IPv4 destination exists.
- Multiple /0 candidates on different interfaces are compared only when RouteMetric and InterfaceMetric are both present; their sum is used. InterfaceMetric is collected via Get-NetIPInterface, with a fallback to the numeric Met column from `netsh interface ipv4 show interfaces`. Metric source is exposed to the GUI. Conflicting observations remain unknown. If all /0 candidates belong to one interface, that interface can be identified without claiming a unique next hop. Missing metrics or ties across different interfaces produce `unknown`.
- The collector compares adapter and IPv4-route fingerprints again at the end of collection. A changed snapshot suppresses VPN and route conclusions; an unavailable final check is marked unverified.
- This start/end comparison is not atomic and can miss a transient network change that reverts before the final read.
- Do not rely on `EffectiveMetric` as a guaranteed Get-NetRoute CIM property. It may appear as a calculated field in formatted PowerShell output.
- QUEST 005 applies IPv4 longest-prefix match to the resolved target IP, then compares route + interface metrics among equally specific routes. It reports whether the table-derived interface agrees with Find-NetRoute; ties or incomplete metrics remain unknown.
- The first implementation analyzes only the first IPv4 A-record returned by the system resolver. Multiple A-record fan-out is deferred.
- Destination-specific route selection and VPN-interface correlation are not proof of successful external VPN egress.

## Owner live reports received — 2026-12-25

The owner supplied two complete GUI reports from the same Windows 10 machine.

### Happ/Xray TUN enabled

- VPN status is `likely_active` with medium confidence.
- The active Happ Tunnel adapter is Up and has an IPv4 address and tunnel DNS.
- The default-route table analysis is `unknown`: Happ has RouteMetric 0 but InterfaceMetric is missing, so the candidates cannot be compared safely.
- Find-NetRoute for 1.1.1.1 returns interface index 39, matching the Happ Tunnel adapter in that report.
- Radmin is shown separately as overlay networking; hidemy.name OpenVPN is disconnected.

**Conclusion:** Windows chooses the Happ interface for the specific destination 1.1.1.1. This is strong destination-specific route evidence, not proof of successful external VPN egress or of routing for every destination. The general /0 result correctly remains unknown while the interface metric is missing.

### Happ/Xray TUN disabled

- VPN status is `not_detected`.
- Both /0 route analysis and Find-NetRoute for 1.1.1.1 select Ethernet interface index 8.
- Happ Tunnel is absent from the adapter list in this snapshot.
- Radmin remains Up but does not trigger Internet VPN detection; hidemy.name OpenVPN remains disconnected.

**Conclusion:** The VPN-on and VPN-off reports are distinguished as expected. The two route-selection methods agree on Ethernet with the Internet VPN disabled.

## Next actions

1. Pull the latest branch and run `python -m compileall -q src tests` plus `python -m unittest discover -s tests -v` on the owner's Windows 10 installation.
2. Verify the GUI diagnosis with IPv6 enabled and disabled, including an interface with only a link-local address and a usable address without an IPv6 default route.
3. Check gateway probe behavior on a route with a real IPv6 next hop; treat no ICMPv6 reply as inconclusive.

## Documentation

The canonical master specification is:
`2.0 Network Guardian — единое техническое задание и регламент разработки.md`

Keep README, PROJECT_STATUS, TASKS, and this handoff aligned with the canonical specification.

## CI and verification boundary

- Prior QUEST 004.1 code commit `fc0ce0f` (run `51845173975`) passed compilation, live PowerShell collector smoke-test (`status: ok`), and 59/59 unit tests.
- QUEST 005 code/test commit `bc5fb1e1020381f0780f43db77a3966e3b74718c` (run `51848912707`) passed compilation, live PowerShell collector smoke-test (`status: ok`), and **65/65 unit tests** on Windows Server 2025 / Python 3.14.11 (2026-12-25).
- Owner's 59/59 local Windows 10 test run and GUI confirmation were completed before the new QUEST 005 code. Do not treat them as local verification of QUEST 005.

The owner ran `python -m compileall -q src tests` and `python -m unittest discover -s tests -v` on Windows 10 on 2026-12-26; all **59/59 tests passed** on the pre-QUEST 005 code. The owner then verified the QUEST 005 GUI behavior live with VPN off and on; both destination-route comparisons matched Windows Find-NetRoute and both snapshots were stable. The owner also checked `ipv6.google.com`: the system resolver returned no A record, and the Cloudflare resolver returned no A record but did return an AAAA record. The latest code now uses both address families to distinguish an IPv6-only target.

## Known limitations and deferred work

- Third-party VPN detection is heuristic. Absence of a detected adapter is not proof that no VPN or proxy is active.
- QUEST005 selects the first IPv4 A-record for its IPv4 route analysis. QUEST006 now performs IPv6 HTTPS/HTTP, full IPv6 longest-prefix/metric route-table analysis, split-tunnel detection, destination-specific Find-NetRoute comparison, VPN-interface correlation, and IPv6 snapshot consistency checks. Multiple AAAA fan-out remains deferred.
- Snapshot consistency is checked by comparing adapter and IPv4-route fingerprints at the start and end of collection. This is not atomic and can miss transient changes that revert before the final read.
- Local HTTP/SOCKS proxy detection, DNS/WebRTC leak checks, independent UDP AAAA comparison, multiple-AAAA fan-out, and external VPN egress verification are deferred.
- Do not record local IP addresses, private interface names, or other private network identifiers in public repository files.

## Working rules

- The owner is the product lead and runs/tests the program.
- Prefer small, testable changes and preserve existing files.
- Do not claim tests or GUI verification that have not actually run.
- Update PROJECT_STATUS.md, TASKS.md, and HANDOFF.md after significant milestones.

## DNS family-isolation follow-up — 2026-12-26

The owner confirmed that PowerShell resolves the AAAA record for `ipv6.google.com`, while Python 3.14.7 Winsock `getaddrinfo` returns 11004 for IPv6 even on `google.com`. `check_dns` now queries A and AAAA independently through Windows DNS Client (`Resolve-DnsName`). Regression tests cover IPv4-only, IPv6-only, dual-stack, NXDOMAIN, timeout, and malformed output. Windows CI run `51854952501` passed compilation, collector smoke test, and unit tests. Owner-side Windows 10 verification is pending. Expected result for `ipv6.google.com`: `status: no_ipv4_records`, empty IPv4 `addresses`, populated `ipv6_addresses`. IPv6 route selection remains out of scope.


## QUEST006 implementation notes — 2026-12-26

- New IPv6 transport deliberately connects to numeric AAAA addresses because the owner observed Winsock 11004 from Python 3.14.7 even while Windows DNS Client returned valid AAAA records.
- TLS still uses the original hostname for SNI and certificate validation; the numeric IPv6 address is used only for the TCP socket destination.
- IPv6 Find-NetRoute is a separate PowerShell query and is not included in the existing IPv4 snapshot fingerprint. Treat its result as a Windows destination-route selection only.
- IPv6 traceroute uses `tracert -6`; IPv4 continues using `tracert -4`.
- The expanded IPv6 route-table implementation and regression tests have been committed. Windows CI run `51857538951` passed compilation, live collector smoke test, and 82/82 unit tests. Owner-side Windows 10 validation remains required.


## IPv6 AddressState numeric-enum correction — 2026-12-26

Owner's latest report exposed a diagnostic interpretation bug, not a DNS or route-table parsing issue. Get-NetIPAddress.AddressState can be serialized as the numeric Windows NL_DAD_STATE enum in PowerShell JSON. The analyzer previously lowercased the raw value and compared it with the string preferred, so 4 was incorrectly treated as non-Preferred.

Implemented on dev/quest-001-diagnostic-core:
- Normalize numeric and textual forms: 0=invalid, 1=tentative, 2=duplicate, 3=deprecated, 4=preferred.
- Preserve address_state_raw and emit canonical address_state.
- Build address_state_counts from canonical names.
- GUI shows each IPv6 address with normalized state, raw Windows value, and address type.
- Regression tests cover all five numeric enum values and equivalent textual/numeric Preferred values.

Windows CI run 51860260910 passed compilation, the live Windows collector smoke test, and 96/96 unit tests. The owner's fresh Windows 10 GUI report confirms raw value 4 is shown as preferred and raw value 3 as deprecated, with canonical state counts. The diagnosis now reports no_default_route rather than the earlier false no_usable_address. The active non-link-local address is ULA (fdfd::/64), not a global IPv6 address; no IPv6 default or destination route exists, and Find-NetRoute still reports not_found. This correction fixes state interpretation only; it does not add a global IPv6 address or restore IPv6 Internet routing. Owner-side compileall and full local unit-suite rerun remain pending.


## Session handoff — 2026-12-26: IPv6 RA investigation

See [`docs/SESSION_NOTES_2026-12-26_IPV6_RA.md`](docs/SESSION_NOTES_2026-12-26_IPV6_RA.md) for the full session record. Key boundary: the supplied UTF-16 PktMon text export spans approximately 02:52:54–02:55:11 and contains IPv4/ARP packet records plus IPv6 component metadata, but no identifiable IPv6 Ethernet frames (`ethertype IPv6 / 0x86dd`) or ICMPv6 RA/RS/NS/NA packet records. This does not prove RA are absent on the network; capture scope/interface visibility must be validated. Firewall output so far does not prove RA blocking. Do not attribute the missing IPv6 route to Windows Firewall, the LAN router, or the ISP yet.

Next session: repeat PktMon on the physical Ethernet path with verified capture visibility and no overly narrow filter; correlate any RA source and MAC only after checking neighbor/ARP data. If needed, distinguish LAN-side router advertisements from WAN/provider-side behavior. Keep raw ETL/TXT and private network identifiers out of the public repository. No application code or network configuration was changed in this investigation.
