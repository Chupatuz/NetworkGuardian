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
- VPN status uses active Windows VPN profiles and multiple adapter metadata signals; interface names alone are not treated as proof.
- Selected IPv4 default route is estimated using route metric plus interface metric. VPN connection state and route usage are reported separately.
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
- Route-use reporting currently evaluates the selected IPv4 default route, not every destination and not IPv6.
- No conclusion about censorship or blocking is made from one failed check.

## Verification status

The owner previously confirmed that the PySide6 GUI opens and that the original 20-test suite passes. Running a complete diagnostic from the GUI, confirming responsiveness, and checking the new QUEST 003 interface/VPN tab remain pending. The new QUEST 003 tests have not yet been run on the owner's machine.

## Next action

Pull the development branch, run the expanded unit suite, launch the GUI, and inspect «Сеть и VPN» during a complete diagnostic. Confirm that adapter classification and the selected default route match Windows network settings.

Deferred Testing-stage work: DNS SERVFAIL/refused and malformed-packet tests, IPv6/AAAA support, offline behavior, and direct UDP/53 blocked scenarios.
