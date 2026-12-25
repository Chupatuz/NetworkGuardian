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
- [x] Install GUI dependency with `python -m pip install -r requirements.txt`.
- [x] Launch with `python gui.py` on Windows; owner reported that the window opened.
- [ ] Run diagnostics from the GUI and confirm the window remains responsive.
- [x] Confirm the interface/VPN tab and expert report show actual adapter data in the two reports supplied on 2026-12-25.
- [x] Run the original unit suite: 20/20 passed before QUEST 003 changes.
- [ ] Re-run the expanded unit suite after QUEST 003/004 changes.
- [ ] Review GUI layout at the owner's Windows display scaling.

## QUEST 003 — Network Interface & VPN Detection

**Status: IMPLEMENTED IN DEVELOPMENT BRANCH; expanded owner verification pending.**

- [x] Collect Windows adapter metadata, virtual/hardware hints, interface status, IP addresses, DNS, and gateways.
- [x] Read IP addresses and DNS servers independently by interface index instead of relying only on nested Get-NetIPConfiguration objects.
- [x] Set PowerShell redirected output to UTF-8 to preserve non-ASCII interface names.
- [x] Recognize additional VPN driver descriptions while retaining confidence-based classification.
- [x] Avoid choosing an arbitrary default route when multiple candidates lack comparable interface metrics.
- [x] Read IPv4 route and interface metrics separately; compare multiple routes only when both `RouteMetric` and `InterfaceMetric` are available.
- [x] Read active Windows VPN profiles when the cmdlets are available.
- [x] Classify VPN using multiple signals and confidence labels; interface name alone is not sufficient.
- [x] Separate VPN connection state from whether the selected default route uses a detected VPN adapter.
- [x] Add a dedicated «Сеть и VPN» GUI tab.
- [x] Add parser and collection tests for VPN adapters, false positives, active Windows VPN profiles, partial data, and missing/incomparable route metrics.
- [x] Verify that the GUI report displays the owner's live adapter data and Cyrillic labels in the supplied reports.
- [x] Owner ran the expanded local unit suite: **59/59 passed** (2026-12-26).
- [x] Owner confirmed the GUI works correctly and remains responsive (2026-12-26).

## QUEST 004 — VPN State & IPv4 Route Analysis

- [x] Separate VPN state from route-use analysis.
- [x] Define `confirmed`, `likely_active`, `not_detected`, and `unknown` outcomes with evidence source.
- [x] Map active Windows VPN profiles only to an existing adapter by a verified index or exact profile-name/alias match; keep route correlation unknown when an active profile is unmapped.
- [x] Collect all IPv4 routes and a normalized `Find-NetRoute` result for `1.1.1.1`.
- [x] Filter the mixed `Find-NetRoute` output to the `MSFT_NetRoute` object.
- [x] Report `/0`, split `/1` pair, and destination-specific `Find-NetRoute` independently.
- [x] Prefer longest-prefix match for a complete `/1` pair; report ties/incomplete metrics as unknown.
- [x] Add deterministic fixture tests for no VPN, Windows VPN, third-party tunnel, Ethernet default route, split `/1`, and ambiguous metrics.
- [x] Receive and review owner's live VPN-on and VPN-off reports (2026-12-25).
- [x] Confirm Find-NetRoute selects the Happ Tunnel interface for 1.1.1.1 in the VPN-on report.
- [x] Confirm both /0 analysis and Find-NetRoute select Ethernet in the VPN-off report.
- [x] Add a `netsh interface ipv4 show interfaces` fallback for InterfaceMetric when `Get-NetIPInterface` has no value.
- [x] Expose metric provenance in normalized route data and the GUI.
- [x] Add tests for netsh parsing, fallback selection, conflicting observations, duplicate null entries, and same-interface route candidates.
- [ ] Owner verifies whether netsh returns a usable metric for Happ on Windows 10. If not, retain `unknown` when competing interfaces cannot be compared.
- [x] Owner ran the expanded Windows 10 unit suite: **59/59 passed** (2026-12-26).
- [x] Owner confirmed GUI works correctly and remains responsive (2026-12-26).

## QUEST 004.1 — Correctness & Documentation

**Status: IMPLEMENTED IN DEVELOPMENT BRANCH; owner verification partially complete.**

