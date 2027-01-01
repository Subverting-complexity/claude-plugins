#!/usr/bin/env python3
"""Render Synergy's Codex manifest and lifecycle hook configuration."""

import argparse
import json
from pathlib import Path


PLUGIN = Path(__file__).resolve().parent / "synergy"


UNIX_LAUNCHER = (
    'bash -c \'source "$PLUGIN_ROOT/scripts/find-python.sh"; '
    'if ! find_python; then echo "Synergy hooks require Python 3.8 or later." >&2; exit 1; fi; '
    'exec "${BASE_PY[@]}" "$PLUGIN_ROOT/hooks/codex.py"\''
)
WINDOWS_LAUNCHER = (
    "$script = Join-Path $env:PLUGIN_ROOT 'hooks/codex.py'; "
    "foreach ($name in 'py', 'python3', 'python') { "
    'if (-not (Get-Command $name -CommandType Application -ErrorAction SilentlyContinue)) { continue }; '
    "$pythonArgs = @(); if ($name -eq 'py') { $pythonArgs = @('-3') }; "
    "& $name @pythonArgs -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>$null; "
    'if ($LASTEXITCODE -eq 0) { & $name @pythonArgs $script; exit $LASTEXITCODE } }; '
    "[Console]::Error.WriteLine('Synergy hooks require Python 3.8 or later.'); exit 1"
)


def render():
    claude = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    return json.dumps({
        "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        "name": claude["name"],
        "version": claude["version"],
        "description": "Plan, build and independently review software changes, from local commits to GitHub pull requests.",
        "author": claude["author"],
        "repository": claude["repository"],
        "license": claude["license"],
        "extensions": {
            "com.openai": {
                "requires_local_executor": True,
                "hooks": "./hooks/codex.json",
            },
        },
    }, indent=2, ensure_ascii=False) + "\n"

def render_hooks():
    handler = {
        "type": "command",
        "command": UNIX_LAUNCHER,
        "commandWindows": WINDOWS_LAUNCHER,
    }
    hooks = {event: [{"hooks": [handler]}] for event in ("SessionStart", "SubagentStart")}
    hooks["PreToolUse"] = [{"hooks": [handler], "matcher": "^(Bash|PowerShell|mcp__.*)$"}]
    return json.dumps({"hooks": hooks}, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = (
        (PLUGIN / "plugin.json", render()),
        (PLUGIN / "hooks/codex.json", render_hooks()),
    )
    for path, expected in outputs:
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                parser.exit(1, f"{path.name} is stale. Run python sync-codex-manifest.py.\n")
        else:
            with path.open("w", encoding="utf-8", newline="\n") as file:
                file.write(expected)


if __name__ == "__main__":
    main()
