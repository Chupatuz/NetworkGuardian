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

Result: **20/20 unit tests passed** in the latest run, including the new DNS tests.

Live diagnostic checks succeeded:
- Local IPv4: `192.168.0.10`
- Default gateway: `192.168.0.1`; ICMP check succeeded.
- External TCP to `1.1.1.1:443`: succeeded.
- Stability sample: 5/5 TCP attempts succeeded.
- DNS for `example.com`: two IPv4 addresses returned.
- HTTPS/TLS: TLSv1.3 succeeded.
- HTTP: 200 OK.
- Route parsing: one hop (`172.66.147.243`) with three responses was parsed from Windows `tracert` output.

The owner also ran `python main.py --json` successfully after the route parser and DNS updates. JSON output was valid.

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

QUEST 002 code and tests are committed to the development branch and were verified by the owner on Windows on 2026-12-24. The test suite passed **20/20**. Windows DNS configuration discovery succeeded; the system resolver and direct Cloudflare `1.1.1.1` UDP/53 query both returned the same two IPv4 addresses for `example.com`. The DNS comparison reported `same`. DNS configuration discovery took about 1431 ms; the independent query took about 0.9 ms. IPv6/AAAA, offline behavior, and networks blocking direct UDP/53 remain untested.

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

**Stage 2 — Windows Interface**

Start planning and implementing a Windows desktop interface around the existing diagnostic core. Do not rewrite the diagnostic core or break CLI/JSON compatibility.

Suggested first milestone:
1. Choose and document the GUI toolkit/dependency.
2. Create a main window with a clear Run Diagnostics action.
3. Display a concise ordinary-user summary plus detailed expert results.
4. Preserve the existing `python main.py` and `python main.py --json` workflows.

Deferred Testing-stage items: DNS SERVFAIL/REFUSED and malformed-packet tests, IPv6/AAAA support, and offline/direct-UDP-blocked scenarios.
## Working rules

- The owner is the product lead and runs/tests the program.
- ChatGPT is the technical partner: architecture, code, tests, debugging, and explanations.
- Claude is not required; do not block development on access to another AI.
- Prefer small, testable changes and preserve existing files.
- Do not claim local verification until the owner provides command output.
- Update `PROJECT_STATUS.md`, `TASKS.md`, and this handoff after significant milestones.
- Keep secrets and personal data out of the public repository.
