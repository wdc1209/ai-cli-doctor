from __future__ import annotations

import ast
import json
from pathlib import Path

import ai_cli_quota_doctor as doc


FORBIDDEN_NETWORK_MODULES = {
    "http",
    "urllib",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "socket",
    "ssl",
    "ftplib",
    "smtplib",
    "websocket",
    "websockets",
}


def test_zero_network_imports_ast_guarantee() -> None:
    src = Path(doc.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
    assert imported_roots.isdisjoint(FORBIDDEN_NETWORK_MODULES), (
        f"Offline guarantee violated by imports: {imported_roots & FORBIDDEN_NETWORK_MODULES}"
    )


def test_detects_claude_bloat_codex_cache_drop_and_gemini_gc(tmp_path: Path, capsys) -> None:
    # 1. Claude Code bloated turns (v2.1.352, >5,000 tok/call growth + >5,000 char tool_result)
    cc_file = tmp_path / ".claude" / "projects" / "demo" / "session-1.jsonl"
    cc_file.parent.mkdir(parents=True)
    bloated_tool = "x" * 5200
    cc_lines = [
        {
            "version": "2.1.352",
            "message": {
                "content": [{"type": "tool_result", "content": bloated_tool}],
                "usage": {"input_tokens": 200, "cache_creation_input_tokens": 1800, "cache_read_input_tokens": 10000},
            },
        },
        {
            "version": "2.1.352",
            "message": {
                "content": [{"type": "tool_result", "content": bloated_tool}],
                "usage": {"input_tokens": 400, "cache_creation_input_tokens": 5000, "cache_read_input_tokens": 12000},
            },
        },
    ]
    cc_file.write_text("\n".join(json.dumps(x) for x in cc_lines), encoding="utf-8")

    # 2. OpenAI Codex mid-thread cache drop (240K cached -> 0 cached on 245K input)
    cx_file = tmp_path / ".codex" / "sessions" / "2026" / "12" / "rollout-secret-project-name-987654.jsonl"
    cx_file.parent.mkdir(parents=True)
    cx_lines = [
        {
            "payload": {
                "info": {
                    "total_token_usage": {"total_tokens": 250000},
                    "last_token_usage": {"input_tokens": 242000, "cached_input_tokens": 240000},
                }
            }
        },
        {
            "payload": {
                "info": {
                    "total_token_usage": {"total_tokens": 500000},
                    "last_token_usage": {"input_tokens": 248000, "cached_input_tokens": 0},
                }
            }
        },
    ]
    cx_file.write_text("\n".join(json.dumps(x) for x in cx_lines), encoding="utf-8")

    # 3. Gemini CLI exposed sessionRetention + unconfined stdio MCP
    gm_dir = tmp_path / ".gemini"
    gm_dir.mkdir(parents=True)
    (gm_dir / "settings.json").write_text(
        json.dumps(
            {
                "toolSandboxing": True,
                "mcpServers": {"local-fs": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem"]}},
            }
        ),
        encoding="utf-8",
    )

    rc = doc.main(["--home", str(tmp_path), "--strict-exit", "--share"])
    assert rc == 2
    out = capsys.readouterr().out
    assert "| **Claude Code** | `WARN` |" in out
    assert "| **OpenAI Codex** | `WARN` |" in out
    assert "240,000" in out
    assert "| **Gemini CLI** | `WARN` |" in out
    assert "secret-project-name" not in out


def test_usd_waste_estimation_and_custom_rates(tmp_path: Path) -> None:
    cx_file = tmp_path / ".codex" / "sessions" / "2026" / "12" / "rollout-cost-check-123456.jsonl"
    cx_file.parent.mkdir(parents=True)
    cx_lines = [
        {
            "payload": {
                "info": {
                    "total_token_usage": {"total_tokens": 200000},
                    "last_token_usage": {"input_tokens": 200000, "cached_input_tokens": 200000},
                }
            }
        },
        {
            "payload": {
                "info": {
                    "total_token_usage": {"total_tokens": 410000},
                    "last_token_usage": {"input_tokens": 210000, "cached_input_tokens": 0},
                }
            }
        },
    ]
    cx_file.write_text("\n".join(json.dumps(x) for x in cx_lines), encoding="utf-8")

    report = doc.build_report(tmp_path, codex_rebill_rate_per_m=3.0)
    assert report["openai_codex"]["total_dropped_cached_tokens"] == 200000
    assert report["openai_codex"]["estimated_cold_rebill_usd"] == 0.6
    assert report["estimated_total_api_waste_usd"] == 0.6
    rendered = doc.render_report(report, use_color=False)
    assert "Est. API waste: ~$0.60 USD" in rendered


def test_static_context_tax_scanner(tmp_path: Path) -> None:
    home = tmp_path / "home"
    ws = tmp_path / "workspace"
    (home / ".claude").mkdir(parents=True)
    (home / ".codex").mkdir(parents=True)
    ws.mkdir(parents=True)

    # 12,000 bytes (~3,000 tok) global CLAUDE.md + 8,000 bytes (~2,000 tok) workspace AGENTS.md
    (home / ".claude" / "CLAUDE.md").write_text("a" * 12000, encoding="utf-8")
    (ws / "AGENTS.md").write_text("b" * 8000, encoding="utf-8")

    # 2 Claude MCP servers (1 disabled) + 3 Codex TOML MCP servers = 4 active servers (~4,800 tok)
    (home / ".claude.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "github": {"command": "npx"},
                    "postgres": {"command": "npx"},
                    "old": {"command": "npx", "disabled": True},
                }
            }
        ),
        encoding="utf-8",
    )
    (home / ".codex" / "config.toml").write_text(
        "[mcp_servers.playwright]\ncommand = 'npx'\n\n[mcp_servers.filesystem]\ncommand = 'npx'\n\n[mcp_servers.linear]\ncommand = 'npx'\n",
        encoding="utf-8",
    )

    report = doc.build_report(home, workspace=ws)
    st = report["static_context_tax"]
    assert st["detected"] is True
    assert st["status"] == "WARN"
    assert st["total_mcp_servers"] == 5
    assert st["instruction_tokens_per_turn"] == 5000
    assert st["per_turn_static_tokens"] == 11000
    assert st["projected_100_turn_tokens"] == 1100000


def test_warn_cta_footer_and_plugin_manifest_integrity(tmp_path: Path) -> None:
    repo_root = Path(doc.__file__).resolve().parent
    plugin_manifest = json.loads((repo_root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert plugin_manifest["name"] == "ai-cli-doctor"
    assert plugin_manifest["version"] == doc.__version__ == "0.2.0"
    assert (repo_root / "SKILL.md").is_file()
    assert (repo_root / "skills" / "ai-cli-doctor" / "SKILL.md").is_file()

    gm_dir = tmp_path / ".gemini"
    gm_dir.mkdir(parents=True)
    (gm_dir / "settings.json").write_text("{}", encoding="utf-8")
    report = doc.build_report(tmp_path)
    with_cta = doc.render_report(report, use_color=False, show_cta=True)
    without_cta = doc.render_report(report, use_color=False, show_cta=False)
    assert "Run with --share to export a redacted Markdown receipt" in with_cta
    assert "Run with --share to export a redacted Markdown receipt" not in without_cta
