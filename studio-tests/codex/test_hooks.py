"""Exercise Codex hook payloads against the real studio validators in a scratch repo."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOOKS = json.loads((ROOT / ".codex/hooks.json").read_text(encoding="utf-8"))["hooks"]


class Hooks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio hook ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for path in (".claude/hooks", ".claude/scripts", "tools/codex"):
            shutil.copytree(ROOT / path, self.root / path)
        self.write("project.yaml", "schema_version: 1\n")
        self.write(".agents/skills/start/SKILL.md", "test")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def hook(self, event, command=None, tool="apply_patch", status=0, **extra):
        payload = {"session_id": "test", "cwd": str(self.root), "hook_event_name": event, **extra}
        if command is not None:
            payload.update(tool_name=tool, tool_input={"command": command})
        group, = HOOKS[event]
        if command is not None:
            self.assertTrue(re.fullmatch(group["matcher"], tool))
        handler, = group["hooks"]
        result = subprocess.run(["bash", "-c", handler["command"]],
                                input=json.dumps(payload), cwd=payload["cwd"],
                                encoding="utf-8", capture_output=True, timeout=handler["timeout"])
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        if status:
            return result.stderr
        if event == "SessionStart" or not result.stdout:
            return result.stdout
        response = json.loads(result.stdout)
        if event.endswith("ToolUse"):
            detail = response["hookSpecificOutput"]
            self.assertEqual(detail["hookEventName"], event)
            self.assertNotIn("permissionDecision", detail)
            self.assertEqual(detail["additionalContext"], response["systemMessage"])
        return response["systemMessage"]

    def test_session_start_and_logs(self):
        self.assertIn("$start", self.hook("SessionStart", source="startup"))
        self.hook("SubagentStart", agent_type="qa-lead")
        self.hook("SubagentStop", agent_type="qa-lead", last_assistant_message="private text")
        self.hook("PreCompact")
        self.hook("Stop", last_assistant_message="private text")
        logs = self.root / "production/session-logs"
        self.assertTrue((logs / "compaction-log.txt").is_file())
        audit = (logs / "agent-audit.log").read_text()
        self.assertIn("test | Agent invoked: qa-lead", audit)
        self.assertIn("test | Agent completed: qa-lead", audit)
        self.assertIn("qa-lead", (logs / "session-cost.md").read_text())
        for path in logs.iterdir():
            self.assertNotIn("private text", path.read_text())

    def test_logging_failure_does_not_request_another_turn(self):
        self.write(".claude/hooks/session-stop.sh", "exit 2\n")
        self.assertIn("Studio check did not run", self.hook("Stop", status=1))

    def test_command_is_data_and_push_warning_is_advisory(self):
        self.assertFalse(self.hook("PreToolUse", "touch unexpected", "Bash"))
        self.assertFalse((self.root / "unexpected").exists())
        message = self.hook("PreToolUse", "git status && git push origin main", "Bash")
        self.assertIn("protected branch", message)

    def test_commit_checks_staged_json_not_just_worktree(self):
        path = self.write("assets/data/items.json", "{bad")
        subprocess.run(["git", "add", "--", "assets/data/items.json"], cwd=self.root, check=True)
        path.write_text("{}")
        message = self.hook("PreToolUse", 'git commit -m "feat: items"', "Bash", status=2)
        self.assertIn("items.json is not valid JSON", message)
        subprocess.run(["git", "add", "--", "assets/data/items.json"], cwd=self.root, check=True)
        self.hook("PreToolUse", 'git commit -m "feat: items"', "Bash")

    def test_multiple_paths_renames_and_protected_files(self):
        patch = "*** Begin Patch\n*** Add File: greeting.md\n+*** Update File: .env\n"
        self.assertFalse(self.hook("PreToolUse", patch + "*** End Patch"))
        for action in ("Update File: .env.local", "Delete File: Art/Tree.uasset",
                       "Update File: map.txt\n*** Move to: Content/map.umap"):
            with self.subTest(action=action):
                result = self.hook("PreToolUse", patch + f"*** {action}\n*** End Patch", status=2)
                self.assertIn("protect", result)

    def test_write_checks_resolve_nested_cwd(self):
        nested = self.root / "src"
        nested.mkdir()
        patch = ("*** Begin Patch\n*** Add File: ../prototypes/test/demo.js\n+hello\n"
                 "*** Add File: ../project.local.yaml\n+engine:\n+  name: Unity\n*** End Patch")
        result = self.hook("PreToolUse", patch, cwd=str(nested))
        self.assertIn("PROTOTYPE", result)
        self.assertIn("cannot be set locally", result)
        self.write("project.yaml", "modes:\n  rigor: invalid\n")
        patch = "*** Begin Patch\n*** Update File: ../project.yaml\n@@\n+test\n*** End Patch"
        self.assertIn("invalid", self.hook("PostToolUse", patch, cwd=str(nested)))

    def test_post_edit_asset_data_and_skill_validation(self):
        target = self.write("assets/data/items.json", "[]")
        patch = ("*** Begin Patch\n*** Update File: .claude/skills/start/SKILL.md\n@@\n+text\n"
                 "*** Update File: old.json\n*** Move to: assets/data/items.json\n*** End Patch")
        self.write(".claude/skills/start/SKILL.md", "text\n")
        self.write(".agents/skills/skill-test/SKILL.md", "test")
        self.assertIn("$skill-test static start", self.hook("PostToolUse", patch))
        target.write_text("{")
        self.assertIn("items.json is not valid JSON", self.hook("PostToolUse", patch, status=2))

    def test_registry_removals_warn_without_modifying_source(self):
        original = "entities:\n  - name: fox\n    status: active\n  - name: bird\n    status: active\n"
        target = self.write("design/registry/entities.yaml", original)
        patch = ("*** Begin Patch\n*** Update File: design/registry/entities.yaml\n@@\n"
                 " entities:\n-  - name: fox\n-    status: active\n   - name: bird\n*** End Patch")
        self.assertIn("fox", self.hook("PreToolUse", patch))
        self.assertEqual(target.read_text(), original)
        ambiguous = ("*** Begin Patch\n*** Update File: design/registry/entities.yaml\n@@\n"
                     "-    status: active\n+    status: deprecated\n*** End Patch")
        self.assertIn("skipped", self.hook("PreToolUse", ambiguous))

    def test_registry_moves(self):
        registry = "design/registry/entities.yaml"
        original = "entities:\n  - name: fox\n    status: active\n"
        current = self.write(registry, original)
        patch = (f"*** Begin Patch\n*** Update File: {registry}\n"
                 "*** Move to: backup.yaml\n@@\n entities:\n*** End Patch")
        self.assertIn("fox", self.hook("PreToolUse", patch))
        self.assertEqual(current.read_text(), original)
        current.rename(self.root / "backup.yaml")
        patch = ("*** Begin Patch\n*** Update File: backup.yaml\n"
                 f"*** Move to: {registry}\n@@\n entities:\n*** End Patch")
        self.assertIn("registry.sh validate", self.hook("PreToolUse", patch))
        self.assertFalse(current.exists())
