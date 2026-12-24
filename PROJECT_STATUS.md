# PROJECT STATUS

**Project:** Network Guardian  
**Date:** 2026-12-24  
**Current stage:** QUEST 003 — Network Interface & VPN Detection (implemented in development branch; owner verification pending)  
**Active development branch:** `dev/quest-001-diagnostic-core`

## Implemented

### Diagnostic core
- Windows IPv4 default gateway and local IPv4 detection.
- Gateway ICMP check with safe interpretation.
- External TCP connectivity check and repeated TCP setup-time sample.
- System DNS resolution and common error classification.
- Windows per-interface IPv4 DNS server discovery using PowerShell.
- Independent DNS A-record query to Cloudflare `1.1.1.1` over UDP/53.
- DNS response parsing and system/independent answer comparison.
- HTTPS/TLS handshake, HTTP response status, and bounded Windows route tracing.
- Human-readable and JSON reports.

### Windows interface — initial implementation
- PySide6 dependency declared in `requirements.txt`.
- Separate desktop launcher: `python gui.py`.
- Main window with domain input and Run Diagnostics action.
- Diagnostic work runs in a QThread, outside the UI thread.
- Overview cards for internet, DNS, website, and gateway results.
- Expert tab displays the complete JSON report.
- DNS interface names and configured servers are visible in the overview and expert report.
- Dedicated «Сеть и VPN» tab lists Windows adapters, status, virtual/hardware hints, IP addresses, DNS, gateways, and default-route information.
- VPN status uses active Windows VPN profiles and multiple adapter metadata signals, including known tunnel-driver descriptions; interface names alone are not treated as proof.
- IP addresses and DNS are collected independently by interface index using Get-NetIPAddress and Get-DnsClientServerAddress, avoiding dependence on nested Get-NetIPConfiguration serialization.
- PowerShell redirected output explicitly uses UTF-8 so non-ASCII interface names are preserved.
- Default-route selection is withheld when multiple candidate routes have no comparable effective metrics; on-link next hops are identified as such. Windows `EffectiveMetric` is read directly from `Get-NetRoute`, so a null `InterfaceMetric` does not discard an available effective metric.
- Selected IPv4 default route uses Windows `Get-NetRoute.EffectiveMetric` when available. If absent, the parser falls back to route metric + interface metric only when both are known. A valid effective metric of zero is preserved. VPN connection state and selected default-route usage are reported separately.
- Existing `python main.py` and `python main.py --json` entry points are unchanged.

## Latest owner verification of diagnostic core

**Environment:** Windows 10 / Python 3.14.7  
**Date:** 2026-12-24

- Unit tests: **20/20 passed** in the owner's latest run before QUEST 003 additions. The expanded suite has not yet been run by the owner.
- External TCP: succeeded.
- TCP stability sample: 5/5 successful.
- System DNS and independent Cloudflare UDP/53 DNS query both succeeded and returned the same two IPv4 addresses for `example.com`.
- DNS comparison: `same`.
- HTTPS/TLS: TLSv1.3.
- HTTP: 200 OK.
- Gateway ping did not receive a reply in that run; this alone is not evidence of gateway failure.
- The owner reported configured DNS on both a VPN/tunnel interface and an Ethernet interface. The report alone does not establish which interface Windows selected for the system DNS lookup.

No local IP addresses or private network identifiers are recorded here.

## Measurement limits and interpretation

- TCP setup timings are not ICMP round-trip time or packet-loss measurements.
- Five attempts are only a short sample.
- A partial traceroute result is not a complete end-to-end route map.
- Missing traceroute replies do not prove a network fault.
- Different DNS answers can be normal because of CDNs and geographic routing.
- Interface names and DNS settings are not sufficient by themselves to prove VPN state or route selection.
- Third-party VPN detection remains heuristic; «VPN не обнаружен» is not proof that no VPN or proxy is active.
- Route-use reporting currently evaluates the selected IPv4 default route, not every destination and not IPv6. If route metrics are incomplete across multiple candidates, the selected route remains unknown.
- No conclusion about censorship or blocking is made from one failed check.

## Verification status

The owner previously confirmed that the PySide6 GUI opens and that the original 20-test suite passes. Running a complete diagnostic from the GUI, confirming responsiveness, and checking the new QUEST 003 interface/VPN tab remain pending. The initial QUEST 003 GUI report exposed missing IP/DNS fields, broken Cyrillic display, and an unrecognized tunnel adapter. Those collection issues were corrected. A subsequent owner route-table report showed that Windows exposes `EffectiveMetric` even when `Get-NetIPInterface.InterfaceMetric` is null; the parser now consumes that value directly. The expanded tests and corrected GUI output have not yet been run on the owner's machine.

## Next action

Pull the latest development branch, run the expanded unit suite, launch the GUI, and inspect «Сеть и VPN». Confirm that addresses/DNS are populated, Russian adapter names are readable, the tunnel adapter is marked as likely VPN, and the selected route matches Windows `EffectiveMetric` values (including zero).

Deferred Testing-stage work: DNS SERVFAIL/refused and malformed-packet tests, IPv6/AAAA support, offline behavior, and direct UDP/53 blocked scenarios.


## QUEST 004 — VPN state and IPv4 route analysis

Implemented in the development branch; Windows owner verification pending.

- VPN state is independent from route selection: `confirmed` (active Windows VPN profile), `likely_active` (active recognized virtual tunnel adapter), `not_detected`, or `unknown` when collection is incomplete.
- Active Windows VPN profiles are mapped to adapter interface indexes using an explicit profile index when available, otherwise matching the profile name to the adapter/interface alias.
- IPv4 route reporting separates default `/0` analysis, a complete split-tunnel `/1` pair, and `Find-NetRoute` for the diagnostic destination `1.1.1.1`.
- The collector filters the mixed `Find-NetRoute` output to the `MSFT_NetRoute` CIM object and does not mistake the accompanying IP-address object for a route.
- A complete `/1` pair is treated as more specific than `/0`; ties and incomplete metrics remain `unknown`.
- Local HTTP/SOCKS proxy detection, DNS/WebRTC leak checks, IPv6 route analysis, and external VPN egress verification are intentionally deferred.

The automated fixture suite was expanded. No claim is made that the code has been run on the owner's Windows machine; owner verification remains pending.