- [x] Remove reliance on the formatted `EffectiveMetric` display field; compare only real route and interface metrics when both exist.
- [x] Keep missing route metrics as missing rather than substituting a sentinel value.
- [x] Verify a Windows VPN profile's interface index against the collected adapter list before using it for route correlation.
- [x] Keep route/VPN correlation unknown when a connected Windows VPN profile cannot be mapped.
- [x] Treat VPN profile enumeration as complete only when both per-user and all-user queries succeed; an active result from either scope still confirms an active profile.
- [x] Add regression fixtures for uncorrelated profiles and misleading EffectiveMetric input.
- [x] Align README, project status, handoff, and master specification with actual implementation and known limitations.
- [x] Remove the byte-identical duplicate master-spec file while retaining one canonical document.
- [x] Add Windows CI for compile checks and the unit suite.
- [x] GitHub Actions for commit `cac6a31`: compile check, live Windows PowerShell collector smoke-test, and **48/48 unit tests passed** (2026-12-24).

### QUEST 004.1.1 — False-positive VPN classification

- [x] Exclude Radmin VPN/Famatech overlay adapters from internet-tunnel detection.
- [x] Keep Radmin visible as a separate virtual overlay network indicator in the GUI.
- [x] Ensure Teredo and generic WAN Miniports do not independently trigger VPN status.
- [x] When no internet-VPN signal is detected and route selection is known, report route-through-detected-VPN as `no`.
- [x] Add regression coverage for Radmin-only and mixed Radmin/Teredo/WAN Miniport/Ethernet snapshots.
- [x] GitHub Actions for commit `cac6a31`: compile check, live Windows PowerShell collector smoke-test, and **48/48 unit tests passed** (2026-12-24).
- [x] Owner supplied a VPN-on report: Happ Tunnel detected as `likely_active`; Find-NetRoute for 1.1.1.1 selects its interface.
- [x] Owner supplied a VPN-off report: VPN `not_detected`; both route checks select Ethernet.
- [x] Radmin remains classified as overlay networking in both owner reports and does not trigger Internet VPN detection.
- [x] Add `netsh interface ipv4 show interfaces` as a fallback source for missing InterfaceMetric values.
- [x] Preserve metric provenance and reject disagreements between route, PowerShell, and netsh observations.
- [x] Identify the interface when every /0 candidate belongs to the same interface, without claiming a unique next hop.
- [x] Add start/end adapter and IPv4-route fingerprint comparison; suppress VPN/route conclusions for unstable snapshots.
- [x] Add regression tests for metric fallback, metric conflicts, same-interface candidates, and unstable snapshots.
- [x] GitHub Actions for commit `fc0ce0f` (run `51845173975`): compile check, live Windows collector `status: ok`, and **59/59 unit tests passed**.
- [ ] Owner checks whether netsh returns a usable metric for Happ on Windows 10.
- [x] Owner supplied VPN-on and VPN-off reports; both snapshots were `stable` (2026-12-25).
- [x] Owner ran the expanded Windows 10 unit suite: **59/59 passed** (2026-12-26).
- [ ] Owner verifies GUI responsiveness during a full diagnostic run.

## QUEST 007 — IPv6 configuration and cause-of-no-route diagnosis

### QUEST007 follow-up — address-state visibility

- [x] Preserve the full assigned IPv6 address inventory with interface index, address type, AddressState, prefix length, prefix origin, and whether the interface is active.
- [x] Count assigned unicast addresses separately from Preferred addresses; count link-local addresses regardless of address state.
- [x] Expose active interfaces whose IPv6 binding state could not be collected.
- [x] Show address-state counts and binding-evidence gaps in the GUI.
- [x] Add regression tests for Deprecated ULA, Preferred link-local, and missing active-interface binding evidence.
- [x] Windows CI for the numeric AddressState correction (run `51860260910`): compilation, live Windows collector smoke test, and **96/96 unit tests** passed.
- [x] Owner supplied a fresh Windows 10 GUI report (2026-12-26): numeric states are now normalized correctly (`4=preferred`, `3=deprecated`), raw values are retained, and counts are grouped by canonical state.
- [x] Owner report confirms the diagnosis now identifies `no_default_route` instead of incorrectly reporting `no_usable_address`; IPv6 route table and Find-NetRoute still show no route.
- [ ] Owner runs compileall and the full expanded unit suite locally on Windows 10.


