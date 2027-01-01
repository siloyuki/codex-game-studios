# Game Studios for Codex

This repository is both a game template and its development toolkit. Work from
the directory containing `project.yaml`. Keep the template unconfigured when
maintaining the toolkit. Do not start a game just to test a framework change.

## Choosing a workflow

- A request to make or change a game (including "게임 만들어줘") uses
  `$prototype`. For a supplied game use `$prototype --from <path>`. When no
  engine is set, start with a playable browser game. Use `$start` for onboarding,
  `$brainstorm` for ideas and `$next-step` for a read-only recommendation.
- Use `$project-settings` for configuration, `$setup-engine` to choose an
  engine, and `$project-stage-detect` or `$adopt` for an existing project.
  See `.claude/docs/skills-reference.md` for the other studio workflows.
- Open the selected `.agents/skills/<name>/SKILL.md` even when routing from
  natural language. If the picker omits a skill, its file still works.
  Respect explicit-only skills (`agents/openai.yaml`). Suggest them by name
  and wait for the user's invocation.
- Answer in the user's language. Show studio commands as `$name` in Codex.
  Keep literal paths, shell commands, config keys, file formats and IDs intact.

## Running a studio workflow

The shared procedures, references, scripts and game templates live in
`.claude/`. They work without the Claude Code executable. Apply these mappings
throughout each procedure, including its reference files.

1. Use the body of the shared workflow. Treat its Claude frontmatter, model
   names, tool grants and `@` imports as host metadata. Each Codex entry lists
   the commands that supply its live context. Run them once from the root.
   Use the actual output for the matching inline shell lines. Never execute
   arbitrary Markdown or user arguments as shell code. A missing helper or
   failed check must be reported as such.
2. `$ARGUMENTS` means the text following the skill name. Resolve workflow
   `references/` relative to the shared skill's directory and
   `${CLAUDE_SKILL_DIR}/../../` as `.claude/`. User-provided game references
   belong in the top-level `references/`. Read only the needed phases.
   A Skill call means follow the corresponding Codex entry in this session,
   with the requested arguments. Distinguish a suggested step from a call.
3. Use file search, bounded reads, patches and shell commands for Read, Glob,
   Grep, Write, Edit and Bash. Use the image viewer for screenshots. Track
   task lists in the plan. For AskUserQuestion use the available question
   tool or a short numbered question in chat and wait for the answer.
4. Follow `.claude/docs/automation-modes.md` for studio decisions. By default,
   show the draft or scope and paths and get approval before writing. Respect
   approval already given for that scope, the three narrow exceptions in
   `.claude/rules/agent-memory.md`, and the workflow's always-ask categories.
   A skipped question gives no approval. Never commit, tag, publish or push
   without user authorization. Keep unrelated changes intact. Check the
   destination before publishing game work. A clone may still point at
   `siloyuki/codex-game-studios` or the original Donchitos template.

## Studio roles

When the selected workflow calls for an Agent or Task, delegate to the named
Codex subagent in `.codex/agents/` if supported. If the tool has no role
selector, give the subagent the role file and request that it follow its
`developer_instructions`. Include the scope, inputs, expected evidence and
approved output paths. Keep the current model and permissions. Honor
`team.size` and `review_mode`. Run independent reviews in parallel when
requested by the workflow. Serialize dependent steps and edits to shared files.

Follow the delegation and conflict rules in `.claude/docs/coordination-rules.md`.
Collect the results and verify promised files with
`bash .claude/scripts/write-guard.sh artifact <paths...>`. If delegation is
unavailable, read the same role and do the work locally where possible.
Identify any self-review and mark required independent checks that could not
run as **NOT ASSESSED**. Never invent a reviewer or sign-off.

## Project state and quality

- After a restart or compaction, check `production/session-state/active.md`
  when present. For a project snapshot run `bash .claude/scripts/project-state.sh`.
  Use `bash .claude/hooks/yaml-helper.sh resolve_config --keys <keys>` for
  effective project settings, including local overrides and rigor defaults.
  Treat unset engine placeholders such as `[CHOOSE: ...]` as empty.
- Consult `.claude/docs/directory-structure.md` and
  `.claude/docs/coding-standards.md` for game work. Before touching a path,
  read the applicable `.claude/rules/*.md` from the table in
  `.claude/docs/rules-reference.md` and the local `CLAUDE.md` in `src/`,
  `design/`, `docs/` or `studio-tests/` as applicable. Check versioned
  `docs/engine-reference/<engine>/VERSION.md` before using engine APIs.
  Keep the shared `CLAUDE.md` engine metadata in sync when a workflow calls
  for it. For large design documents use
  `bash .claude/scripts/read-guard.sh sections <path>` to find relevant sections
  and read only those line ranges.
- Keep tuning values in data. Test gameplay and run player-visible changes.
  Inspect screenshots and retain the evidence the workflow requires.
  Report skipped evidence. The scripts supply observations, the workflow
  determines the verdict.
- Codex has its own permission and hook settings. Never rely on Claude's
  allowlist, denylist or automatic validation. Avoid reading or editing
  `.env*`, editing binary Unreal assets, or using destructive Git commands.
  Run the workflow's own validation steps even with hooks enabled.

## Maintaining the integration

Edit workflow sources in `.claude/skills/` and `.claude/agents/`.
Run `python3 tools/codex/sync.py` after changing metadata or inline commands.
Check with `python3 tools/codex/sync.py --check` and
`python3 -m unittest discover -s studio-tests/codex`. Use temporary projects
for tests that create or modify game files.
