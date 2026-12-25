# Changelog

All notable changes to `ai-cli-doctor` are documented in this file.

## [0.2.0] - 2026-12-25

### Added
- **USD API Waste Estimator (`#1`, `PR #4`)**: Offline cost estimation translating cumulative dropped OpenAI Codex `cached_input_tokens` into net cold re-bill USD (`--codex-rebill-rate-per-m`, default `$2.25/1M`) and excess Claude Code per-call context growth above the `v2.1.348` baseline (`--claude-excess-rate-per-m`, default `$0.60/1M`).
- **Static Per-Turn Context-Tax Scanner (`#2`, `PR #5`)**: Read-only audit of global and workspace instruction files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`) plus active MCP server counts across `~/.claude.json`, `~/.codex/config.toml`, and `~/.gemini/settings.json`, projecting 100-turn static token overhead (`--workspace`).
- **Cross-CLI Agent Skill & Claude Code Plugin (`#3`, `PR #6`)**: Added `SKILL.md`, `skills/ai-cli-doctor/SKILL.md`, and `.claude-plugin/plugin.json` for native `/plugin` and skill installation across Claude Code, OpenAI Codex, and Gemini CLI.
- **Restrained `[WARN]` Terminal Hint**: Added a clean 2-line `--share` / star reminder when `WARN` defects are detected (`--quiet-cta` to suppress).
- **Community Governance**: Added `CONTRIBUTING.md`, `CHANGELOG.md`, and GitHub Issue templates.

## [0.1.0] - 2026-12-21

### Added
- Initial single-file Python 3.10+ stdlib release auditing Claude Code context bloat (`#116934`, `#118276`), OpenAI Codex mid-thread `cached_input_tokens` drops (`#68137`, `#67942`), and Google Gemini CLI concurrent-tab `.jsonl` unlink GC (`#30869`) & unconfined `stdio` MCP (`#30809`).
- AST-enforced zero-network unit test suite across Python 3.10–3.13 CI.
