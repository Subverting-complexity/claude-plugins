# Execute and bulk-execute — shared rules

`execute` and `bulk-execute` both read this once, at the start of every run. It holds what the two workflows do identically. Where a `SKILL.md` gives its own value (a budget, a timeout, a threshold, an extra file), that value wins. Bare `wf` means `bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh"`, never a system CLI to look for.

## Autonomy

Every phase flows into the next without pausing for user input, except at a stop the skill names. Opening the pull request is not a stopping point: Phases 8 to 10 need no permission, no confirmation and no green CI, so keep going in the same turn. A run that reports its new PR and offers to review and merge it if asked has stopped half way, however finished it sounds.

## Invocation flags, preflight cache and API quota

`--no-merge` and `--bypass-ci` are read in Phase 10, long after they are parsed, so `wf run-init` records them on disk now, in the same call that resets what a hard-killed prior run left behind, sweeps stray claim markers, and reports whether preflight is still cached and what the GitHub API quota looks like — one command in place of the hand-written shell this used to be. Run it exactly once, here:

```
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" run-init \
  --no-merge      # only when --no-merge was passed \
  --bypass-ci     # only when --bypass-ci was passed \
  --unattended    # only when nobody is present to answer \
  --bulk          # bulk-execute only, also clears .claude/bulk-set.json
```

**Unattended** means nobody will answer a question: this run was spawned as an agent (the `synergy:Builder`), runs in a scheduled routine or a non-interactive `claude -p`, or the user asked for it to run without questions. Every step that would ask a person checks `.claude/unattended.flag` and takes its unattended branch instead.

**Run it exactly once, here.** Re-running it after a compaction would wipe the `gate-failed.flag` Phase 5 wrote, the `self-review.flag` Phase 8 wrote and the set Phase 1 recorded, and would drop `no-merge.flag` if the arguments are gone from context. Later phases only read these files and the `run-init` result.

**If this call is blocked.** `synergy/agents/builder.md` already carries the Bash allow pattern this needs (`Bash(bash *wf.sh*)`) and `docs/rationale/builder-tools-rationale.md` records why. A spawned `synergy:Builder` running under that allowlist should never see a permission prompt here. A configuration that still denies it — a host-side classifier judging command *content* rather than matching the allow patterns — is outside what a tool allowlist can fix from inside the agent; grant the pattern explicitly rather than trying to word the command around it.

## Preflight and project configuration

The skill's auto-loaded configuration block has already run.

1. If it printed "ClaudeProject.md NOT FOUND", stop with exactly one message, "ClaudeProject.md not found — run /synergy:setup.", and do not chain into preflight for the same cause.
2. Read `preflight_cached` from the `run-init` result above. `true` means a clean or warning-only preflight already passed within the last four hours and `ClaudeProject.md` has not changed since, so skip straight to step 3. Otherwise invoke `/synergy:preflight`. Unattended, a critical finding is a stop: report it verbatim and exit. With a user present, on "Configure now", wait for setup and ask the user to re-run the command, because the loaded configuration is stale; on "Continue anyway" or "Don't remind me", proceed.
3. The projection must contain both `## Identity` and `## Quality Gate`. If either is missing, stop with "ClaudeProject.md is missing required section: {name} — run /synergy:setup."
4. Read `CLAUDE.md` for project rules and build principles.
5. Settle any merge that landed after an earlier run ended: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" settle-merged`. A queued auto-merge or a person merging an approved PR leaves its issues out of Done and its release notes unwritten, and nothing else comes back for them. It runs `post-merge` on each such PR, reading the notes the earlier run posted on it. An issue at Done with no notes counts as unsettled too, because the board sync sets Done without them. When a `partial` result lists `needs_notes`, then for each entry (a PR merged with no notes comment, such as one opened or merged outside synergy), write the notes now: follow **When another skill calls this** in `skills/release-notes/SKILL.md` for each listed issue, treating the PR's merged diff as the change, write them to `.claude/release-notes.json`, post them as `skills/release-notes/references/on-the-pr.md` says, and run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" post-merge --pr {pr} --notes .claude/release-notes.json`, then delete the file. Only when it lists `needs_targets`, read `skills/release-notes/references/release-targets.md` and follow its last section. Report anything still failing by PR and issue number and title; it does not stop this run.

The projection drops sections needed only later. When a later phase resolves the org issue fields, `Stage` included, read `## Issue Types & Fields` straight from `ClaudeProject.md`.

Read `quota.remaining` from the `run-init` result above, and again before Phase 7 — `gh api rate_limit --jq '.rate.remaining'` directly, keeping the result in context only; never `run-init` again, which would reset the flag files this section exists to protect. Below **100**, pause: commit and push current work, hand every claimed issue to a person (`wf block --issue {number} --body-file {file} --non-code human`, the comment noting the pause), run **Exit cleanup**, and exit. The next session resumes from the pushed branch. **Once the PR is open (Phase 8 onward)**, leave the stages at `In Review` and note the pause on the PR instead, so the stages and the PR's review state agree. Never retry rate-limited requests in a loop.

## Session budget