**Status: implemented; Windows CI passed (92/92), owner-side Windows 10 verification pending.**

- [x] Collect per-interface IPv6 binding state through Windows Get-NetAdapterBinding (ms_tcpip6).
- [x] Collect IPv6 interface connection state and assigned addresses with address state.
- [x] Distinguish preferred non-link-local IPv6 unicast addresses from link-local fe80:: addresses; keep ULA separate from global/other unicast.
- [x] Diagnose IPv6 disabled on all observed active adapters only when every active adapter has an explicit disabled binding result.
- [x] Diagnose missing usable IPv6 unicast address and missing IPv6 default route separately.
- [x] Probe each IPv6 default-route next hop with one scoped ICMPv6 ping when a gateway exists.
- [x] Treat a gateway ping timeout as low-confidence gateway_no_reply, never as proof that the gateway is unreachable.
- [x] Include IPv6 addresses, bindings, interfaces, and route table in the start/end snapshot consistency check.
- [x] Preserve unknown when the snapshot is unstable/unverified or evidence is incomplete.
- [x] Show the cause and confidence in the «Сеть и VPN» GUI section.
- [x] Add regression tests for disabled binding, link-local-only, missing default route, destination-specific route, gateway reply/no-reply, and unstable snapshots.
- [x] Windows CI for final QUEST007 code commit 6d032f1 (run 51859249947): compilation passed, live Windows network collector smoke test passed, and 92/92 unit tests passed.
- [ ] Pull the branch and validate the new live IPv6 configuration fields on owner Windows 10 with IPv6 enabled and disabled.

**Interpretation boundary:** gateway_no_reply means only that one ICMPv6 echo request received no response. Firewalls and router policy can suppress ICMPv6; the app must not call the gateway unreachable based on this alone. The code does not change Windows network settings.

## QUEST 005 — Destination-specific IPv4 route analysis

**Status: IMPLEMENTED — Windows DNS Client now resolves A and AAAA independently; CI passed, owner-side verification pending.**

- [x] Resolve the entered domain through the system DNS resolver before collecting route data.
- [x] Pass the first resolved IPv4 address to the Windows route collector; do not silently substitute 1.1.1.1 when DNS has no IPv4 answer.
- [x] Ask Windows `Find-NetRoute` for the actual resolved destination.
- [x] Analyze all collected IPv4 prefixes using longest-prefix match, then compare RouteMetric + InterfaceMetric only among equally specific candidates.
- [x] Keep equal-cost or incomplete cross-interface choices as `unknown`.
- [x] Compare the table-derived interface with Windows Find-NetRoute and report match/mismatch/unverified separately.
- [x] Correlate the destination-selected interface with detected VPN interfaces without claiming successful external VPN egress.
- [x] Display the destination IP, selected interface, comparison, and VPN correlation in the GUI.
- [x] Add unit tests for longest-prefix selection, metric ties, unstable snapshots, and invalid destination input.
- [x] GitHub Actions for code/test commit `bc5fb1e` (run `51848912707`): compile, Windows collector smoke-test, and **65/65 unit tests passed**.
- [x] Owner verified destination-specific routing in GUI with VPN off and on (2026-12-26): both snapshots `stable`; table analysis and Find-NetRoute agreed (`match`); Ethernet selected without VPN and Happ tunnel selected with VPN; VPN correlation `no` / `yes` respectively.
- [x] Check the owner's available non-default routes: no meaningful more-specific public Internet prefix was present; local, loopback, multicast, and overlay routes are not valid substitutes for this test.
- [x] Owner tested `ipv6.google.com`: system DNS and Cloudflare returned AAAA but no A record; destination-specific IPv4 routing was correctly skipped.
- [x] Resolve A and AAAA independently through Windows DNS Client (`Resolve-DnsName`); do not rely on Winsock `getaddrinfo` for IPv6 results on the owner's Windows environment.
- [x] Display the IPv6-only DNS result and explain that Find-NetRoute was skipped because no IPv4 destination exists.
- [x] Add regression tests for IPv6-only DNS, dual-stack DNS, and skipping destination routing without IPv4.
- [ ] Run the updated compile check and full test suite on the owner's Windows 10 machine.

Deferred: multiple A-record destination fan-out, IPv6 route selection, local HTTP/SOCKS proxy discovery, DNS/WebRTC leak checks, and external VPN egress verification.

