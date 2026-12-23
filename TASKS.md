# TASKS

## QUEST 001 — Diagnostic Core

### Done in repository
- [x] Create isolated development branch.
- [x] Add command-line entry point.
- [x] Implement first read-only network checks.
- [x] Add initial unit tests.
- [x] Add README and .gitignore.

### Awaiting local verification
- [ ] Pull `dev/quest-001-diagnostic-core` into the local working copy.
- [ ] Run unit tests on Windows 10 / Python 3.14.7.
- [ ] Run the diagnostic report with the default target.
- [ ] Run the JSON output mode.
- [ ] Test with internet unavailable and record results.
- [ ] Fix any issues revealed by real execution.

### Later improvements
- [ ] Add HTTP response/status check.
- [ ] Improve DNS diagnostics and report which resolver is used where possible.
- [ ] Add latency samples and packet-loss measurements with clear methodology.
- [ ] Add route analysis.
- [ ] Add more tests for timeout and DNS failure scenarios.
- [ ] Review and merge the completed quest into `main`.
