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

## Current verified state — 2026-12-24

The owner ran the following on their Windows machine:

```bat
python -m unittest discover -s tests -v
python main.py
```

Result: **12/12 unit tests passed**.

Live diagnostic checks succeeded:
- Local IPv4: `192.168.0.10`
- Default gateway: `192.168.0.1`; ICMP check succeeded.
- External TCP to `1.1.1.1:443`: succeeded.
- Stability sample: 5/5 TCP attempts succeeded.
- DNS for `example.com`: two IPv4 addresses returned.
- HTTPS/TLS: TLSv1.3 succeeded.
- HTTP: 200 OK.
- Route parsing: one hop (`172.66.147.243`) with three responses was parsed from Windows `tracert` output.

The latest verified console output did not include a JSON-mode run. JSON mode worked in an earlier run, but recheck it after the latest parser update:

```bat
python main.py --json
```

## Current implementation

- Local IPv4 and default gateway detection.
- Gateway ICMP check.
- External TCP connectivity check.
- Five-attempt TCP connection stability sample.
- System DNS resolution and common error classification.
- Configured Windows IPv4 DNS server discovery per interface through PowerShell.
- Independent DNS A-record query to Cloudflare `1.1.1.1` over UDP/53, with response validation and result classification.
- System/independent DNS answer comparison; differing CDN answers are not treated as faults.
- HTTPS/TLS handshake.
- HTTP status check.
- Bounded Windows `tracert` parsing, including Russian `мс` output.
- Human-readable and JSON report modes.

QUEST 002 code and tests have been committed to the development branch. The new tests and live DNS behavior have **not yet been verified on the owner's Windows machine**.

Key source and test files:
- `main.py`
- `src/network_guardian/diagnostic_core.py`
- `tests/test_diagnostic_core.py`

## Important interpretation limits

- TCP setup timings are not ICMP latency or packet-loss measurements.
- Five attempts are only a short sample.
- One parsed route hop is not a complete route map.
- Missing traceroute replies do not prove a network fault or blocking.
- Different DNS answers can be normal because of CDN/geographic routing.
- Do not claim censorship, filtering, or a specific cause from one failed test.

## Next task

**QUEST 002 — DNS Diagnostics**

1. Identify DNS servers configured in Windows with a robust, testable method.
2. Test the Windows system resolver.
3. Compare with an independent resolver, initially Cloudflare 1.1.1.1.
4. Distinguish timeout, NXDOMAIN, connection failure, and successful resolution.
5. Explain differing answers carefully; do not treat different CDN IPs alone as a fault.
6. Add unit tests and verify on the owner's PC.

Before or alongside DNS work, re-run `python main.py --json` after the latest route parser update.

## Working rules

- The owner is the product lead and runs/tests the program.
- ChatGPT is the technical partner: architecture, code, tests, debugging, and explanations.
- Claude is not required; do not block development on access to another AI.
- Prefer small, testable changes and preserve existing files.
- Do not claim local verification until the owner provides command output.
- Update `PROJECT_STATUS.md`, `TASKS.md`, and this handoff after significant milestones.
- Keep secrets and personal data out of the public repository.
