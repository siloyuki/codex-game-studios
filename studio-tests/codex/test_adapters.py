"""Run with Python 3.11+ and Bash. No model request or user settings required."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]


def execute(*args, cwd=ROOT, env=None, status=0):
    result = subprocess.run(args, cwd=cwd, capture_output=True, env=env,
                            encoding="utf-8", timeout=45)
    if result.returncode != status:
        raise AssertionError(f"{args} exited {result.returncode}\n{result.stderr}\n{result.stdout}")
    return result.stdout


class Adapters(unittest.TestCase):
    def test_shared_sources_and_generated_entries_match(self):
        execute(sys.executable, "tools/codex/sync.py", "--check")
        for path in (ROOT / ".claude/agents").glob("*.md"):
            with self.subTest(role=path.stem):
                agent = ROOT / ".codex/agents" / f"{path.stem}.toml"
                fields = tomllib.loads(agent.read_text(encoding="utf-8"))
                self.assertEqual(fields["name"], path.stem)
                self.assertIn(path.relative_to(ROOT).as_posix(), fields["developer_instructions"])
                self.assertTrue(fields["description"])
                self.assertNotIn("model", fields)
        for path in (ROOT / ".claude/skills").glob("*/SKILL.md"):
            name = path.parent.name
            with self.subTest(skill=name):
                shared = path.read_text(encoding="utf-8")
                folder = ROOT / ".agents/skills" / name
                adapter = (folder / "SKILL.md").read_text(encoding="utf-8")
                alias = re.search(r"^allowed-tools: Skill\(([\w-]+)\)$", shared, re.M)
                target = f".agents/skills/{alias[1]}/SKILL.md" if alias else path.relative_to(ROOT).as_posix()
                self.assertIn(target, adapter)
                self.assertTrue((ROOT / target).is_file())
                self.assertNotRegex(adapter, r"CLAUDE_SKILL_DIR|\$ARGUMENTS|!`")
                injected = re.findall(r"^!`(.+)`$", shared, re.M)
                commands = re.findall(r"^```bash\n(.+?)\n```", adapter, re.M | re.S)
                self.assertEqual(len(injected), sum(len(c.splitlines()) for c in commands))
                for command in injected:
                    if "resolve_config --keys" in command:
                        self.assertIn(command.split('" ')[-1] + "\n", adapter)
                policy = folder / "agents/openai.yaml"
                explicit = "disable-model-invocation: true" in shared.partition("\n---\n")[0]
                self.assertEqual(policy.exists(), explicit)
                if explicit:
                    self.assertIn("allow_implicit_invocation: false", policy.read_text(encoding="utf-8"))

    def test_check_detects_drift_and_sync_preserves_custom_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ("tools/codex", ".claude/skills", ".claude/agents"):
                shutil.copytree(ROOT / folder, root / folder)
            sync = (sys.executable, "tools/codex/sync.py")
            execute(*sync, cwd=root)
            path = root / ".agents/skills/start/SKILL.md"
            original = path.read_bytes()
            path.unlink()
            execute(*sync, "--check", cwd=root, status=1)
            self.assertFalse(path.exists())
            execute(*sync, cwd=root)
            self.assertEqual(path.read_bytes(), original)
            path.write_bytes(b"my custom skill")
            other = root / ".agents/skills/prototype/SKILL.md"
            other.unlink()
            execute(*sync, cwd=root, status=1)
            self.assertEqual(path.read_bytes(), b"my custom skill")
            self.assertFalse(other.exists(), "conflicts should stop all writes")
            path.write_bytes(original)
            execute(*sync, cwd=root)
            with (root / ".claude/skills/start/SKILL.md").open("a", encoding="utf-8") as skill:
                skill.write("\n!`touch unexpected`\n")
            execute(*sync, cwd=root, status=1)
            self.assertFalse((root / "unexpected").exists())

    def test_sync_does_not_write_through_linked_adapters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            elsewhere = Path(temp) / "elsewhere"
            for folder in ("tools/codex", ".claude/skills", ".claude/agents"):
                shutil.copytree(ROOT / folder, root / folder)
            elsewhere.mkdir()
            try:
                (root / ".agents").symlink_to(elsewhere, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlinks unavailable: {exc}")
            execute(sys.executable, "tools/codex/sync.py", cwd=root, status=1)
            self.assertFalse(list(elsewhere.iterdir()))
            self.assertFalse((root / ".codex/agents").exists())

    def test_settings_and_root_detection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ("hooks", "scripts", "docs", "engines"):
                shutil.copytree(ROOT / ".claude" / folder, root / ".claude" / folder)
            project = root / "project.yaml"
            project.write_text("schema_version: 1\nengine:\n  code_root: .\n", encoding="utf-8")
            configure = ("bash", ".claude/scripts/config-set.sh")
            resolve = ("bash", ".claude/hooks/yaml-helper.sh", "resolve_config",
                       "--keys", "workflow,automation,review_mode,team.size")
            before = project.read_bytes()
            execute(*configure, "modes.rigor", "full", "--dry-run", cwd=root)
            self.assertEqual(project.read_bytes(), before)
            self.assertIn("workflow: minimal", execute(*resolve, cwd=root))
            execute(*configure, "modes.rigor", "full", cwd=root)
            execute(*configure, "--local", "modes.review_mode", "solo", cwd=root)
            values = execute(*resolve, cwd=root)
            self.assertIn("workflow: full (rigor:full)", values)
            self.assertIn("review_mode: solo (project.local.yaml)", values)
            for hidden in (".codex", ".agents"):
                (root / hidden).mkdir()
                (root / hidden / "ignore.js").touch()
            (root / "game.js").touch()
            snapshot = execute("bash", ".claude/scripts/project-state.sh", cwd=root)
            self.assertIn("source_files\t1\t.", snapshot)

    def test_engine_roots_and_reserved_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ("hooks", "scripts", "docs", "engines"):
                shutil.copytree(ROOT / ".claude" / folder, root / ".claude" / folder)
            project = root / "project.yaml"
            project.write_text("schema_version: 1\n", encoding="utf-8")
            resolve = ("bash", ".claude/hooks/yaml-helper.sh", "resolve_config", "--keys", "engine_row")
            for engine, code, tests in (("Web", "src", "tests"), ("Godot", "src", "tests"),
                                        ("Unity", "Assets", "Assets/Tests"),
                                        ("Unreal", "Source", "Source/<Module>/Private/Tests")):
                with self.subTest(engine=engine):
                    execute("bash", ".claude/scripts/config-set.sh", "engine.name", engine, cwd=root)
                    row = execute(*resolve, cwd=root)
                    self.assertIn(f"code_root={code}(engine.name)", row)
                    self.assertIn(f"test_root={tests}(engine.name)", row)
                    state = execute("bash", ".claude/scripts/project-state.sh", cwd=root)
                    self.assertIn(f"code_root\t{code}\tengine.name", state)
            for name in (".agents", ".codex"):
                (root / name / "nested").mkdir(parents=True)
                project.write_text(f"engine:\n  code_root: {name}\n  test_root: {name}/nested\n",
                                   encoding="utf-8")
                row = execute(*resolve, cwd=root)
                self.assertIn("code_root=invalid(engine.code_root: framework folder", row)
                self.assertIn("test_root=invalid(engine.test_root: framework folder", row)
                state = execute("bash", ".claude/scripts/project-state.sh", cwd=root)
                self.assertIn("source_files\tunknown\tcode_root invalid", state)

    def test_brief_provenance_is_not_a_gameplay_requirement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "index.html").touch()
            brief = root / "brief.md"
            content = (
                "## First minute\n낮에 연습한다. *(provisional)*\n"
                "노을이 진다. 찌가 잠긴다! *(inferred (strong))*\n"
                "## Challenge\nCatch a fish. *(guessed)* Try again? *(you said)*\n"
                "## Features\n- [ ] 노을이 질 때만 등장하는 희귀어\n"
            )
            brief.write_text(content, encoding="utf-8")
            result = execute("bash", ".claude/scripts/one-shot-check.sh", root, "--checklist")
            rows = [line.split("\t") for line in result.splitlines()]
            self.assertEqual({row[1]: row[4] for row in rows}, {
                "F1": "노을이 질 때만 등장하는 희귀어", "M1": "낮에 연습한다.",
                "M2": "노을이 진다.", "M3": "찌가 잠긴다!",
                "C1": "Catch a fish.", "C2": "Try again?",
            })
            self.assertEqual(brief.read_text(encoding="utf-8"), content)

    def test_no_browser_is_reported_as_unassessed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = root / "index.html"
            html.write_text("<html></html>", encoding="utf-8")
            out = root / "page.png"
            env = dict(os.environ, PAGE_SHOT_BROWSER=str(root / "missing"))
            result = execute("bash", ".claude/scripts/page-shot.sh", html, out, env=env, status=3)
            self.assertIn("not_assessed\tno browser found", result)
            self.assertFalse(out.exists())

    def test_browser_replay(self):
        scripts = ROOT / ".claude/scripts"
        if subprocess.run(["bash", scripts / "page-shot.sh", "--which"],
                          capture_output=True).returncode == 3:
            self.skipTest("no supported local browser")
        with tempfile.TemporaryDirectory(prefix="codex studio ") as temp:
            root = Path(temp)
            (root / "design").mkdir()
            (root / "design/game-brief.md").write_text("# Test\n\n## Keep\n", encoding="utf-8")
            execute("bash", scripts / "one-shot-new.sh", "demo", "--title", "게임", "--root", root)
            folder = root / "prototypes/demo"
            run = subprocess.run(["bash", scripts / "one-shot-check.sh", folder, "--keys",
                                  "Enter wait:0.3 KeyP wait:1.5 KeyP wait:0.5"],
                                 capture_output=True, encoding="utf-8", timeout=45)
            result = run.stdout
            missing = re.search(
                r"^not_assessed\tscripted run\t.*error while loading shared libraries: ([^:\n]+):",
                result, re.M)
            if run.returncode == 3 and missing:
                self.skipTest(f"browser needs {missing[1]}, replay NOT ASSESSED (see README.md)")
            if run.returncode == 3 and re.search(
                    r"^not_assessed\tscripted run\t.*sandbox.*Operation not permitted", result, re.M):
                self.skipTest("sandbox denied Chromium launch, browser replay NOT ASSESSED")
            self.assertEqual(run.returncode, 0, run.stderr + result)
            self.assertIn("uncaught\tplay\t0", result)
            self.assertIn("responds\tchanged", result)
            self.assertNotIn("not_assessed", result)
            self.assertTrue((folder / "evidence/play.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


@unittest.skipUnless(shutil.which("codex"), "Codex CLI not installed")
class CodexCLI(unittest.TestCase):
    def test_discovery_without_model_or_persisted_trust(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            env = dict(os.environ, CODEX_HOME=str(home))
            (home / "config.toml").write_text(
                f'[projects.{json.dumps(str(ROOT))}]\ntrust_level = "trusted"\n', encoding="utf-8")
            entries = self.list_entries(env)
            skills = {s["name"] for s in entries["skills"] if s["enabled"] and s["scope"] == "repo"}
            expected = {s.parent.name for s in (ROOT / ".claude/skills").glob("*/SKILL.md")}
            self.assertFalse(expected - skills)
            events = {h["eventName"] for h in entries["hooks"] if h["source"] == "project" and h["enabled"]}
            hooks = json.loads((ROOT / ".codex/hooks.json").read_text(encoding="utf-8"))["hooks"]
            self.assertEqual({k[0].lower() + k[1:] for k in hooks}, events)
            prompt = execute("codex", "debug", "prompt-input", "studio discovery", env=env)
            self.assertIn("Game Studios for Codex", prompt)
            for role in (ROOT / ".claude/agents").glob("*.md"):
                self.assertIn(f"{role.stem}: {{", prompt, role.stem)
            for skill in expected:
                hidden = (ROOT / ".agents/skills" / skill / "agents/openai.yaml").exists()
                self.assertEqual(f"/{skill}/SKILL.md" in prompt, not hidden, skill)
            rule = ("codex", "execpolicy", "check", "--rules", ".codex/rules/studio.rules", "--")
            self.assertEqual(json.loads(execute(*rule, "git", "reset", "--hard", env=env))["decision"],
                             "forbidden")
            self.assertFalse(json.loads(execute(*rule, "git", "status", env=env))["matchedRules"])

    def list_entries(self, env):
        # Use the CLI's local JSON-RPC discovery endpoints without starting a thread.
        with subprocess.Popen(["codex", "app-server", "--stdio", "--strict-config"],
                              cwd=ROOT, env=env, encoding="utf-8", stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            timer = threading.Timer(20, proc.kill)
            timer.start()
            try:
                def rpc(method, params, number=None):
                    request = {"method": method, "params": params}
                    if number is not None:
                        request["id"] = number
                    proc.stdin.write(json.dumps(request) + "\n")
                    proc.stdin.flush()
                    if number is None:
                        return
                    for line in proc.stdout:
                        reply = json.loads(line)
                        if reply.get("id") == number:
                            self.assertNotIn("error", reply)
                            return reply["result"]
                    self.fail(f"no response to {method}")

                rpc("initialize", {"clientInfo": {"name": "studio-tests", "version": "1"},
                                   "capabilities": {"experimentalApi": True}}, 1)
                rpc("initialized", {})
                entries = {}
                for number, key in enumerate(("skills", "hooks"), start=2):
                    data = rpc(f"{key}/list", {"cwds": [str(ROOT)]}, number)["data"][0]
                    self.assertFalse(data["errors"], data["errors"])
                    entries[key] = data[key]
                return entries
            finally:
                proc.stdin.close()
                proc.wait()
                timer.cancel()
