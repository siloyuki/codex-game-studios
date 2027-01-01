#!/usr/bin/env python3
"""Adapt local Codex events to the studio's existing Bash checks."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SESSION = {
    "SessionStart": ("session-start", "detect-gaps"),
    "PreCompact": ("pre-compact",),
    "Stop": ("session-stop",),
    "SubagentStart": ("log-agent",),
    "SubagentStop": ("log-agent-stop",),
}
REGISTRIES = {"design/registry/entities.yaml", "docs/architecture/tr-registry.yaml"}
HEADER = re.compile(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+)$", re.M)


class ToolFeedback(Exception):
    """An explicit PreToolUse denial or PostToolUse error for the model."""


def run(script, payload, *args):
    # A hook receives commands as untrusted data. Only run fixed project helpers.
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(ROOT))
    if script == "hooks/session-start":
        env["CI"] = "1"  # Skip the upstream background release check.
    result = subprocess.run(
        ["bash", f".claude/{script}.sh", *args], cwd=ROOT, env=env,
        input=json.dumps(payload, ensure_ascii=False), encoding="utf-8",
        errors="replace", capture_output=True,
    )
    if result.returncode == 2 and script in {"hooks/validate-commit", "hooks/validate-assets"}:
        raise ToolFeedback(result.stderr or f"{script} reported an error.")
    if result.returncode:
        raise RuntimeError(f"{script} exited {result.returncode}: {result.stderr.strip()}")
    output = result.stdout.strip()
    if output.startswith("{"):
        response = json.loads(output)
        return response.get("systemMessage") or response.get("hookSpecificOutput", {}).get("additionalContext", "")
    return output or result.stderr.strip()


def patch_files(command, cwd):
    """Yield repo-relative targets, including both ends of a move."""
    patch = command.replace("\r\n", "\n")
    matches = list(HEADER.finditer(patch))
    for index, header in enumerate(matches):
        operation, raw = header.groups()
        path = Path(cwd, raw.strip().replace("\\", "/"))
        resolved = path.resolve()
        for candidate in (path, resolved):
            if candidate.name.lower().startswith(".env") or candidate.suffix.lower() in {".uasset", ".umap"}:
                raise ToolFeedback(f"Studio rules protect {candidate.name} from patch edits.")
        try:
            relative = resolved.relative_to(ROOT).as_posix()
        except ValueError:
            continue  # Never read arbitrary files outside this studio.
        following = matches[index + 1] if index + 1 < len(matches) else None
        if operation == "Update File" and following and following[1] == "Move to":
            operation = "Delete File"
        end = following.start() if following else len(patch)
        yield operation, relative, patch[header.end():end].split("\n")


def registry_content(path, operation, lines):
    """Preview exact hunks only. Never guess at a fuzzy match or apply a patch."""
    if operation == "Delete File":
        return ""
    if operation == "Add File":
        return "".join(line[1:] + "\n" for line in lines if line.startswith("+"))
    if operation == "Move to":
        return None  # The destination is not the source of the hunks.
    original = (ROOT / path).read_text(encoding="utf-8").splitlines(keepends=True)
    cursor, result = 0, []
    hunks = [[]]
    for line in lines:
        if line.startswith("@@"):
            hunks.append([])
        elif line.startswith((" ", "+", "-")):
            hunks[-1].append(line)
    for hunk in filter(None, hunks):
        before = [line[1:] for line in hunk if not line.startswith("+")]
        after = [line[1:] + "\n" for line in hunk if not line.startswith("-")]
        positions = [i for i in range(cursor, len(original) - len(before) + 1)
                     if [s.rstrip("\n") for s in original[i:i + len(before)]] == before]
        if len(positions) != 1:
            return None
        result.extend(original[cursor:positions[0]])
        result.extend(after)
        cursor = positions[0] + len(before)
    return "".join(result + original[cursor:])


def check_patch(data, command):
    pre = data["hook_event_name"] == "PreToolUse"
    files = list(patch_files(command, data.get("cwd") or ROOT))
    for operation, path, lines in files:
        item = {"tool_name": "Write", "tool_input": {"file_path": path}}
        if data.get("agent_type"):
            item["agent_type"] = data["agent_type"]
        if pre:
            if operation == "Add File" or path in REGISTRIES:
                content = registry_content(path, operation, lines)
                if content is None:
                    yield f"Registry comparison skipped for {path}. Check the diff and run bash .claude/scripts/registry.sh validate."
                    continue
                item["tool_input"]["content"] = content
                if path in REGISTRIES:
                    yield run("hooks/validate-registry", item)
                if operation == "Add File":
                    yield run("hooks/validate-write", item)
            continue
        if operation == "Delete File" or not (ROOT / path).is_file():
            continue
        # Inspect the real result of updates, even with multiple or fuzzy hunks.
        if operation != "Add File":
            args = ["check", path, "--tool", "Edit"]
            if data.get("agent_type"):
                args += ["--agent", data["agent_type"]]
            rows = run("scripts/write-guard", {}, *args)
            yield "\n".join(row for row in rows.splitlines() if not row.startswith("checked\t"))
        if path.startswith(("assets/", "Assets/", "Content/")):
            yield run("hooks/validate-assets", item)
        if path.startswith(".claude/skills/"):
            yield run("hooks/validate-skill-change", item)


def dispatch(data):
    event = data["hook_event_name"]
    if event in SESSION:
        # No transcript or conversation content is needed by the logging hooks.
        ids = {k: data[k] for k in ("session_id", "agent_type") if k in data}
        for hook in SESSION[event]:
            yield run(f"hooks/{hook}", ids)
    elif event in {"PreToolUse", "PostToolUse"}:
        tool = data.get("tool_name")
        if tool not in {"Bash", "apply_patch"}:
            return
        command = data["tool_input"]["command"]
        if not isinstance(command, str):
            raise ValueError("missing tool_input.command")
        if tool == "Bash" and event == "PreToolUse":
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            yield run("hooks/validate-commit", payload)
            yield run("hooks/validate-push", payload)
        elif tool == "apply_patch":
            yield from check_patch(data, command)


def main():
    data = json.load(sys.stdin)
    event = data["hook_event_name"]
    messages = list(dict.fromkeys(m for m in dispatch(data) if m))
    if not messages:
        return
    text = "\n".join(messages)
    text = re.sub(r"(?<![\w./-])/([a-z][\w-]*)",
                  lambda m: "$" + m[1] if (ROOT / ".agents/skills" / m[1] / "SKILL.md").is_file()
                  else m[0], text)
    if event == "SessionStart":
        print(text)
    else:
        output = {"systemMessage": text}
        if event in {"PreToolUse", "PostToolUse"}:
            output["hookSpecificOutput"] = {"hookEventName": event, "additionalContext": text}
        print(json.dumps(output))


if __name__ == "__main__":
    try:
        main()
    except ToolFeedback as error:
        print(str(error).strip(), file=sys.stderr)
        sys.exit(2)
    except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
        sys.exit(f"Studio check did not run: {error}")
