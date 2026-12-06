# Project Engineering Defaults

For every task in `RAM-MANAGEMENT-PLUSS`:
- **Ponytail-Max (`full`/`ultra`):** Take the smallest complete diff that solves the root cause; delete dead/unused paths rather than adding abstractions, knobs, or wrappers; reuse OS/stdlib primitives (`syscall`, `tmpfiles`, Chromium flags) over subprocess loops; include targeted tests for every new branch/fix.
- **Harness² Mode 2:** Run & measure trajectory/system telemetry first (`vmstat`, `psi`, `cProfile`/timing, `journalctl`) before proposing changes; keep only evidence-backed improvements and verify with before/after checks.
