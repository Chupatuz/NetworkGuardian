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

The owner also reported two interfaces with configured DNS: a VPN/tunnel interface named `happ-xray` and an Ethernet interface. Treat these as local observations only. Do not write local IP addresses or private network identifiers into public repository documentation. The report does not prove which interface Windows used for its system DNS query.

## Current implementation

### Diagnostic core
- `main.py` remains the CLI entry point.
- `src/network_guardian/diagnostic_core.py` contains the existing diagnostic functions and `run_diagnostics(target)`.
- System DNS and per-interface configured IPv4 DNS discovery.
- Independent Cloudflare UDP/53 DNS A query and answer comparison.
- External TCP, stability sample, HTTPS/TLS, HTTP, gateway ping, and bounded Windows `tracert`.
- Human-readable and JSON report modes.

### Windows GUI — initial implementation committed
- `requirements.txt`: PySide6 dependency.
- `gui.py`: desktop launcher.
- `src/network_guardian/gui.py`: PySide6 main window, target input, background QThread worker, overview cards, and expert JSON tab.
- The GUI displays configured DNS servers together with Windows interface names. This makes a VPN/tunnel adapter visible in the report but does not yet classify VPN state reliably.
- The diagnostic core public interface and CLI/JSON entry point were not changed.

## Owner verification still pending

The GUI code has been committed to the development branch but has **not** been run on the owner's Windows machine yet. Ask the owner to run:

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
- Interface names and DNS settings alone do not prove VPN state or actual route selection.
- Do not claim censorship, filtering, or a specific cause from one failed test.

## Next task

Complete Stage 2 verification on the owner's Windows machine. Fix any runtime or layout issues found. Then improve interface metadata and VPN classification using reliable Windows adapter properties, while keeping the diagnostic core and CLI/JSON compatibility.

Deferred Testing-stage items: DNS SERVFAIL/REFUSED and malformed-packet tests, IPv6/AAAA support, offline behavior, and networks blocking direct UDP/53.

## Working rules

- The owner is the product lead and runs/tests the program.
- ChatGPT is the technical partner: architecture, code, tests, debugging, and explanations.
- Prefer small, testable changes and preserve existing files.
- Do not claim local verification until the owner provides command output.
- Update `PROJECT_STATUS.md`, `TASKS.md`, and this handoff after significant milestones.
- Keep secrets and personal data out of the public repository.
