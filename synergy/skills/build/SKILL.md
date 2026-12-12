---
name: build
description: 'Build a task or story locally from a signed-off spec: spec first, failing tests, code, 2 fresh reviews. Local commits only. Trigger on "build this" or "implement this".'
depends-on:
  - spec
  - spec-driven
arguments:
  - name: mode
    description: 'Execution mode: build (default), audit (codebase audit, no code changes)'
---

# Build

Build one story or task, from a signed-off spec to tested, reviewed code in local commits. This is the manual route: the person takes part in the spec, its interview and its sign-off, and the run ends at commits on a local branch. Nothing is pushed, no pull request is opened, and nothing is merged.

The agent route is `/synergy:execute`. It takes a GitHub issue through to a reviewed, merged pull request with no person in the loop. Use it for story work in a Synergy project when the person does not want to take part.

## Output standard

Everything a person reads, such as questions, findings and the report, follows `skills/_shared/wording-standard.md` for how it reads, `skills/user-facing-communication/SKILL.md` for what it contains and in what order (outcome and current state first, then anything outstanding, failing or assumed, every work item named as well as numbered, no investigation history), and `skills/_shared/banned-patterns.md` for what must never appear. Every reply, not only the last one.

## Project context (auto-loaded)

**Branch:** !`git branch --show-current 2>/dev/null || echo "(not a git repo or detached HEAD)"`

```!
if [ -f CLAUDE.md ]; then
  echo "=== CLAUDE.md ==="
  head -50 CLAUDE.md
  lines=$(wc -l < CLAUDE.md)
  if [ "$lines" -gt 50 ]; then
    echo ""
    echo "... ($lines total lines — read the full file for complete rules)"
  fi
else
  echo "No CLAUDE.md found"
fi

# Ecosystem tools onboarding nudge (informational — never blocks). Speak up only
# inside a real project (a git repo) that has neither opted in (.claude/ecosystem.md)
# nor out (.claude/ecosystem-declined). Declining once writes the marker.
if [ -e .git ] && [ ! -f .claude/ecosystem.md ] && [ ! -f .claude/ecosystem-declined ]; then
  echo "ECOSYSTEM_TIP: companion tools (Graphify/RTK/etc.) not set up — optional"
fi
```

If the block above printed an `ECOSYSTEM_TIP` line, follow `references/ecosystem-tip.md`; it is informational and never blocks the run. If it printed none, say nothing about ecosystem tools.

## Mode selection

The default mode is `build`. Only when `$ARGUMENTS.mode` is `audit`, follow `references/audit-mode.md` instead of the steps below, then do the **Exit cleanup**.

## Files that you read and follow

| Step | Read and follow |
|---|---|
| 1 | `skills/spec/SKILL.md`, when there is no signed-off spec or no final plan |
| 3-5 | `skills/spec-driven/SKILL.md`, job 2, and `skills/_shared/rule-examples.md` |
| 6 | `templates/coding-method.md`, which follows `skills/_shared/codebase-patterns.md` |
| 7, 8 | `references/independent-review.md` |
| Any | `references/when-things-go-wrong.md`, when a step is blocked or fails |

## Rules for the whole run

- **The repository root.** Run every command from the root of the repository. The work folder is relative to that root.
- **No new questions.** After step 1, ask the person only the assignee question at step 2, when an approved row cannot be met, or when the code shows a new question that changes the code.
- **The work folder** is `.claude/work/{slug}/`, made by the `spec` skill. Git ignores it, so its files never reach a commit. This skill reads `spec.md`, `plan.md`, `questions.md` and the sign-off record in `state.md`. It writes these:
  - in `state.md`: the files that were already changed at the start, the branch, the start commit, the test command for the tests from the tables, the last step finished as `Build step finished: {N}`, and under **Report notes** each item that the report must give;
  - `report.md`: the final report.
