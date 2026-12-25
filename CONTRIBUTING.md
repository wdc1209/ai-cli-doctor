# Contributing to ai-cli-doctor

Thank you for helping keep AI coding CLI diagnostics fast, transparent, and trustworthy.

## Core Design Invariants (Non-Negotiable)

Because `ai-cli-doctor` reads local telemetry directories (`~/.claude`, `~/.codex`, `~/.gemini`), every pull request **must** uphold three security and portability guarantees:

1. **Zero external dependencies**: Only Python 3.10+ standard library modules are permitted (`dependencies = []` in `pyproject.toml`). Note that `tomllib` was added in Python 3.11, so any TOML inspection must work on Python 3.10 without third-party packages.
2. **AST-enforced zero network & zero subprocess capability**: `tests/test_ai_cli_quota_doctor.py` parses `ai_cli_quota_doctor.py` via `ast` in CI and rejects any networking import (`http`, `urllib`, `socket`, `ssl`, `requests`, `httpx`, `websockets`, etc.).
3. **Strict read-only & redacted by default**: Never mutate user configs or session `.jsonl` files, and redact local filenames/home paths unless `--no-redact` is explicitly passed.

## Local Development & Testing

```bash
git clone https://github.com/wdc1209/ai-cli-doctor.git
cd ai-cli-doctor
python3 -m pip install pytest
PYTHONPATH=. pytest -q
```

All pull requests are tested automatically across Python `3.10`, `3.11`, `3.12`, and `3.13` via GitHub Actions.

## Adding New CLI Defect Signatures

When contributing a detector for a new quota or session regression:
1. Link the upstream public issue or reproducible `.jsonl` telemetry schema in your PR description.
2. Add a synthetic fixture in `tests/test_ai_cli_quota_doctor.py` verifying both `WARN` and `OK` thresholds plus filename redaction.
3. Keep `SKILL.md` and `README.md` synchronized if new CLI flags or JSON fields are introduced.
