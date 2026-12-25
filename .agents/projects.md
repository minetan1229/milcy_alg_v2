# Project Operations & Agent Reference (`milcy_alg_v2`)

## Repository Conventions

- **Default Branch**: `master`
- **Read-Only Policy**: `AGENTS.md` is strictly read-only and must never be edited or line-ending normalized.
- **Knowledge Base**: `KNOWLEDGE.md` records durable empirical findings, hardware gotchas, and calibration lessons (not ephemeral logs).
- **Parallel Work**: Use `git worktree` for isolated branch work; never run concurrent mutations against the same working tree.

## Standard Verification Commands (Gate A)

```bash
python3 scripts/check_traceability_dag.py
python3 scripts/check_gate_a.py
ruff check src tests scripts
pytest -v
```

## Gate B (Compute PC Pinned OCI Only)

- Run via `scripts/run_gate_b_oci.sh` on Compute PC (Debian 12, RTX 4060 SM89) under host ext4 GPU `flock` and a clean temporary build directory.
- Main PC does **not** build or execute CUDA (`MILCY_ENABLE_CUDA=OFF`).

## Commit Prefixes

`add:`, `fix:`, `update:`, `change:`, `clean:`, `docs:`, `test:`, `revert:`