- **Save progress.** Update the last step finished in `state.md` at the end of every step.
- **Local commits only.** Commit on a local branch. Never push.
- **Commit messages.** Follow the commit convention in `CLAUDE.md` when it states one. Otherwise say what was built and why.
- **Files never to stage.** `.env` files, credentials, secrets, generated files that git should ignore, and each local settings file that `CLAUDE.md` names.
- **No paid or live external calls.** Never call a paid data API or a live service with real credentials, also not to test a change. Follow `CLAUDE.md` where it says how to diagnose such a call.
- **No database changes.** Add a migration when the plan needs one, with the project's own tool. Never apply it to a database.
- **The contract.** Never change, delete, skip or loosen an approved row or its test to make a test pass. Only the person changes an approved row. See `skills/_shared/rule-examples.md`.
- **One task in a run.** Do not start a second task after the first. If the run gets too long, finish the current step, commit, record the last step in `state.md`, and tell the person to resume in a new session.

## Resume

If the person asks to resume, or a `.claude/work/*/state.md` shows a build that is not finished (`Build step finished` below 10), read that `state.md`. Read `spec.md` and `plan.md` again. The work folder is only in the checkout that made it. Switch to the branch in `state.md`. Then continue from the step after the last one finished. If `state.md` shows a spec that is not finished, step 1 resumes it. If more than one run is not finished, ask which one to resume.

## Step 1: The spec

Go to the root of the repository: `git rev-parse --show-toplevel`.

If the person names a work folder or a slug, use `.claude/work/{slug}/`.

If a signed-off `spec.md` and a final `plan.md` exist in the work folder, continue. If not, read and follow `skills/spec/SKILL.md`, then continue with the work folder that it made. The input can be a task, a story, a spec or an issue number: the `spec` skill reads each of them. Both checks read `state.md`:

- `spec.md` is signed off when `state.md` shows `Spec signed off: yes`.
- `plan.md` is a final pass when `state.md` shows `Spec step finished: 9`, and does not show `Spec mode: quick`. For a quick-mode spec, resume the `spec` skill as its **Resume** section says.

Judge the acceptance criteria by `skills/_shared/judging-acceptance-criteria.md`. The `spec` skill did this at its step 4, so read its derived criteria in `questions.md`, and do not ask again.

If the person stops the `spec` skill before its sign-off is complete, stop too. No code has changed yet, so do not do the Exit cleanup.

## Step 2: Start

1. Do **Start clean** in `templates/worktree-hygiene-local.md`: run `git status --porcelain`, and record each file that is already changed in `state.md`. These are the person's changes. Do not touch them, and do not commit them.
2. If the current branch is the default branch, switch to a local feature branch. Create it if it does not exist, with no upstream: `git switch -c {branch} --no-track`. A branch that tracks the default branch can push straight to it. Record the branch in `state.md`.
   - In Synergy mode (`state.md` shows `Mode: synergy`) with a GitHub issue in `state.md`, use the **Branch Convention** in `ClaudeProject.md`, with that issue number.
   - Otherwise, with a GitHub issue in `state.md`: `feature/{issue number}-{slug}`. With no issue, in either mode: `feature/{slug}`.
3. Record the start commit in `state.md`: `git rev-parse HEAD`.
4. In Synergy mode with an issue, `execute`, `bulk-execute` and `orchestrate` can pick the same issue while it is unassigned and in `Backlog`. Ask the person once whether to assign it to them, so no agent takes it: `gh issue edit {number} --repo {owner}/{repo} --add-assignee @me`. If they say no, say in the report that an agent can still pick it.

## Step 3: Create stubs

Run job 2 of `spec-driven`, step 6, before its tests. Create each new class, function or method in the plan's **Stubs** section, with its final name and signature, and no logic.

## Step 4: Write the tests

Run job 2 of `spec-driven`, steps 1, 3, 4 and 5. Its step 2 is done: the coverage list is signed off. Write each approved table as tests, at the level and in the place that the plan's **Test plan** section names. Record the command that runs these tests in `state.md`.

On a resume, check first whether the tests for these rows are already committed. Write only the ones that are missing.

## Step 5: Run the tests before the build

Run job 2 of `spec-driven`, step 7. Each `(new)` row must fail at the rule, not at compile or import. For each problem, do this:

