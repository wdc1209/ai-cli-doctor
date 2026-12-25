---
name: ai-cli-doctor
description: Diagnose AI coding CLI quota drain, mid-thread OpenAI Codex prompt-cache drops, Claude Code tool-output context bloat, Gemini CLI concurrent session unlink risks, and static CLAUDE.md/AGENTS.md/MCP per-turn token tax using 100% offline stdlib inspection.
---

# AI CLI Doctor

Audit local `.jsonl` session telemetry and CLI configuration files across **Claude Code**, **OpenAI Codex**, and **Google Gemini CLI** to pinpoint why token quotas or API credits are burning faster than expected—100% offline, read-only, and with zero third-party dependencies.

## When to Use This Skill

- The user asks why their Claude Code, OpenAI Codex, or Gemini CLI quota/credits drained unusually fast.
- The user wants to check for mid-thread `cached_input_tokens` drops, bloated Bash `tool_result` payloads, or estimated USD API waste.
- The user wants to measure their fixed per-turn static context tax across `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and configured MCP servers.
- The user wants a redacted Markdown diagnostic receipt (`--share`) to attach to an upstream bug report.

## Instructions

1. **Locate or run the stdlib auditor**:
   - Run via `uvx` (isolated, zero global install):
     ```bash
     uvx --from git+https://github.com/wdc1209/ai-cli-doctor ai-cli-doctor --days 30
     ```
   - Or run `python3 ai_cli_quota_doctor.py --days 30` if present locally.

2. **Choose the right output mode**:
   - Human-readable terminal report: `--days 30`
   - Structured JSON output for agent analysis: `--days 30 --json`
   - Redacted Markdown table for GitHub Issues: `--days 30 --share`
   - Specific workspace static context-tax scan: `--days 14 --workspace .`

3. **Interpret findings and recommend non-destructive fixes**:
   - **Claude Code (`WARN`)**: Compare `avg_context_growth_tok_per_call` against the `1,516 tok/call` baseline and recommend pinning `@anthropic-ai/claude-code@2.1.348` if affected by `#116934` / `#118276`.
   - **OpenAI Codex (`WARN`)**: Report `total_dropped_cached_tokens` and `estimated_cold_rebill_usd`; recommend starting a fresh thread when `cached_input_tokens` drops near `0` on `>150K` sessions (`#68137`, `#67942`).
   - **Google Gemini CLI (`WARN`)**: Recommend setting `{"general": {"sessionRetention": {"enabled": false}}}` in `~/.gemini/settings.json` when running concurrent terminals (`#30869`).
   - **Static Context Tax (`WARN` >= 8,000 tok/turn)**: Break down `CLAUDE.md`/`AGENTS.md`/`GEMINI.md` tokens vs. configured MCP servers (`~1,200` schema tokens each) and confirm with the user before modifying configs.