- [x] Follow-up fix: query A and AAAA through Windows DNS Client (`Resolve-DnsName`) instead of Winsock `getaddrinfo`, which failed to return IPv6 answers on the owner's Windows/Python environment.
- [x] Windows CI: compile, live collector smoke test, and complete unit suite passed for the Windows DNS Client implementation (run `51854952501`).
- [x] Owner confirmed `ipv6.google.com` returns an AAAA address, no A address, and `no_ipv4_records`; a dual-stack google.com result also contains both families (2026-12-26).


## QUEST 006 — IPv6 diagnostics

**Status: IPv6 transport, routing, and the wrapped-error/no-A regression fixes verified by owner on Windows 10. QUEST007 configuration diagnosis is implemented in the development branch; CI and owner verification are pending.**

- [x] Keep Windows DNS Client A/AAAA answers separate.
- [x] Add IPv6 TCP/TLS and HTTPS checks using validated numeric AAAA addresses, preserving hostname SNI and certificate validation.
- [x] Add IPv6 HTTP page request and IPv6 traceroute.
- [x] Collect the IPv6 route table, per-interface IPv6 metrics, and destination-specific Windows Find-NetRoute result.
- [x] Apply IPv6 longest-prefix match and compare RouteMetric + InterfaceMetric only when both are available and unambiguous.
- [x] Analyze IPv6 default route and the ::/1 + 8000::/1 split-tunnel pair.
- [x] Compare table-derived destination interface with Windows Find-NetRoute.
- [x] Correlate selected IPv6 interface with already detected VPN tunnel interfaces without claiming external VPN egress.
- [x] Compare initial/final IPv6 route and adapter snapshots; suppress route/VPN conclusions if the snapshot changed.
- [x] Classify Windows error 10051 as unavailable IPv6 route rather than a generic connection failure.
- [x] Preserve the original Winsock exception as the cause when the numeric IPv6 socket wrapper adds hostname context; classify wrapped 10051 as `no_route`.
- [x] Skip IPv4 HTTP/HTTPS checks and report `not_available` when Windows DNS returns no IPv4 A-records.
- [x] Display IPv6 destination route, default route, split tunnel, Find-NetRoute agreement, VPN correlation, and snapshot consistency in the GUI.
- [x] Add regression tests for longest-prefix selection, metric selection/ties, split tunnel, VPN correlation, missing route, unstable snapshot, and network-unreachable classification.
- [x] Windows CI commit 364cf1e (run 51857538951): compile passed, live Windows collector smoke test passed, and 82/82 unit tests passed.
- [x] Owner tested `ipv6.google.com` and `google.com` with Happ enabled (2026-12-26): AAAA resolution succeeded for both, IPv6 route-table snapshots were stable with no matching route, and IPv6 `Find-NetRoute` reported network unreachable.
- [x] Owner confirmed dual-stack IPv4 HTTP/HTTPS works while IPv6 transport fails independently; IPv6-only target has no A-record and no IPv4 route analysis.
- [x] Owner verified wrapped WinError 10051 classification as no_route and no-A IPv4 HTTP/HTTPS as not_available in fresh Windows 10 GUI reports.
- [ ] Re-run the GUI checks and confirm WinError 10051 is displayed as `no_route`, and IPv4 HTTP/HTTPS are `not_available` for IPv6-only names.

**Remaining scope:** independent UDP AAAA resolver comparison, multiple-AAAA fan-out, full IPv6 metric fallback validation on the owner's machine, and external VPN egress verification.


## IPv6 AddressState numeric-enum correction — 2026-12-26

- [x] Normalize Windows NL_DAD_STATE numeric values: 0=Invalid, 1=Tentative, 2=Duplicate, 3=Deprecated, 4=Preferred.
- [x] Preserve the raw Windows AddressState value alongside the normalized state in each IPv6 address inventory record.
- [x] Count address states by normalized names so numeric PowerShell JSON output cannot be mistaken for an unknown/non-Preferred state.
- [x] Show normalized and raw address-state values in the GUI.
- [x] Add regression coverage for all five numeric states and for textual/numeric Preferred equivalence.
- [x] Windows CI run 51860260910: compile passed, live Windows collector smoke test passed, and 96/96 unit tests passed. Owner-side Windows 10 verification remains pending.
