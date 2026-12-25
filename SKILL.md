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
   - If `ai_cli_quota_doctor.py` is present in the skill folder or current repository, run it directly with `python3`:
     ```bash
     python3 ai_cli_quota_doctor.py --days 30
     ```
   - If installed via `uvx` / `pipx`:
     ```bash
     ai-cli-doctor --days 30
     ```
   - If neither is installed locally and the user authorizes fetching the official release script from GitHub, suggest inspecting `https://github.com/wdc1209/ai-cli-doctor` first or running via `uvx --from git+https://github.com/wdc1209/ai-cli-doctor ai-cli-doctor --days 30`.

2. **Choose the right output mode**:
   - Default human-readable audit: `python3 ai_cli_quota_doctor.py --days 30`
   - Machine-readable analysis for agent parsing: `python3 ai_cli_quota_doctor.py --days 30 --json`
   - Redacted Markdown table for GitHub Issues: `python3 ai_cli_quota_doctor.py --days 30 --share`
   - Audit a specific project workspace's static context tax: `python3 ai_cli_quota_doctor.py --days 14 --workspace /path/to/repo`

3. **Interpret findings and recommend non-destructive fixes**:
   - **Claude Code (`WARN`)**: Check `avg_context_growth_tok_per_call` (healthy baseline `~1,516 tok/call`) and `p90_tool_output_chars`. Recommend pinning `@anthropic-ai/claude-code@2.1.348` (or VS Code extension `v2.1.339`) if affected by `#116934` / `#118276`, and trimming noisy shell outputs.
   - **OpenAI Codex (`WARN`)**: Check `mid_thread_cache_drops`, `total_dropped_cached_tokens`, and `estimated_cold_rebill_usd`. Recommend rotating to a fresh session immediately whenever `cached_input_tokens` drops near `0` on `>150K` threads (`openai/codex` `#68137`, `#67942`).
   - **Google Gemini CLI (`WARN`)**: Check `session_retention_safe` and `stdio_mcp_count`. Recommend setting `{"general": {"sessionRetention": {"enabled": false}}}` in `~/.gemini/settings.json` before running concurrent terminal tabs (`#30869`).
   - **Static Context Tax (`WARN` >= 8,000 tok/turn)**: Highlight the breakdown between instruction files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`) and active MCP servers (`~1,200` schema tokens/server), and ask for user confirmation before editing any config file.

## Context & Safety Guarantees

- **Read-only Paths Inspected**: `~/.claude/projects/**/*.jsonl`, `~/.claude.json`, `~/.codex/sessions/**/*.jsonl`, `~/.codex/config.toml`, `~/.gemini/settings.json`, and workspace `CLAUDE.md` / `AGENTS.md` / `GEMINI.md`.
- **Zero Network Calls**: `ai_cli_quota_doctor.py` imports zero networking modules (enforced via Python AST tests in CI) and redacts local session filenames by default.

## Examples

### Example 1: Full 30-day quota & USD waste audit

**Input**:
"Audit my local Claude Code and Codex logs from the past 30 days and tell me how much prompt-cache drops cost me."

**Command**:
```bash
python3 ai_cli_quota_doctor.py --days 30 --json
```

**Expected Outcome**:
Summarize the scanned turn counts, highlight exact `mid_thread_cache_drops` and `estimated_cold_rebill_usd`, report per-turn static context overhead from instruction files + MCP servers, and list the concrete 1-line mitigations.

### Example 2: Generate a redacted bug-report receipt

**Input**:
"Generate a redacted telemetry summary I can paste into a GitHub issue."

**Command**:
```bash
python3 ai_cli_quota_doctor.py --days 14 --share
```

**Expected Outcome**:
Return the clean Markdown table containing tool status, turn counts, token metrics, and USD waste estimates with zero private paths or project names exposed.