- **A `(new)` row passes against a stub:** the test does not check the rule. Fix the test.
- **A `(new)` row fails for the wrong reason,** such as a compile error, an import error or a missing method: fix the setup or the stub, not the row.
- **A row with no `(new)` mark fails:** the spec is wrong about today's behaviour, or the code has a bug. Do not change the row. Add it to the report notes, and continue with the other rows. If the build depends on that row, stop and ask the person.
- **A `(new)` row passes with no stub in its path:** the behaviour may already exist. Add it to the report notes, and continue.

Commit the stubs and the tests, with a message such as `test: add tests for {slug}`.

## Step 6: Build

Write the code by `plan.md` and `templates/coding-method.md` until every test from the tables passes. Follow the closest existing example that the plan names for each unit.

Run only the tests from the tables and the tests related to the change while you work, with the test runner's own filter. Commit in small steps. Each commit leaves the code in a working state. Stage only the files that you changed, by name.

## Step 7: Review 1

Follow `references/independent-review.md`, round 1.

## Step 8: Review 2

Follow `references/independent-review.md`, round 2. Round 2 always runs, also when round 1 found nothing.

## Step 9: Final checks

Do these once, after both reviews:

1. **The quality gate.** In Synergy mode, run the command under **Quality Gate** in `ClaudeProject.md`, as written. In generic mode, run the check command that `CLAUDE.md` names, when it names one.
2. **When no gate is named,** check the changed code:
   - Find the files that changed in `{start commit}..HEAD`.
   - Compile or type-check each project that holds a changed file, and each project that references it, because a changed signature can break it.
   - Run each check that `CLAUDE.md` names for the kind of file that changed, such as a code generator or a check for duplicate routes.
   - Run the project's linter on the changed files, when it can run on single files.
3. **Run all the tests from the tables** once more.

When no gate is named, this step does not run the full test suite, by design.

Sort each failure:

- **Caused by the change:** fix it, run the failed tests again, and commit the fix.
- **Already failing:** the failure is in code that this run did not change. Do not fix it. Add it to the report notes.
- **A local problem:** the test needs something this machine does not have, such as Docker, a database, a service, a credential or a setting. Do not fix it, and do not change the test. Add it to the report notes.

If you cannot tell which of the 3 it is, record it as unclear.

## Step 10: Clean up, then report

1. Do the **Exit cleanup** below first, because it can make a commit.
2. Write the report, save it as `.claude/work/{slug}/report.md`, and give it as your reply.
3. Write `Build step finished: 10` in `state.md`.

Start the report with what was built and its exact state: "Local commits on branch `{branch}`, reviewed twice. Nothing is pushed." Then give only the parts that carry information:

- What was built, in plain language.
- The results of the 2 reviews: what each one fixed, and each finding that is still open, with its `file:line` and why it is open.
- The questions from the reviews, each as a plain question to the person.
- Each compile error and each test that still fails, with its class: already failing, a local problem and what the machine lacks, or unclear. If none fail, say which checks passed.
- Each row from step 5 that failed or passed when it should not.
- Each row that is not tested locally. Only when there is one, write its numbered manual test steps by `skills/acceptance-criteria/SKILL.md`.
- Each `derived` row that you added, and any assumption that you made.
- Work that remains, such as the stories under **Other stories** in `questions.md`.
- The next step, in 1 line: write a pull request description with `/synergy:pr-body`, which reads this work folder, and open the pull request by `skills/pr-body/references/open-pr.md` when the person asks.

Leave out the commands that you ran and the problems that you found and fixed.

## Exit cleanup

Do this at the end of every run that reached step 2: success, blocked, too large, audit or error. Run it after any commit.

Do **End clean** in `templates/worktree-hygiene-local.md`. `git status --porcelain` must end empty, or show only the files that `state.md` lists as changed at the start. For each other changed file:

- commit it, if it is part of the work;
- commit formatting changes to files outside the work as a separate `chore:` commit;
- discard it, if it is noise from this run: `git restore -- {path}`, or `git clean -fd -- {path}` for a new file.

Never use `git stash`. Never touch the files that `state.md` lists. Then update the last step finished in `state.md`.
