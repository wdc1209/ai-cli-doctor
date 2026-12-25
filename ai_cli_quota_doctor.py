#!/usr/bin/env python3
"""ai-cli-doctor: Zero-dependency local quota & session diagnostic CLI for AI coding tools.

100% offline & read-only. Zero third-party packages, zero network imports.
Audits local `.jsonl` session telemetry and configuration files across:
  1. Claude Code (`~/.claude/projects/**/*.jsonl`) -> Bash output bloat & 3.1x-3.5x per-call context growth (#116934, #118276)
  2. OpenAI Codex (`~/.codex/sessions/**/*.jsonl`) -> Mid-thread `cached_input_tokens` drops on >100K sessions (#68137, #67942)
  3. Google Gemini CLI (`~/.gemini/settings.json`) -> Multi-terminal active `.jsonl` unlink GC & unconfined stdio MCP (#30869, #30809)

Repository: https://github.com/wdc1209/ai-cli-doctor
Author: Nethon Wang (@nethonWang)
License: MIT
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import statistics
import sys
from typing import Any

__version__ = "0.2.0"

BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
YELLOW = "\033[93m"
GREEN = "\033[92m"
CYAN = "\033[96m"
RESET = "\033[0m"


def _ver_tuple(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", v or "")]
    return tuple(nums) if nums else (0,)


def _c(text: str, color: str, use_color: bool = True) -> str:
    return f"{color}{text}{RESET}" if use_color else text


def _redact_filename(name: str) -> str:
    if len(name) <= 18:
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return f"{name[:10]}...{name[-6:]}"
    if len(stem) <= 14:
        return name
    return f"{stem[:8]}...{stem[-6:]}.{ext}"


def _iter_recent_files(root: Path, pattern: str, days: int, max_files: int = 150) -> list[Path]:
    if not root.is_dir():
        return []
    cutoff = datetime.now(timezone.utc).timestamp() - (days * 86400)
    matched: list[tuple[float, Path]] = []
    for p in root.rglob(pattern):
        try:
            st = p.stat()
            if st.st_mtime >= cutoff and st.st_size > 0:
                matched.append((st.st_mtime, p))
        except OSError:
            continue
    matched.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in matched[:max_files]]


def audit_claude_code(
    home: Path,
    days: int = 14,
    max_files: int = 150,
    excess_rate_per_m: float = 0.60,
) -> dict[str, Any]:
    proj_dir = home / ".claude" / "projects"
    files = _iter_recent_files(proj_dir, "*.jsonl", days=days, max_files=max_files)
    if not files:
        return {"detected": False, "files_scanned": 0}

    versions: set[str] = set()
    growth_deltas: list[int] = []
    tool_result_lengths: list[int] = []
    total_calls = 0
    cache_miss_spikes = 0

    for fp in files:
        prev_ctx: int | None = None
        try:
            with fp.open("r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    ver = obj.get("version")
                    if isinstance(ver, str) and ver.strip():
                        versions.add(ver.strip())

                    msg = obj.get("message")
                    if not isinstance(msg, dict):
                        continue

                    content = msg.get("content")
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "tool_result":
                                bc = block.get("content")
                                if isinstance(bc, str):
                                    tool_result_lengths.append(len(bc))
                                elif isinstance(bc, list):
                                    chars = sum(
                                        len(str(x.get("text") or ""))
                                        for x in bc
                                        if isinstance(x, dict)
                                    )
                                    if chars > 0:
                                        tool_result_lengths.append(chars)

                    usage = msg.get("usage")
                    if isinstance(usage, dict):
                        inp = int(usage.get("input_tokens") or 0)
                        c_create = int(usage.get("cache_creation_input_tokens") or 0)
                        c_read = int(usage.get("cache_read_input_tokens") or 0)
                        ctx_total = inp + c_create + c_read
                        if ctx_total <= 0:
                            continue
                        total_calls += 1
                        if prev_ctx is not None:
                            delta = ctx_total - prev_ctx
                            if 0 < delta < 120_000:
                                growth_deltas.append(delta)
                            if prev_ctx >= 80_000 and c_read == 0 and (inp + c_create) >= 80_000:
                                cache_miss_spikes += 1
                        prev_ctx = ctx_total
        except OSError:
            continue

    avg_growth = int(round(statistics.mean(growth_deltas))) if growth_deltas else 0
    p90_tool_chars = (
        int(round(sorted(tool_result_lengths)[int(len(tool_result_lengths) * 0.9)]))
        if tool_result_lengths
        else 0
    )
    avg_tool_chars = int(round(statistics.mean(tool_result_lengths))) if tool_result_lengths else 0
    affected_vers = sorted((v for v in versions if _ver_tuple(v) >= (2, 1, 350)), key=_ver_tuple)
    bloat_ratio = round(avg_growth / 1516.0, 2) if avg_growth > 0 else 0.0
    excess_tok_per_call = max(0, avg_growth - 1516)
    estimated_excess_tokens = excess_tok_per_call * total_calls
    estimated_excess_usd = round((estimated_excess_tokens / 1_000_000.0) * max(0.0, excess_rate_per_m), 2)
    status = "WARN" if (avg_growth >= 3500 or p90_tool_chars >= 4500 or affected_vers) else "OK"

    return {
        "detected": True,
        "status": status,
        "files_scanned": len(files),
        "api_calls_measured": total_calls,
        "versions_seen": sorted(versions, key=_ver_tuple)[-4:],
        "affected_versions": affected_vers,
        "avg_context_growth_tok_per_call": avg_growth,
        "bloat_vs_healthy_baseline": bloat_ratio,
        "estimated_excess_tokens": estimated_excess_tokens,
        "excess_rate_usd_per_m": round(max(0.0, excess_rate_per_m), 4),
        "estimated_excess_usd": estimated_excess_usd,
        "avg_tool_output_chars": avg_tool_chars,
        "p90_tool_output_chars": p90_tool_chars,
        "mid_thread_cache_zero_events": cache_miss_spikes,
        "fix": "Pin CLI to v2.1.348 (or VS Code ext v2.1.339) when avg growth exceeds 3,500 tok/call (anthropics/claude-code #116934 & #118276).",
    }


def audit_openai_codex(
    home: Path,
    days: int = 14,
    max_files: int = 150,
    redact: bool = True,
    rebill_rate_per_m: float = 2.25,
) -> dict[str, Any]:
    codex_dir = home / ".codex"
    files = _iter_recent_files(codex_dir / "sessions", "*.jsonl", days=days, max_files=max_files)
    if not files:
        files = _iter_recent_files(codex_dir, "*.jsonl", days=days, max_files=max_files)
    if not files:
        return {"detected": False, "files_scanned": 0}

    total_events = 0
    cache_drop_events = 0
    worst_drop_tokens = 0
    total_dropped_cached_tokens = 0
    affected_files: list[str] = []

    for fp in files:
        prev_cached = 0
        seen_totals: set[int] = set()
        file_flagged = False
        try:
            with fp.open("r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue

                    usage = None
                    payload = obj.get("payload")
                    if isinstance(payload, dict):
                        info = payload.get("info")
                        if isinstance(info, dict) and isinstance(info.get("last_token_usage"), dict):
                            tot_obj = info.get("total_token_usage")
                            if isinstance(tot_obj, dict):
                                tot_tok = int(tot_obj.get("total_tokens") or 0)
                                if tot_tok > 0:
                                    if tot_tok in seen_totals:
                                        continue
                                    seen_totals.add(tot_tok)
                            usage = info["last_token_usage"]
                        elif isinstance(payload.get("usage"), dict):
                            usage = payload["usage"]
                    if usage is None and isinstance(obj.get("usage"), dict):
                        usage = obj["usage"]
                    if not isinstance(usage, dict):
                        continue

                    inp = int(usage.get("input_tokens") or 0)
                    cached = int(
                        usage.get("cached_input_tokens")
                        or (usage.get("input_tokens_details") or {}).get("cached_tokens")
                        or usage.get("cache_read_input_tokens")
                        or 0
                    )
                    if inp <= 0 and cached <= 0:
                        continue
                    total_events += 1
                    if prev_cached >= 100_000 and inp >= 100_000 and cached < int(prev_cached * 0.15):
                        drop_delta = prev_cached - cached
                        cache_drop_events += 1
                        total_dropped_cached_tokens += drop_delta
                        worst_drop_tokens = max(worst_drop_tokens, drop_delta)
                        if not file_flagged:
                            label = _redact_filename(fp.name) if redact else fp.name
                            affected_files.append(label)
                            file_flagged = True
                    if cached > 0:
                        prev_cached = cached
        except OSError:
            continue

    estimated_cold_rebill_usd = round(
        (total_dropped_cached_tokens / 1_000_000.0) * max(0.0, rebill_rate_per_m), 2
    )
    status = "WARN" if cache_drop_events > 0 else "OK"
    return {
        "detected": True,
        "status": status,
        "files_scanned": len(files),
        "usage_turns_measured": total_events,
        "mid_thread_cache_drops": cache_drop_events,
        "worst_single_cache_drop_tokens": worst_drop_tokens,
        "total_dropped_cached_tokens": total_dropped_cached_tokens,
        "rebill_rate_usd_per_m": round(max(0.0, rebill_rate_per_m), 4),
        "estimated_cold_rebill_usd": estimated_cold_rebill_usd,
        "sample_affected_logs": affected_files[:3],
        "fix": "Rotate to a fresh session immediately when cached_input_tokens drops near 0 on >150K threads (openai/codex #68137 & #67942).",
    }


def audit_gemini_cli(home: Path, redact: bool = True) -> dict[str, Any]:
    gemini_dir = home / ".gemini"
    settings_path = gemini_dir / "settings.json"
    if not gemini_dir.is_dir():
        return {"detected": False}

    settings: dict[str, Any] = {}
    if settings_path.is_file():
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            settings = {}

    general = settings.get("general") if isinstance(settings.get("general"), dict) else {}
    retention = general.get("sessionRetention") if isinstance(general.get("sessionRetention"), dict) else {}
    retention_enabled = retention.get("enabled", True)

    mcp_servers = settings.get("mcpServers") if isinstance(settings.get("mcpServers"), dict) else {}
    stdio_mcp_names = [
        name
        for name, cfg in mcp_servers.items()
        if isinstance(cfg, dict) and ("command" in cfg and "url" not in cfg)
    ]
    tools_cfg = settings.get("tools") if isinstance(settings.get("tools"), dict) else {}
    sandbox_flag = settings.get("sandbox") or tools_cfg.get("sandbox") or settings.get("toolSandboxing")

    risks: list[str] = []
    if retention_enabled is not False:
        risks.append("concurrent_tab_unlink_risk (#30869: sessionRetention.enabled is not false)")
    if stdio_mcp_names and sandbox_flag:
        risks.append(
            f"unconfined_stdio_mcp (#30809: {len(stdio_mcp_names)} stdio MCP server(s) bypass toolSandboxing)"
        )

    display_path = "~/.gemini/settings.json" if redact else str(settings_path)
    return {
        "detected": True,
        "status": "WARN" if risks else "OK",
        "settings_path": display_path,
        "session_retention_safe": retention_enabled is False,
        "stdio_mcp_count": len(stdio_mcp_names),
        "sandbox_configured": bool(sandbox_flag),
        "risks": risks,
        "fix": 'Set {"general": {"sessionRetention": {"enabled": false}}} in ~/.gemini/settings.json if running concurrent tabs.',
    }


def _count_enabled_json_mcp(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        return 0
    count = 0
    for cfg in servers.values():
        if isinstance(cfg, dict) and cfg.get("disabled") is True:
            continue
        count += 1
    return count


def _count_codex_toml_mcp(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    seen: set[str] = set()
    for line in raw.splitlines():
        m = re.match(r"^\s*\[mcp_servers\.([A-Za-z0-9_.-]+)\s*\]", line)
        if m:
            name = m.group(1).split(".")[0]
            if name:
                seen.add(name)
    return len(seen)


def audit_static_context_tax(
    home: Path,
    workspace: Path | None = None,
    redact: bool = True,
    tokens_per_mcp_server: int = 1200,
) -> dict[str, Any]:
    candidates: list[tuple[str, Path]] = [
        ("~/.claude/CLAUDE.md", home / ".claude" / "CLAUDE.md"),
        ("~/.codex/AGENTS.md", home / ".codex" / "AGENTS.md"),
        ("~/.gemini/GEMINI.md", home / ".gemini" / "GEMINI.md"),
    ]
    if workspace is not None and workspace.is_dir():
        for fname in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules"):
            wp = workspace / fname
            label = f"./{fname}" if redact else str(wp)
            candidates.append((label, wp))

    seen_resolved: set[Path] = set()
    instruction_files: list[dict[str, Any]] = []
    instruction_bytes = 0
    instruction_tokens = 0

    for label, fp in candidates:
        try:
            if not fp.is_file():
                continue
            resolved = fp.resolve()
            if resolved in seen_resolved:
                continue
            seen_resolved.add(resolved)
            size = fp.stat().st_size
        except OSError:
            continue
        if size <= 0:
            continue
        est_tok = max(1, int(round(size / 4.0)))
        instruction_bytes += size
        instruction_tokens += est_tok
        instruction_files.append(
            {
                "path": label if redact else str(fp),
                "bytes": size,
                "estimated_tokens": est_tok,
            }
        )

    mcp_breakdown = {
        "claude_code": _count_enabled_json_mcp(home / ".claude.json"),
        "openai_codex": _count_codex_toml_mcp(home / ".codex" / "config.toml"),
        "gemini_cli": _count_enabled_json_mcp(home / ".gemini" / "settings.json"),
    }
    total_mcp_servers = sum(mcp_breakdown.values())
    mcp_schema_tokens = total_mcp_servers * max(0, tokens_per_mcp_server)
    per_turn_tokens = instruction_tokens + mcp_schema_tokens
    projected_100_turn_tokens = per_turn_tokens * 100

    detected = bool(instruction_files or total_mcp_servers > 0)
    if not detected:
        return {"detected": False}

    status = "WARN" if per_turn_tokens >= 8000 else "OK"
    return {
        "detected": True,
        "status": status,
        "instruction_files": instruction_files,
        "instruction_bytes": instruction_bytes,
        "instruction_tokens_per_turn": instruction_tokens,
        "mcp_servers_by_cli": mcp_breakdown,
        "total_mcp_servers": total_mcp_servers,
        "estimated_mcp_schema_tokens_per_turn": mcp_schema_tokens,
        "per_turn_static_tokens": per_turn_tokens,
        "projected_100_turn_tokens": projected_100_turn_tokens,
        "fix": "Prune idle global MCP servers and trim CLAUDE.md/AGENTS.md/GEMINI.md under 8,000 combined static tok/turn.",
    }


def render_report(report: dict[str, Any], use_color: bool = True, show_cta: bool = True) -> str:
    lines: list[str] = []
    bar = "=" * 76
    lines.append(_c(bar, CYAN, use_color))
    lines.append(
        _c(f" AI CLI QUOTA & SESSION DOCTOR v{report['version']} ", BOLD + CYAN, use_color)
        + _c(f" | Local Read-Only Audit ({report['window_days']}d window)", DIM, use_color)
    )
    lines.append(_c(bar, CYAN, use_color))

    cc = report["claude_code"]
    if not cc.get("detected"):
        lines.append(f"\n[1] Claude Code   : {_c('NOT FOUND', DIM, use_color)} (~/.claude/projects)")
    else:
        badge = (
            _c("[WARN] BLOAT / RISK", YELLOW + BOLD, use_color)
            if cc["status"] == "WARN"
            else _c("[OK] HEALTHY", GREEN + BOLD, use_color)
        )
        lines.append(
            f"\n[1] Claude Code   : {badge}  ({cc['files_scanned']} logs | {cc['api_calls_measured']:,} API turns)"
        )
        lines.append(f"    Versions seen : {', '.join(cc['versions_seen']) or 'unknown'}")
        ratio_str = f" ({cc['bloat_vs_healthy_baseline']}x vs v2.1.348 baseline)" if cc.get("bloat_vs_healthy_baseline") else ""
        growth_str = f"{cc['avg_context_growth_tok_per_call']:,} tok/call"
        waste_cc = (
            f" | ~${cc['estimated_excess_usd']:,.2f} est. excess burn"
            if cc.get("estimated_excess_usd", 0) > 0
            else ""
        )
        lines.append(
            f"    Context burn  : {_c(growth_str, BOLD, use_color)}{ratio_str}{waste_cc}"
        )
        lines.append(
            f"    Tool payloads : avg {cc['avg_tool_output_chars']:,} chars | P90 {cc['p90_tool_output_chars']:,} chars"
            f" | cache-zero spikes: {cc['mid_thread_cache_zero_events']}"
        )
        if cc["status"] == "WARN":
            lines.append(f"    {_c('-> Fix:', YELLOW, use_color)} {cc['fix']}")

    cx = report["openai_codex"]
    if not cx.get("detected"):
        lines.append(f"\n[2] OpenAI Codex  : {_c('NOT FOUND', DIM, use_color)} (~/.codex/sessions)")
    else:
        badge = (
            _c("[WARN] CACHE DROPS", RED + BOLD, use_color)
            if cx["status"] == "WARN"
            else _c("[OK] HEALTHY", GREEN + BOLD, use_color)
        )
        lines.append(
            f"\n[2] OpenAI Codex  : {badge}  ({cx['files_scanned']} logs | {cx['usage_turns_measured']:,} measured turns)"
        )
        drops_str = f"{cx['mid_thread_cache_drops']:,} mid-thread drop(s)"
        lines.append(
            f"    Cache drops   : {_c(drops_str, BOLD, use_color)}"
            f"  (worst drop: {cx['worst_single_cache_drop_tokens']:,} tok | cumulative dropped: {cx['total_dropped_cached_tokens']:,} tok)"
        )
        if cx.get("total_dropped_cached_tokens", 0) > 0:
            rebill_str = f"~${cx['estimated_cold_rebill_usd']:,.2f} USD"
            lines.append(
                f"    Est. API waste: {_c(rebill_str, RED + BOLD, use_color)}"
                f" cold re-bill delta (@ ${cx['rebill_rate_usd_per_m']:.2f}/1M dropped cached tok)"
            )
        if cx["sample_affected_logs"]:
            lines.append(f"    Flagged logs  : {', '.join(cx['sample_affected_logs'])}")
        if cx["status"] == "WARN":
            lines.append(f"    {_c('-> Fix:', YELLOW, use_color)} {cx['fix']}")

    gm = report["gemini_cli"]
    if not gm.get("detected"):
        lines.append(f"\n[3] Gemini CLI    : {_c('NOT FOUND', DIM, use_color)} (~/.gemini)")
    else:
        badge = (
            _c("[WARN] CONFIG RISK", YELLOW + BOLD, use_color)
            if gm["status"] == "WARN"
            else _c("[OK] SAFE", GREEN + BOLD, use_color)
        )
        lines.append(f"\n[3] Gemini CLI    : {badge}  ({gm['settings_path']})")
        ret_label = (
            "SAFE (disabled)"
            if gm["session_retention_safe"]
            else "EXPOSED (2nd terminal can unlink active .jsonl)"
        )
        lines.append(f"    Multi-tab GC  : {ret_label} | stdio MCP servers: {gm['stdio_mcp_count']}")
        if gm["risks"]:
            for r in gm["risks"]:
                lines.append(f"    {_c('! Risk:', RED, use_color)} {r}")
            lines.append(f"    {_c('-> Fix:', YELLOW, use_color)} {gm['fix']}")

    st = report.get("static_context_tax", {})
    if not st.get("detected"):
        lines.append(f"\n[4] Static Tax    : {_c('NONE DETECTED', DIM, use_color)} (no instruction files or MCP servers)")
    else:
        badge = (
            _c("[WARN] HIGH OVERHEAD", YELLOW + BOLD, use_color)
            if st["status"] == "WARN"
            else _c("[OK] LEAN", GREEN + BOLD, use_color)
        )
        per_turn_str = f"{st['per_turn_static_tokens']:,} tok/turn"
        lines.append(
            f"\n[4] Static Tax    : {badge}  ({_c(per_turn_str, BOLD, use_color)}"
            f" -> {st['projected_100_turn_tokens']:,} tok per 100-turn session)"
        )
        lines.append(
            f"    Breakdown     : {len(st['instruction_files'])} instruction file(s) ({st['instruction_tokens_per_turn']:,} tok)"
            f" | {st['total_mcp_servers']} configured MCP server(s) (~{st['estimated_mcp_schema_tokens_per_turn']:,} schema tok)"
        )
        if st["status"] == "WARN":
            lines.append(f"    {_c('-> Fix:', YELLOW, use_color)} {st['fix']}")

    any_warn = any(
        report.get(k, {}).get("status") == "WARN"
        for k in ("claude_code", "openai_codex", "gemini_cli", "static_context_tax")
    )
    lines.append("\n" + _c("-" * 76, DIM, use_color))
    if any_warn and show_cta:
        lines.append(
            _c(" Tip: ", CYAN + BOLD, use_color)
            + "Run with --share to export a redacted Markdown receipt for GitHub bug threads."
        )
        lines.append(
            _c(" Star: ", YELLOW + BOLD, use_color)
            + "If this caught a quota leak, star https://github.com/wdc1209/ai-cli-doctor"
        )
        lines.append(_c("-" * 76, DIM, use_color))
    lines.append(
        _c(
            " 100% offline stdlib audit | zero network calls | github.com/wdc1209/ai-cli-doctor",
            DIM,
            use_color,
        )
    )
    return "\n".join(lines)


def render_share_markdown(report: dict[str, Any]) -> str:
    """Render a redacted Markdown summary suitable for pasting into GitHub Issues, Reddit, or X."""
    rows: list[str] = [
        f"### AI CLI Quota & Session Audit ({report['window_days']}d local window)",
        "",
        "| Tool | Status | Turns Scanned | Key Finding |",
        "| :--- | :--- | ---: | :--- |",
    ]
    cc = report["claude_code"]
    if cc.get("detected"):
        cc_cost_note = (
            f", ~`${cc['estimated_excess_usd']:,.2f}` est. excess burn"
            if cc.get("estimated_excess_usd", 0) > 0
            else ""
        )
        finding = (
            f"`{cc['avg_context_growth_tok_per_call']:,}` tok/call avg growth "
            f"(`{cc['bloat_vs_healthy_baseline']}x` vs v2.1.348), P90 tool output `{cc['p90_tool_output_chars']:,}` chars{cc_cost_note}"
        )
        rows.append(f"| **Claude Code** | `{cc['status']}` | {cc['api_calls_measured']:,} | {finding} |")
    else:
        rows.append("| **Claude Code** | `N/A` | 0 | Not installed locally |")

    cx = report["openai_codex"]
    if cx.get("detected"):
        cx_cost_note = (
            f", ~`${cx['estimated_cold_rebill_usd']:,.2f}` est. cold re-bill waste"
            if cx.get("estimated_cold_rebill_usd", 0) > 0
            else ""
        )
        finding = (
            f"`{cx['mid_thread_cache_drops']:,}` mid-thread cache drops; "
            f"worst single drop `{cx['worst_single_cache_drop_tokens']:,}` tok "
            f"(`{cx['total_dropped_cached_tokens']:,}` tok cumulative cold re-bill{cx_cost_note})"
        )
        rows.append(f"| **OpenAI Codex** | `{cx['status']}` | {cx['usage_turns_measured']:,} | {finding} |")
    else:
        rows.append("| **OpenAI Codex** | `N/A` | 0 | Not installed locally |")

    gm = report["gemini_cli"]
    if gm.get("detected"):
        finding = (
            "Safe (`sessionRetention.enabled = false`)"
            if gm["session_retention_safe"]
            else "Exposed to `#30869` concurrent-tab `.jsonl` unlink (`sessionRetention.enabled != false`)"
        )
        rows.append(f"| **Gemini CLI** | `{gm['status']}` | config | {finding} |")
    else:
        rows.append("| **Gemini CLI** | `N/A` | - | Not installed locally |")

    st = report.get("static_context_tax", {})
    if st.get("detected"):
        st_finding = (
            f"`{st['per_turn_static_tokens']:,}` static tok/turn "
            f"(`{len(st['instruction_files'])}` prompt files + `{st['total_mcp_servers']}` MCP servers -> "
            f"`{st['projected_100_turn_tokens']:,}` tok / 100 turns)"
        )
        rows.append(f"| **Static Context Tax** | `{st['status']}` | per-turn | {st_finding} |")

    rows.append("")
    rows.append("_Audited 100% offline with [ai-cli-doctor](https://github.com/wdc1209/ai-cli-doctor) (zero-dependency Python stdlib)_")
    return "\n".join(rows)


def build_report(
    home: Path,
    days: int = 14,
    max_files: int = 150,
    redact: bool = True,
    codex_rebill_rate_per_m: float = 2.25,
    claude_excess_rate_per_m: float = 0.60,
    workspace: Path | None = None,
) -> dict[str, Any]:
    cc = audit_claude_code(home, days=days, max_files=max_files, excess_rate_per_m=claude_excess_rate_per_m)
    cx = audit_openai_codex(
        home,
        days=days,
        max_files=max_files,
        redact=redact,
        rebill_rate_per_m=codex_rebill_rate_per_m,
    )
    gm = audit_gemini_cli(home, redact=redact)
    st = audit_static_context_tax(home, workspace=workspace, redact=redact)
    total_est_waste_usd = round(
        float(cc.get("estimated_excess_usd") or 0.0) + float(cx.get("estimated_cold_rebill_usd") or 0.0),
        2,
    )
    return {
        "version": __version__,
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "window_days": days,
        "estimated_total_api_waste_usd": total_est_waste_usd,
        "claude_code": cc,
        "openai_codex": cx,
        "gemini_cli": gm,
        "static_context_tax": st,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ai-cli-doctor",
        description="Zero-dependency local quota & session bug auditor for Claude Code, OpenAI Codex, and Google Gemini CLI.",
    )
    parser.add_argument("--days", type=int, default=14, help="Lookback window in days (default: 14)")
    parser.add_argument("--max-files", type=int, default=150, help="Max recent session files per tool (default: 150)")
    parser.add_argument("--home", type=str, default="", help="Override HOME directory path")
    parser.add_argument(
        "--workspace",
        type=str,
        default="",
        help="Workspace directory to scan for CLAUDE.md/AGENTS.md/GEMINI.md (defaults to cwd unless --home is overridden)",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    parser.add_argument(
        "--share",
        action="store_true",
        help="Emit a redacted Markdown table ready to paste into GitHub Issues / Reddit / X",
    )
    parser.add_argument("--no-redact", action="store_true", help="Show full local filenames instead of redacted names")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors")
    parser.add_argument(
        "--quiet-cta",
        action="store_true",
        help="Suppress the --share / repository footer tip when WARN findings are present",
    )
    parser.add_argument(
        "--codex-rebill-rate-per-m",
        type=float,
        default=2.25,
        help="Net USD cost per 1M dropped Codex cached input tokens (default: 2.25)",
    )
    parser.add_argument(
        "--claude-excess-rate-per-m",
        type=float,
        default=0.60,
        help="Blended USD cost per 1M excess Claude Code context tokens above v2.1.348 baseline (default: 0.60)",
    )
    parser.add_argument(
        "--strict-exit",
        action="store_true",
        help="Exit with code 2 when any WARN status is detected (useful for local shell hooks)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    home = Path(args.home).expanduser() if args.home else Path.home()
    if args.workspace:
        workspace: Path | None = Path(args.workspace).expanduser()
    elif not args.home:
        workspace = Path.cwd()
    else:
        workspace = None

    report = build_report(
        home=home,
        days=max(1, args.days),
        max_files=max(1, args.max_files),
        redact=not args.no_redact,
        codex_rebill_rate_per_m=args.codex_rebill_rate_per_m,
        claude_excess_rate_per_m=args.claude_excess_rate_per_m,
        workspace=workspace,
    )

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.share:
        print(render_share_markdown(report))
    else:
        use_color = (not args.no_color) and sys.stdout.isatty()
        if os.environ.get("FORCE_COLOR") == "1":
            use_color = True
        print(render_report(report, use_color=use_color, show_cta=not args.quiet_cta))

    if args.strict_exit:
        any_warn = any(
            report.get(k, {}).get("status") == "WARN"
            for k in ("claude_code", "openai_codex", "gemini_cli", "static_context_tax")
        )
        return 2 if any_warn else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
