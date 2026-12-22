# Bulk Execute — Phase 1 (plan and claim the set)

Read this at Phase 1. `wf plan-set` chooses the set, splits it into groups, orders it and claims it. Which stories fit, which waits on which, which pull request each goes in and what order and waves to build them in are decided there, so none of it is judged here.

## What `plan-set` decides

- **Named stories have no budget.** Every story passed with `--issue` that this run can build is in the set, with its prerequisites, whatever their `Effort` adds up to. The result has `budget` `null`.
- **A set the run chooses fills a budget.** With `--parent` or the open pool, stories are taken in priority order, linked or not, while the `Effort` of the set stays within 7 (Low 1, Medium 2, High 6). `--within-budget` holds named stories to it too.
- **A story comes with its whole prerequisite chain or not at all.**
- **Priority sets the order, not the limit.** A set may hold stories of any `Priority`. Urgent stories are taken first, and a lower-priority story joins only when it still fits the budget.
- **Groups.** The set is cut on the mode boundary into at most `--max-groups` groups, each one branch and one pull request, and a group holding a prerequisite comes first. One mode is always one group. In an open pool a story that joins a started group goes before one that would start a second.
- **A dependency never excludes a story on its own.** A story waiting on another story in the set goes in a later wave or group. A story's open prerequisites join the set even when nobody named them, as long as this run can build them, and `--mode` or `--max-effort` never hold one back. A `Parked` prerequisite joins only when a person named the story that waits on it.
- **Only a blocker nobody here may build excludes a story**: one owned by a person, assigned or claimed elsewhere, already closed by an open pull request, `Parked` when nobody named the story that waits on it, open in another repository, waiting on such an issue itself, in a dependency cycle, or with edges that could not be read. Each exclusion carries its reason.
- **A `Blocked` story whose blockers have all closed is ready.** It is listed in `released` and planned in the same round; `--claim` writes its stage and comment.
- **Waves.** Each group's `waves[0]` is built first. The stories in one wave do not depend on each other, so Phase 4 may build them in parallel.
- **Priority.** A story inherits the priority of the most urgent story waiting on it, so an open pool leads with whatever finishes the most urgent work soonest.

## Plan

Exactly one form applies. Named stories and `--parent` together is a usage error: stop and say so.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" plan-set --mode {mode} --max-groups {1|2} --issue 41 --issue 43
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" plan-set --mode {mode} --max-groups {1|2} --parent {N}
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" plan-set --mode {mode} --max-groups {1|2}
```

With named stories or `--parent`, nothing is left to judge: add `--claim` to that first call and go to **Read the claim**. Add `--within-budget` only when this run was given it. A named story that breaks a rule is in `excluded` with the rule: report it.

With neither, run it once without `--claim` and read the result:

- **`no-candidates`** — nothing can be built. Report each `excluded` story by number, title and reason, and stop.
- **`ok`** — `stories` group by group in build order, each with `group`, `wave`, `weight`, `blocked_by`, `unblocks`, `why` and a truncated body; `groups`, each with its `mode`, `lead`, `stories` and `waves`; `weight`, the total effort, and `budget`, its limit; and `excluded`.
  - A story too underspecified to build without guessing is left out now, before anything is claimed.
  - When the `TYPESAFE_API_KEY` environment variable is set and the plan holds three or more stories, read `skills/jev/SKILL.md` and run its `readiness` check with `--issue` once for each story. Keep a story it answers `ready` at `high`, and judge the others yourself. `unavailable` means judge every story yourself as above.
  - Claim with `--issue` once for every story kept, and `--within-budget`, so the claim takes exactly the plan you read.

## Read the claim

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" plan-set --mode {mode} --max-groups {1|2} --issue {n} --issue {n} [--within-budget] --claim
```

- **`ok`** — every story in `stories` holds its claim ref, is assigned and is `In Progress`, and `.claude/bulk-set.json` records the set with its groups and waves. `dropped` lists stories claimed away, blocked, already resolved or not assignable to the signed-in account, and every story that waited on one of them; a story that could not be assigned has had its claim released, because another session takes an unassigned claim for abandoned after 4 hours; report each by number, title and reason. A story whose `stage_set` is false is retried once with `wf stage-set {number} --stage stage-in-progress`; if it still fails, it is listed as outstanding in the final report ("Stage update failed: {stage_message}").
- **`all-blocked`** — nothing is held. Report `dropped` and stop.
- **`error`** — a claim ref could not be written, which is an environment problem rather than a rival. Every claim already taken was released. Stop and name the problem.

One story claimed is a correct outcome: say so and run the rest of the workflow for it.

**Set each claimed story's area** before the build starts. Run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" area-set` with `--issue` once per claimed story. `ok` means every story carries its 1 `area:` label, or the project has no Areas table. On `choose` (exit 25), for each issue in `choose` take the row in `rows` that best covers it and run `area-set --issue {n} --area "{name}"`. Name each story's area in the final report.

## Recording progress

Never edit `.claude/bulk-set.json` by hand. `wf bulk-mark --group {G} --branch {branch}` records a group's branch in Phase 2, and `wf bulk-mark --group {G} --built {number}` records each story once its commit is on the branch. Phase 7 closes only the stories of the group that `built` marks.

## Dropping a story

Called when two stories in the plan conflict, when a group held to a budget will not fit, when a gate stays red, or from the escape hatches:

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" drop-story --issue {number} --reason "{why, in a few words}"
```

It releases the claim, unassigns, comments the reason on the issue, sets the `Stage` back to `Backlog` (or `Blocked` when the story still waits on an open issue), updates `.claude/bulk-set.json`, and does the same for every unbuilt story that waits on it. Report `dropped` by number, title and reason.

It refuses a story already built. Finish that story, or reset its commits off the branch, before dropping it: a story returned to the backlog with its code in someone's pull request is worse than either outcome.

`wf drop-group --group {G} --reason "{why}"` does the same for every story in a group, and refuses a group with anything built. The group keeps its number, empty.
