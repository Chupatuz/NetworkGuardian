# HANDOFF — Network Guardian

This file is the continuity note for continuing work in another ChatGPT conversation or account. The repository and its committed files are the source of truth; do not rely on chat memory alone.

## Project

Network Guardian is a Windows network diagnostics application. Its first audience is Russian-speaking internet users. The product should explain what was tested and distinguish confirmed facts from assumptions.

## Repository

- Repository: https://github.com/Chupatuz/NetworkGuardian
- Main branch: `main`
- Active development branch: `dev/quest-001-diagnostic-core`
- Local project directory: `E:\GitHub\NetworkGuardian`
- Do not develop directly on `main`; continue on the development branch until the quest is reviewed.

## Owner's environment

- Windows 10
- Python 3.14.7
- pip 26.2.1
- Git 2.54.0.windows.1

## Verified diagnostic-core state — 2026-12-24

The owner ran:

```bat
python -m unittest discover -s tests -v
python main.py --json
```

Result: **20/20 unit tests passed**. JSON output was valid.

The live report confirmed successful external TCP, a 5/5 TCP stability sample, successful system DNS and independent Cloudflare DNS with matching IPv4 answers, TLS 1.3, and HTTP 200. The gateway did not reply to ICMP in the reported run; that does not prove a gateway fault.

The owner also reported configured DNS on a VPN/tunnel interface and an Ethernet interface. Treat these as local observations only. Do not write local IP addresses, interface names, or other private network identifiers into public repository documentation. The earlier report did not prove which interface Windows used for its system DNS query.

## Current implementation

### Diagnostic core
- `main.py` remains the CLI entry point.
- `src/network_guardian/diagnostic_core.py` contains the existing diagnostic functions and `run_diagnostics(target)`.
- System DNS and per-interface configured IPv4 DNS discovery.
- Independent Cloudflare UDP/53 DNS A query and answer comparison.
- External TCP, stability sample, HTTPS/TLS, HTTP, gateway ping, and bounded Windows `tracert`.
- Human-readable and JSON report modes.

### Windows GUI — implemented and launch-confirmed by owner
- `requirements.txt`: PySide6 dependency.
- `gui.py`: desktop launcher.
- `src/network_guardian/gui.py`: PySide6 main window, target input, background QThread worker, overview cards, and expert JSON tab.
- The GUI displays configured DNS servers together with Windows interface names.
- A dedicated «Сеть и VPN» tab now lists adapter metadata, IP/DNS/gateway details, default routes, VPN connection state, and route usage.
- VPN classification uses active Windows VPN profiles or known tunnel/VPN driver-description indicators. A name match alone is not enough.
- After the first owner report, IP/DNS collection was changed to query Get-NetIPAddress and Get-DnsClientServerAddress independently and join by interface index. PowerShell output is explicitly UTF-8.
- Added known driver-description indicators for additional VPN clients. Active adapter with a recognized driver is reported as likely VPN, not confirmed.
- If multiple default routes cannot be ranked because effective metrics are missing, the GUI no longer claims one is selected. The collector reads `EffectiveMetric` from `Get-NetRoute` directly; this remains usable when `Get-NetIPInterface.InterfaceMetric` is null. A valid effective metric of 0 is preserved. An IPv4 next hop of 0.0.0.0 is described as on-link.
- The owner reported that the initial GUI window opened successfully. Full diagnostics in the GUI and the new tab still need verification.
- The diagnostic core public interface and CLI/JSON entry point were not changed.

## Owner verification still pending

The owner confirmed that the initial GUI window opened. Ask the owner to pull the latest branch and verify the full diagnostic and new interface/VPN tab:

```powershell
cd /d E:\GitHub\NetworkGuardian
python -m pip install -r requirements.txt
python gui.py
```

Then run a diagnostic from the GUI, check that the window stays responsive, inspect the expert tab for the VPN/tunnel interface, and re-run:

```powershell
python -m unittest discover -s tests -v
python main.py --json
```

Do not claim local GUI verification until the owner provides the output.

## Important interpretation limits

- TCP setup timings are not ICMP latency or packet-loss measurements.
- Five attempts are only a short sample.
- One parsed route hop is not a complete route map.
- Missing traceroute replies do not prove a network fault.
- Different DNS answers can be normal because of CDN/geographic routing.
- VPN discovery is heuristic for third-party tunnel clients. «VPN не обнаружен» is not proof that no VPN or proxy is active.
- IPv4 route reporting now separates `/0` route-table analysis, split `/1` longest-prefix analysis, and destination-specific `Find-NetRoute` for `1.1.1.1`. It does not inspect every destination or IPv6 and is not packet-level proof of successful VPN egress.
- Interface names and DNS settings alone do not prove VPN state or actual route selection.
- Do not claim censorship, filtering, or a specific cause from one failed test.

## QUEST 003 — Network Interface & VPN Detection

Implemented in the active development branch. `src/network_guardian/diagnostic_core.py` collects Windows adapter metadata, IP/DNS/gateway configuration, IPv4 default routes and interface metrics, and active Windows VPN profiles. `parse_network_snapshot` normalizes the results, estimates VPN state using multiple signals, and distinguishes an active VPN connection from use of the selected default route. The GUI has a «Сеть и VPN» tab. Unit tests cover virtual VPN adapter detection, name-only false positives, Windows VPN profiles, empty/invalid data, and effective route selection.

**Owner verification pending:** pull the branch, run the expanded test suite, run a complete GUI diagnostic, and confirm that IP/DNS fields populate, Cyrillic names render correctly, the active tunnel is marked as likely VPN, and the selected route matches Windows `EffectiveMetric` values (including zero when interface metric is null).

Deferred Testing-stage items: DNS SERVFAIL/REFUSED and malformed-packet tests, IPv6/AAAA support, offline behavior, and networks blocking direct UDP/53.

## Working rules

- The owner is the product lead and runs/tests the program.
- ChatGPT is the technical partner: architecture, code, tests, debugging, and explanations.
- Prefer small, testable changes and preserve existing files.
- Do not claim local verification until the owner provides command output.
- Update `PROJECT_STATUS.md`, `TASKS.md`, and this handoff after significant milestones.
- Keep secrets and personal data out of the public repository.


## QUEST 004 — VPN state and IPv4 route analysis (implemented; owner verification pending)

The development branch now reports VPN state independently from IPv4 route selection.

- VPN state values: `confirmed` (active `Get-VpnConnection` profile), `likely_active` (Up adapter with known tunnel-driver indicators), `not_detected`, and `unknown` on collection failure.
- Active Windows VPN profiles are mapped to an adapter `InterfaceIndex` by explicit index or profile-name/interface-alias matching. If no mapping is possible, the profile remains confirmed but cannot be used to claim route-through-VPN.
- The collector gathers all IPv4 routes and normalizes `Find-NetRoute -RemoteIPAddress 1.1.1.1`.
- `Find-NetRoute` returns mixed CIM objects; only `MSFT_NetRoute` is retained. The selected route for the control destination is displayed separately from route-table analysis.
- `/0` candidates are ranked only when metrics are comparable; a tie or missing metrics yields `unknown`.
- A complete `0.0.0.0/1` + `128.0.0.0/1` pair is analyzed separately and takes precedence over `/0` by longest-prefix match.
- The first version explicitly excludes HTTP/SOCKS proxies, DNS/WebRTC leak detection, IPv6 route selection, and external VPN egress verification.

Six deterministic fixture scenarios cover no VPN, Windows VPN, third-party tunnel, VPN up with Ethernet default route, split `/1` routes, and tied/incomplete metrics. The expanded suite and GUI still require owner execution on Windows 10.
