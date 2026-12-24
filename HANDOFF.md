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

**QUEST 004.1 — Correctness & Documentation.** Implementation changes are in the development branch. Owner verification is pending. Do not begin the next feature until the owner runs the expanded tests and checks the GUI report. Latest owner report exposed a false positive from an active Radmin overlay adapter; QUEST 004.1.1 corrects this and awaits re-test.

## Current implementation

### Diagnostic core
- `main.py` remains the CLI entry point.
- `src/network_guardian/diagnostic_core.py` contains the existing diagnostics and `run_diagnostics(target)`.
- System DNS, configured DNS servers, independent Cloudflare UDP/53 A query and answer comparison.
- External TCP, repeated TCP setup-time sample, HTTPS/TLS, HTTP, gateway ping, and bounded Windows `tracert`.
- Human-readable and JSON report modes.

### Windows GUI
- `requirements.txt`: PySide6 dependency.
- `gui.py`: desktop launcher.
- `src/network_guardian/gui.py`: main window, background QThread worker, overview, «Сеть и VPN», and expert JSON tabs.
- Owner previously confirmed the window opens; full diagnostic/report verification after QUEST 003/004 changes is still pending.

### VPN and IPv4 routing
- VPN state values: `confirmed`, `likely_active`, `not_detected`, and `unknown`.
- Radmin VPN/Famatech is an overlay LAN adapter and is not sufficient evidence of an Internet-routing VPN tunnel. It remains visible in the adapter list as a separate network indicator. Teredo and generic Windows WAN Miniports are not standalone VPN evidence.
- `confirmed` means Windows returned an active VPN profile; it does not prove that route selection uses that profile.
- A profile is correlated only to an existing adapter by a verified InterfaceIndex or exact profile-name/adapter-name/alias match.
- If an active profile is not mapped, route-use correlation remains `unknown`.
- If no Internet-VPN signal is detected and the selected route is known, route use is `no` (meaning no detected VPN interface is selected, not proof that no proxy/undetected tunnel exists).
- Both per-user and all-user VPN profile queries must succeed before an empty result is treated as a complete profile inventory. A connected result from either query is enough to confirm an active profile.
- IPv4 routing reports /0 table analysis, split /1 analysis, and Find-NetRoute for 1.1.1.1 separately.
- Multiple /0 candidates are compared only when RouteMetric and InterfaceMetric are both present; their sum is used. Missing metrics and ties produce `unknown`.
- Do not rely on `EffectiveMetric` as a guaranteed Get-NetRoute CIM property. It may appear as a calculated field in formatted PowerShell output.
- Find-NetRoute is destination-specific and is not proof of successful external VPN egress.

## Documentation

The canonical master specification is:
`2.0 Network Guardian — единое техническое задание и регламент разработки.md`

A second root file with byte-identical content was removed. Keep README, PROJECT_STATUS, TASKS, and this handoff aligned with the canonical specification.

## Owner verification

The original 20-test suite passed on the owner's Windows machine before QUEST 003/004 changes. GitHub Actions on Windows Server 2025 / Python 3.14.11 passed compilation, ran the live PowerShell collector successfully (`status: ok`, 6 adapters), and passed all **47/47 unit tests** for commit `e8e4fe9`. The network snapshot collector allows up to 20 seconds for cold PowerShell startup. The owner still needs to run the expanded suite on the actual Windows 10 machine and inspect the live VPN/route collection.

Run from the project root:

```bat
cd /d E:\GitHub\NetworkGuardian
python -m compileall -q src tests
python -m unittest discover -s tests -v
python gui.py
```

Inspect the «Сеть и VPN» tab, especially:
- IP/DNS values are populated and Cyrillic names render correctly.
- VPN status and profile-to-adapter mapping are shown separately.
- If a Windows VPN profile is unmapped, route use is `unknown`, not `no`.
- Multiple /0 routes with a missing metric remain unselected.
- Find-NetRoute for 1.1.1.1 appears separately from /0 and /1.

Do not claim local verification until the owner provides command output. GitHub CI runs compile checks and unit tests on a clean Windows runner but cannot reproduce the owner's actual VPN/network environment.

## Known limitations and deferred work

- Third-party VPN detection is heuristic. Radmin VPN/Famatech is intentionally classified as a virtual overlay network, not an Internet VPN tunnel; verify this distinction with the owner before expanding detection markers.
- The current Find-NetRoute destination is fixed at 1.1.1.1.
- Collection is sequential in one PowerShell process; network changes during collection may produce a mixed-time snapshot.
- Local HTTP/SOCKS proxy detection, DNS/WebRTC leak checks, IPv6 route selection, and external VPN egress verification are deferred.
- Do not record local IP addresses, private interface names, or other private network identifiers in public repository files.

## Working rules

- The owner is the product lead and runs/tests the program.
- Prefer small, testable changes and preserve existing files.
- Do not claim tests or GUI verification that have not actually run.
- Update PROJECT_STATUS.md, TASKS.md, and HANDOFF.md after significant milestones.