- **Commit early, push periodically**, so an unexpected end leaves recoverable work on the branch.
- **One run, one session.** Do not pick more work after finishing.
- **Wrap up, don't run out.** Deep into a session, get to a committable state; a PR with remaining-work notes beats an abandoned session.
- **Leave room for the review.** Phases 8 and 9 hand the diff to a separate context, so here they cost the review reference, the findings returned and the fixes applied, plus the whole pr-review hot path inline if no agent can be spawned. The rework loop stops once the budget is nearly spent.
- **Record the start time** (`date +%s`) and check the elapsed time against the skill's timeout before each phase.

## Fix in scope, file out of scope

One rule governs every problem a run finds, from the first line of the build to the last review round:

- **In the PR's own diff, or in any story it closes** — fix it here, on this branch, before the PR merges. Never file it: a defect in work this run is building is this run's work to finish.
- **Anywhere else** — a pre-existing bug in untouched code, a problem noticed in passing, work belonging to a story this run does not close — file it with `/synergy:report-issue` and carry on. Fixing it inline widens the diff the reviewer has to judge.

Two exceptions stay filed: a finding only a person can settle (an ambiguous requirement, an architectural choice with several defensible answers), filed as the question with `Ownership` `Human`, so it sits at `Non-code`, and the PR left open on that verdict; and scope deliberately deferred or dropped, which is backlog work rather than a review finding.

## Exit cleanup

Every exit path (finish, block, failure, timeout, rate-limit pause) ends with `skills/execute/references/exit-cleanup.md` as the final step, after any commit or push. It is the only specification of the procedure: read it rather than improvising the steps.

## Phase 3 — Planning aids

Write the plan to `.claude/plan.md` so it survives compaction, as a checklist of files with a `[ ]` box each, and mark each `[x]` as Phase 4 completes it. After a compaction, re-read it and confirm what actually changed with `git status` and `git log --oneline`. Where requirements have gaps, make reasonable assumptions and note them in the plan.

**Ecosystem tools.** Before reading files blind, check whether `.claude/ecosystem.md` exists. If it does, the project opted into the tools it lists, so use them first: **Graphify** (`graphify . --update`, then `graphify query "..."` or `graphify explain X` rather than blind file search for structure questions) and **Fallow** for TS/JS (existing exports and duplication, so the plan reuses what is there). If it does not exist, skip this silently and never nag. A listed tool missing from `PATH` is one line of note, not a blocker.

## One sub-agent per story

Each story is built by its own `synergy:Builder` agent, which does Phases 4 to 6 for that story and nothing else. This session picks, plans, pushes, opens the PR, has it reviewed, applies the fixes and merges.

- **Same model and reasoning effort as this session.** This holds for every agent the run starts: Builder, Reviewer or any other. Pass neither `model` nor `effort` when you start one, so it takes both from this session. Never choose another model or effort to save cost or time.
- **How it runs.** Start it in the foreground (`run_in_background: false`) in this checkout, with no `isolation`, and edit nothing while it runs. Only a parallel batch in `bulk-execute` uses worktrees.
- **What to give it.** The issue's number, title, body and acceptance criteria; its part of `.claude/plan.md`; the branch, already checked out; the absolute paths of this file and `templates/coding-method.md`; the checks to run; the commit message form; and the time left before the timeout, at which it commits what works and stops. Ask it to report what it built, each check's result with the last error output of a red one, the coverage list and each example row it marked `derived` or `assumed`, and any problem it saw outside the story.
- **When it returns,** check `git log` and `git status` rather than the report alone. If the story is not finished and committed, and time remains, start one more Builder with what is left. If that one also fails, finish the story here. A check that stays red is the red check of Phase 5: do not start a second Builder for it.
- **Build it in this session only when** no agent can be started, or this run is itself an agent started to run `execute` on one story, and so is already that story's sub-agent. In the first case say so in the final report.

## Phase 4 — Build

In the story's sub-agent, implement by `templates/coding-method.md`, code and tests together, following the build principles in `CLAUDE.md`. Do not pause for confirmation: the issue requirements and the Phase 3 plan are the approved specification.

## Phase 5 — Verify

Run the quality gate command from `ClaudeProject.md`. On a failure, read the error output, fix the failing check and re-run, up to 3 retries. Near the token budget or the timeout, stop after 2.

Run the command as written. Do not add a full suite or a whole-repository lint beside it: a scoped gate relies on remote CI to check the rest.

When retries are exhausted and the gate is still red, read `references/gate-failure.md` and follow it — the cause is likely outside the story's scope.

## Phase 6 — Commit

Stage only relevant files, never `.env`, credentials or generated files that should be gitignored. Write a message saying what was built and why. The quality gate hook runs on commit. Keep each commit leaving the codebase in a working state.

## Phases 7 to 10 — Finish, review, rework, merge

**Do not review your own diff anywhere in the run.** Only when you want the full reasoning and the one exception, read `references/no-self-review.md`.

The moment the PR exists, read `skills/execute/references/review-and-merge.md` and follow it to the end of the run, in the same turn. The review is unconditional. Merging is opt-in through `Auto-Merge on Approval` in `review.config.md`, off by default; a project that has not opted in ends at an approved PR waiting for a person, which is a complete run. The conditions that stop a merge decide only whether an already-reviewed PR merges, never whether it is reviewed.
