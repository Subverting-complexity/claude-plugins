"""Offline tests for the shared workflow's Codex entry points."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1] / "synergy"
sys.path.insert(0, str(ROOT / "scripts"))

import wf_claim_label as claims

spec = importlib.util.spec_from_file_location("synergy_codex_hooks", ROOT / "hooks/codex.py")
codex_hooks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(codex_hooks)


class CodexHooksTests(unittest.TestCase):
    def test_configured_launcher_passes_event_to_attribution_guard(self):
        config = json.loads((ROOT / "hooks/codex.json").read_text(encoding="utf-8"))
        handler = config["hooks"]["PreToolUse"][0]["hooks"][0]
        if os.name == "nt":
            shell = shutil.which("powershell.exe") or shutil.which("pwsh")
            arguments = ["-NoProfile", "-Command", handler["commandWindows"]]
        else:
            shell = shutil.which("bash")
            arguments = ["-c", handler["command"]]
        if not shell:
            self.skipTest("The platform's Codex hook shell is unavailable")
        env = os.environ.copy()
        env["PLUGIN_ROOT"] = str(ROOT)
        env["PATH"] = os.pathsep.join((str(Path(sys.executable).parent), os.defpath))
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / ".git").mkdir()
            payload = json.dumps({
                "hook_event_name": "PreToolUse",
                "cwd": directory,
                "tool_name": "Bash",
                "tool_input": {"command": 'git commit -m "Generated with Codex"'},
            })
            result = subprocess.run(
                [shell, *arguments], input=payload, env=env, encoding="utf-8",
                capture_output=True, timeout=20,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_start_reports_host_and_plugin_runtime(self):
        raw = json.dumps({"hook_event_name": "SessionStart"})
        data = ROOT / "test-plugin-data"
        with patch.dict(os.environ, {"PLUGIN_DATA": str(data)}), patch.object(
            codex_hooks, "git_bash", return_value="bash"
        ), patch.object(codex_hooks, "repository_host", return_value="Repository host: GitHub."):
            result = codex_hooks.adapt(raw)["hookSpecificOutput"]
        self.assertEqual(result["hookEventName"], "SessionStart")
        self.assertIn("Repository host: GitHub.", result["additionalContext"])
        self.assertIn(ROOT.as_posix(), result["additionalContext"])
        self.assertIn(data.as_posix(), result["additionalContext"])
        self.assertIn("references/codex-runtime.md", result["additionalContext"])

    def test_subagent_only_receives_non_github_notice(self):
        raw = json.dumps({"hook_event_name": "SubagentStart"})
        with patch.object(codex_hooks, "git_bash", return_value="bash"), patch.object(
            codex_hooks, "repository_host", side_effect=["Repository host: GitHub.", "Azure DevOps"]
        ):
            self.assertEqual(codex_hooks.adapt(raw), {})
            result = codex_hooks.adapt(raw)["hookSpecificOutput"]
        self.assertEqual(result, {"hookEventName": "SubagentStart", "additionalContext": "Azure DevOps"})

    def test_write_policy_checks_codex_attribution_and_respects_project_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            (cwd / ".git").mkdir()
            raw = json.dumps({
                "hook_event_name": "PreToolUse",
                "cwd": str(cwd),
                "tool_name": "Bash",
                "tool_input": {"command": 'git commit -m "Generated with Codex"'},
            })
            denial = codex_hooks.adapt(raw)["hookSpecificOutput"]
            self.assertEqual(denial["permissionDecision"], "deny")
            (cwd / "ClaudeProject.md").write_text(
                "## AI Attribution\n\n| Setting | Value |\n| --- | --- |\n"
                "| ai-attribution | allowed |\n", encoding="utf-8"
            )
            self.assertEqual(codex_hooks.adapt(raw), {})


class CodexClaimsTests(unittest.TestCase):
    def tearDown(self):
        claims.reset_claim_label_state()

    def session(self, **environment):
        claims.reset_claim_label_state()
        with patch.dict("os.environ", environment, clear=True):
            return claims.session_label()

    def test_root_session_matches_across_workers_but_not_across_runs(self):
        first = self.session(CODEX_SESSION_ID="session:first", CODEX_THREAD_ID="worker.one")
        second = self.session(CODEX_SESSION_ID="session:first", CODEX_THREAD_ID="worker.two")
        other = self.session(CODEX_SESSION_ID="session:second", CODEX_THREAD_ID="worker.one")
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)
        self.assertLessEqual(len(first), 50)

    def test_old_clients_and_explicit_workflow_ids(self):
        first = self.session(CODEX_THREAD_ID="thread.one")
        self.assertEqual(first, self.session(CODEX_THREAD_ID="thread.one"))
        self.assertNotEqual(first, self.session(CODEX_THREAD_ID="thread.two"))
        self.assertEqual(
            self.session(WF_SESSION_ID="explicit-run", CODEX_THREAD_ID="thread.one"),
            claims.SESSION_LABEL_PREFIX + "explicit-run",
        )


if __name__ == "__main__":
    unittest.main()
