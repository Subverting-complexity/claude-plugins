# Build: the 2 independent reviews

Read this at steps 7 and 8 of `skills/build/SKILL.md`. Each review is done by a new sub-agent, with no context from this run. Its job is to find the ways that the change is wrong, and to fix them. Both rounds always run. Nothing is pushed or posted: there is no pull request, no label and no status to set. Skip a round only when the person asked for no review, or when the run committed nothing.

## How to spawn a reviewer

1. Spawn one `synergy:Reviewer` agent, in the foreground, in this checkout. Do not run it in the background, and do not give it its own worktree: it must commit on this branch, and git refuses to check out a branch that another worktree holds.
2. If the harness does not offer plugin agents, spawn a general-purpose agent. Tell it to follow `agents/reviewer.md` in the plugin, and to work in local mode.
3. Change nothing in the working tree while it runs.

If no sub-agent can be spawned at all, review the range yourself by `skills/pr-review/references/local-review.md`, and say in the report that the review was not independent.

## What to give the reviewer

Give it these in the prompt:

- That it is in **local mode**, which its agent file defines: it fixes and commits on this branch, and never pushes, calls `gh` or posts anything.
- That it is adversarial: assume the change has problems until the code shows that it does not. For each rule in the spec, ask what input, state or order of events would make the code give the wrong result. Check the rows at and around each limit. Check what happens when each outside system fails.
- The full path of the repository root. Tell it to run every command from there.
- The commit range: `{start commit}..HEAD`, with the `git log --oneline` output for the range. Get the start commit from `state.md`.
- The full paths of `spec.md`, `plan.md` and `state.md` in the work folder. Tell it that each row in a table that `state.md` names under `Signed-off tables` is approved, and part of the contract. A row marked `derived` is not approved. The plan names the example that each unit must follow.
- The files from the list in `state.md`, which it must not touch, and that it never changes `spec.md`, `plan.md` or `state.md`.
- The test command from `state.md`, and the failures in the report notes in `state.md` that are already failing or a local problem. These do not count against the change. It runs the tests from the tables and the related tests before it commits, not the full suite: step 9 runs the final checks once.
- That it fixes every Blocking finding and Quick fix in the range, and returns each question that only a person can answer, such as an approved row that looks wrong, as a `needs-discussion` finding. It never changes, deletes, skips or loosens an approved row or its test.
- What to return: the verdict (`approved`, `changes-requested` or `needs-discussion`); each finding with its `file:line`, its bucket, what is wrong, and whether it was fixed; the hash of each commit it made; each file it left uncommitted, and whether that file is new; and the result of the tests from the tables.

## Round 1 (step 7)

Spawn the reviewer as above. It reviews the whole range.

## Round 2 (step 8)

Spawn a second, new reviewer as above, after round 1 has finished.

- It reviews the whole range again, including the fix commits from round 1.
- Do not give it the findings from round 1. It must find problems on its own.
- Round 2 is the last round. Do not start a round 3.

## After each round

- If the reviewer left changes uncommitted because a test failed after a fix, try once to fix the cause, by **When something fails** in `templates/coding-method.md`. If the test still fails, discard only the reviewer's uncommitted changes: `git restore -- {path}` for a changed file, and `git clean -fd -- {path}` for a new file. Report that finding as open.
- Add the verdict, each open finding and each question to the report notes in `state.md`. Step 10 asks each question as a plain question.
- If a finding says that an approved row looks wrong, do not change the row or its test. Add it to the report notes.

## What goes into the report

For each round, 2-3 lines: the verdict, what was fixed and committed, and each open finding with its `file:line` and why it is open. If a test failed after the reviewer's fixes, say so first.
