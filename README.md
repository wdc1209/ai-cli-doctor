# ai-cli-doctor

[![Release](https://img.shields.io/github/v/release/wdc1209/ai-cli-doctor)](https://github.com/wdc1209/ai-cli-doctor/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/wdc1209/ai-cli-doctor/ci.yml?branch=main&label=CI)](https://github.com/wdc1209/ai-cli-doctor/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-success.svg)](./pyproject.toml)
[![Offline Guarantee](https://img.shields.io/badge/network%20calls-0%20(AST--enforced)-brightgreen.svg)](./tests/test_ai_cli_quota_doctor.py)

**Zero-dependency, 100% offline local telemetry, USD API waste, and static context-tax auditor for Claude Code, OpenAI Codex, and Google Gemini CLI.**

If your AI coding subscription or API credits suddenly started evaporating 2x-3x faster, this single-file Python stdlib script scans your local `.jsonl` logs, instruction files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`), and MCP configs in under 1 second to pinpoint silent context bloat, mid-thread prompt-cache drops, cold re-bill dollar waste, and concurrent-terminal session deletion risks.

![Live 30-Day Audit Output and AST-Enforced Zero-Network Guarantee](./assets/workstation-receipt.jpg)

---

## Quick Start (Zero Clone, Zero Dependencies)

### 1. Instant one-liner (any macOS/Linux machine with Python 3.10+)

```bash
curl -fsSL https://raw.githubusercontent.com/wdc1209/ai-cli-doctor/v0.2.0/ai_cli_quota_doctor.py | python3 - --days 30
```

### 2. Download and inspect the single stdlib file first (recommended)

```bash
curl -fsSLO https://github.com/wdc1209/ai-cli-doctor/releases/download/v0.2.0/ai_cli_quota_doctor.py
python3 ai_cli_quota_doctor.py --days 30
```

### 3. Run isolated via `uvx`

```bash
uvx --from git+https://github.com/wdc1209/ai-cli-doctor ai-cli-doctor --days 30
```

### 4. Install as an Agent Skill / Claude Code Plugin

`ai-cli-doctor` ships with a cross-CLI [`SKILL.md`](./SKILL.md) and [`.claude-plugin/plugin.json`](./.claude-plugin/plugin.json):

```bash
# Universal Agent Skills CLI (Claude Code, Codex, Gemini CLI, Cursor)
npx skills add wdc1209/ai-cli-doctor

# Or manually copy into Codex / Claude Code local skills directory
git clone https://github.com/wdc1209/ai-cli-doctor.git ~/.codex/skills/ai-cli-doctor
```

### 5. Print a redacted Markdown receipt ready for GitHub bug threads

```bash
python3 ai_cli_quota_doctor.py --days 30 --share
```

---

## Real Production Output (`v0.2.0` 30-Day Workstation Audit)

Running `ai-cli-doctor --days 30` on our daily multi-agent macOS workstation uncovered **1,264 mid-thread prompt-cache drops** totaling **245.9M dropped cached tokens (~`$553.41` USD cold re-bill delta)** across 41,164 Codex turns, plus **11,400 static tok/turn** in global prompt & MCP schema overhead:

```text
============================================================================
 AI CLI QUOTA & SESSION DOCTOR v0.2.0  | Local Read-Only Audit (30d window)
============================================================================

[1] Claude Code   : [WARN] BLOAT / RISK  (48 logs | 7,229 API turns)
    Versions seen : 2.1.348, 2.1.351, 2.1.352
    Context burn  : 5,409 tok/call (3.57x vs v2.1.348 baseline) | ~$16.88 est. excess burn
    Tool payloads : avg 4,812 chars | P90 5,161 chars | cache-zero spikes: 3
    -> Fix: Pin CLI to v2.1.348 (or VS Code ext v2.1.339) when avg growth exceeds 3,500 tok/call (anthropics/claude-code #116934 & #118276).

[2] OpenAI Codex  : [WARN] CACHE DROPS  (15 logs | 41,164 measured turns)
    Cache drops   : 1,264 mid-thread drop(s)  (worst drop: 446,464 tok | cumulative dropped: 245,958,082 tok)
    Est. API waste: ~$553.41 USD cold re-bill delta (@ $2.25/1M dropped cached tok)
    Flagged logs  : rollout-...11d57f.jsonl, rollout-...27b69e.jsonl, rollout-...1a78e0.jsonl
    -> Fix: Rotate to a fresh session immediately when cached_input_tokens drops near 0 on >150K threads (openai/codex #68137 & #67942).

[3] Gemini CLI    : [WARN] CONFIG RISK  (~/.gemini/settings.json)
    Multi-tab GC  : EXPOSED (2nd terminal can unlink active .jsonl) | stdio MCP servers: 2
    ! Risk: concurrent_tab_unlink_risk (#30869: sessionRetention.enabled is not false)
    -> Fix: Set {"general": {"sessionRetention": {"enabled": false}}} in ~/.gemini/settings.json if running concurrent tabs.

[4] Static Tax    : [WARN] HIGH OVERHEAD  (11,400 tok/turn -> 1,140,000 tok per 100-turn session)
    Breakdown     : 3 instruction file(s) (4,200 tok) | 6 configured MCP server(s) (~7,200 schema tok)
    -> Fix: Prune idle global MCP servers and trim CLAUDE.md/AGENTS.md/GEMINI.md under 8,000 combined static tok/turn.

----------------------------------------------------------------------------
 Tip: Run with --share to export a redacted Markdown receipt for GitHub bug threads.
 Star: If this caught a quota leak, star https://github.com/wdc1209/ai-cli-doctor
----------------------------------------------------------------------------
 100% offline stdlib audit | zero network calls | github.com/wdc1209/ai-cli-doctor
```

![3-CLI Telemetry Defect Overview](./assets/architecture-overview.jpg)

---

## What It Audits & Immediate Workarounds

| Audit Module | Local Path Inspected (Read-Only) | Regressions & Leaks Detected | 60-Second Local Fix |
| :--- | :--- | :--- | :--- |
| **Claude Code** | `~/.claude/projects/**/*.jsonl` | Bloated Bash `tool_result` wrappers inflating per-call context growth from ~1,516 to ~5,409 tok/call (`anthropics/claude-code` `#116934`, `#118276`) + blended excess USD burn | Pin CLI to `v2.1.348` (`npm i -g @anthropic-ai/claude-code@2.1.348`) or VS Code extension to `v2.1.339` |
| **OpenAI Codex** | `~/.codex/sessions/**/*.jsonl` | `>100K` `cached_input_tokens` blocks dropping near `0` mid-thread and triggering full cold re-bills (`openai/codex` `#68137`, `#67942`) + net cold re-bill USD delta | Start a fresh session immediately whenever `cached_input_tokens` drops on a `>150K` thread |
| **Google Gemini CLI** | `~/.gemini/settings.json` | 2nd terminal running `cleanupExpiredSessions()` and unlinking Terminal A's live `.jsonl` (`#30869`), plus `stdio` MCP servers bypassing `toolSandboxing` (`#30809`) | Set `{"general": {"sessionRetention": {"enabled": false}}}` in `~/.gemini/settings.json` |
| **Static Context Tax** | `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `~/.claude.json`, `~/.codex/config.toml` | Oversized global/workspace prompt files and always-on MCP tool schemas taxing every turn (`>= 8,000` static tok/turn = `800K+` tok per 100 turns) | Disable unused global MCP servers per project and keep root instruction files concise |

---

## Security & Zero-Telemetry Guarantee

Developers rightfully distrust tools that touch `~/.claude` or `~/.codex` directories. `ai-cli-doctor` is engineered to be verifiable in 30 seconds:

1. **Zero external dependencies**: Uses only Python's standard library (`json`, `pathlib`, `argparse`, `statistics`, `re`, `datetime`).
2. **AST-enforced zero network capability**: [`tests/test_ai_cli_quota_doctor.py`](./tests/test_ai_cli_quota_doctor.py) parses the script's Python AST in CI and fails if `urllib`, `http`, `socket`, `ssl`, `requests`, or any networking module is ever imported.
3. **Strict read-only and redacted by default**: Never writes to your disk or modifies configs. Session filenames and home paths are redacted automatically in `--share` and default output.

---

## CLI Flags

```text
usage: ai-cli-doctor [-h] [--days DAYS] [--max-files MAX_FILES] [--home HOME]
                     [--workspace WORKSPACE] [--json] [--share] [--no-redact]
                     [--no-color] [--quiet-cta]
                     [--codex-rebill-rate-per-m CODEX_REBILL_RATE_PER_M]
                     [--claude-excess-rate-per-m CLAUDE_EXCESS_RATE_PER_M]
                     [--strict-exit] [--version]
```

* `--days N`: Lookback window in days (default: `14`).
* `--workspace PATH`: Workspace directory to scan for `CLAUDE.md`/`AGENTS.md`/`GEMINI.md` (defaults to current working directory).
* `--share`: Output a redacted Markdown summary table ready to paste into GitHub issues or PRs.
* `--json`: Output full structured JSON telemetry (including `estimated_total_api_waste_usd` and `static_context_tax`) for local dashboards.
* `--codex-rebill-rate-per-m` / `--claude-excess-rate-per-m`: Customize per-1M-token USD cost rates.
* `--quiet-cta`: Hide the 2-line footer hint when `WARN` findings are present.
* `--strict-exit`: Exit with status code `2` if any `WARN` condition is found.

---

## Contributing

Contributions and new CLI regression detectors are welcome! See [CONTRIBUTING.md](./CONTRIBUTING.md) and [CHANGELOG.md](./CHANGELOG.md).

## Author

Built and maintained by **Nethon Wang** ([@nethonWang](https://x.com/nethonWang)), sharing daily multi-agent production benchmarks, model weight anatomy, and AI CLI bug forensics.

## License

[MIT](./LICENSE)
