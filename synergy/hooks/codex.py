#!/usr/bin/env python3
"""Adapt Codex hook events to Synergy's existing policy and runtime."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from attribution_guard import evaluate


def git_bash():
    if os.name == "nt":
        git = shutil.which("git")
        candidates = ([Path(git).parent.parent] if git else [])
        candidates += [Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git"]
        for candidate in candidates:
            bash = candidate / "bin" / "bash.exe"
            if bash.is_file():
                return str(bash)
    return shutil.which("bash")


def repository_host(raw, bash):
    if not bash:
        return ""
    try:
        result = subprocess.run(
            [bash, str(ROOT / "hooks/repo-host.sh")],
            input=raw, encoding="utf-8", capture_output=True, check=True, timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def adapt(raw):
    event = json.loads(raw)
    kind = event.get("hook_event_name")
    if kind == "PreToolUse":
        denial = evaluate(raw)
        return denial or {}
    if kind not in ("SessionStart", "SubagentStart"):
        return {}

    bash = git_bash()
    pieces = []
    host = repository_host(raw, bash)
    if host and (kind == "SessionStart" or host != "Repository host: GitHub."):
        pieces.append(host)
    if kind == "SessionStart":
        pieces.append(
            f"Synergy plugin root: {ROOT.as_posix()}. "
            "When using a Synergy skill, first read references/codex-runtime.md "
            "in that plugin. The file maps Synergy workflow instructions to Codex."
        )
        data = os.environ.get("PLUGIN_DATA")
        if data:
            pieces.append(f"Synergy plugin data: {Path(data).as_posix()}.")
        if bash:
            pieces.append(f"Synergy Bash executable: {Path(bash).as_posix()}.")
    if not pieces:
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": kind,
            "additionalContext": "\n".join(pieces),
        },
    }


if __name__ == "__main__":
    print(json.dumps(adapt(sys.stdin.buffer.read().decode("utf-8"))))
