# Run Synergy in Codex

These instructions apply when Codex is the client. Read the same skill and project files that the workflow names. Use Codex tools and permissions for the actions below. Use one Git worktree per concurrent story.

## Skills, paths and preflight

- A `/synergy:<name>` reference means open `skills/<name>/SKILL.md` in this installed plugin and follow it with the stated arguments. The request supplies the arguments even if the skill uses Claude's placeholder syntax. Apply the usual invocation, scope and confirmation rules of the named skill.
- Run shell examples in Bash. On Windows use Git Bash. Find the installed plugin root and Bash executable in the session-start notice, or locate the plugin from the current skill file. Set `CLAUDE_PLUGIN_ROOT` to that absolute plugin path in each Bash invocation that uses it. For `wf` commands, also export `CLAUDE_PLUGIN_DATA` from the plugin data path in the notice so the shared launcher uses Codex's persistent data directory. Keep the working directory in the target repository, including when running an absolute path to a plugin script.
- Claude Code evaluates fenced `!` blocks and inline `!` commands for configuration and preflight. In Codex, run these commands where the skill puts them and read their output before continuing. Follow the skill's missing-configuration, failed-preflight and cached-preflight branches.
- Use Codex's structured question tool for `AskUserQuestion` when available, with the choices and recommendation the skill specifies. In an interactive session where the tool is unavailable, present the same choices in chat and wait for the user's answer. In an unattended run, take the skill's unattended branch.
- Read the repository's `AGENTS.md` if present. For a Synergy project in an existing repository, also read its `CLAUDE.md` if present, applying its project rules and these Codex instructions for Claude-specific tooling. Read `ClaudeProject.md` and the review configuration where the skill requires them.

## Subagents

- Start every independent reviewer without a fork of the builder's conversation or a previous reviewer's findings. Send each fresh subagent the relevant shared role in `references/builder-role.md` or `references/reviewer-role.md`, this runtime guide, the installed plugin root, explicit checkout path, task, mode and exact scope. Use the available Codex worker for a build or a fixing review. For a read-only review, ask for an independent verdict with read-only instructions, use a read-only agent profile where available, and keep the verdict, labels and writes with the parent as the workflow specifies. Let subagents inherit the session model and effort.
- A request for Claude's worktree isolation means give the Codex subagent its own Git worktree and branch using normal Git worktree commands, with the start ref and branch specified by the workflow. Verify the actual checkout before edits. For a read-only PR review started by another workflow, create a separate detached worktree at the head SHA recorded by the parent. Send every reviewer command there. Verify that any checkout still matches the recorded SHA before reviewing and return a failure to the parent if the PR head moved. Remove the temporary worktree when the review is done and it is clean. This also applies to an inline fallback. For a local review that must commit on the current branch, run the subagent sequentially in the caller's worktree. Keep the workflow's existing integration, review and cleanup steps.
- When a permission step or a subagent capability is unavailable, follow the skill's documented failure path. Apply the shared CI, review and opt-in merge gates. Claude tool lists and permission decisions do not grant Codex permissions.

## Workflow state and longer runs

- The `wf` CLI uses the Codex root session ID or thread ID when available, with the same claims and release protocol as Claude Code. If neither ID is present on a client that will claim work, establish a unique `WF_SESSION_ID` for the run before its first claim, and pass it unchanged to its claim-owning commands. Keep concurrent runs in separate worktrees.
- Codex runs `spec`, `verify-feature`, `build`, `execute` and `bulk-execute` using the ordinary shared workflow gates. For `orchestrate`, follow the Codex entry condition in that skill. Rate-plan values from Claude are specific to Claude.
