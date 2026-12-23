# HANDOFF — Network Guardian

## Project
Network Guardian is a Windows network diagnostics application. Its first audience is Russian-speaking internet users. The product should explain what was tested and distinguish confirmed facts from assumptions.

## Current repository state
- Repository: https://github.com/Chupatuz/NetworkGuardian
- Main branch: `main`
- Current development branch: `dev/quest-001-diagnostic-core`
- First implementation is committed to the development branch.
- Do not assume it has been run or tested on the owner's PC yet.

## Owner's development environment
- Windows 10
- Python 3.14.7
- pip 26.2.1
- Git 2.54.0.windows.1
- Local project directory: `E:\GitHub\NetworkGuardian`

## First implementation
- `main.py`
- `src/network_guardian/diagnostic_core.py`
- `tests/test_diagnostic_core.py`
- `README.md`
- `.gitignore`

It uses only Python's standard library. No dependency installation is required.

## Important limitations
- Gateway reachability uses ICMP ping; no reply is not proof of gateway failure.
- External connectivity uses TCP to 1.1.1.1:443.
- DNS uses the Windows system resolver.
- HTTPS check verifies TCP/TLS establishment, not HTTP response status or page contents.
- The implementation is not yet locally verified on the owner's machine.

## Next steps
1. Fetch and check out `dev/quest-001-diagnostic-core` locally.
2. Run `python -m unittest discover -s tests -v`.
3. Run `python main.py` and `python main.py --json`.
4. Send the exact output or traceback to the technical partner.
5. Fix issues and only then consider merging into `main`.

## Working rules
- Preserve existing files unless a change is agreed.
- Do not claim tests passed unless their output is available.
- Prefer small, understandable changes.
- Explain commands and code to the owner.
- Keep project status and this handoff updated after significant milestones.
