---
name: verify-feature
description: 'Report on a branch or PR before merging: a summary, a verdict, and each concern as a short suggestion to the author. Changes nothing; any host. Trigger on "verify this feature" or "is this branch ready".'
arguments:
  - name: target
    description: 'Optional pull request number or branch name. Defaults to the current branch against its base.'
allowed-tools:
  - Read
  - Glob
  - Grep
  - Bash(git diff *)
  - Bash(git log *)
  - Bash(git status *)
  - Bash(git show *)
  - Bash(git branch *)
  - Bash(git fetch *)
  - Bash(git symbolic-ref *)
  - Bash(git remote *)
  - Bash(git rev-parse *)
  - Bash(graphify *)
  - Bash(gh pr view *)
  - Bash(gh pr diff *)
  - Bash(gh issue view *)
  - Bash(cat *)
  - Bash(ls *)
  - Bash(find *)
  - Bash(grep *)
  - Bash(rg *)
  - Bash(bash *wf.sh jev *)
---

# Verify Feature

Read one feature, on a branch or in a pull request, and write the review a colleague would leave before it merges. **Change nothing**: no edits, commits, pushes, comments, labels or filed issues. The reader decides what happens next.

**The report stays in this conversation.** Never post it to a pull request, issue or work item on any platform, and never write it to a file unless asked. Do not remark on where the repository is hosted.

The automated loop that fixes, labels and merges is `/synergy:pr-review`, not this.

Read `CLAUDE.md` for project rules if it exists.

## Output standard

Follow `skills/_shared/wording-standard.md` for how it reads, `skills/user-facing-communication/SKILL.md` for what it contains and in what order (outcome and current state first, then anything outstanding, blocked or assumed, every work item named as well as numbered, no investigation history), and `skills/_shared/banned-patterns.md` for what must never appear. The comments under Concerns and Nitpicks are the exception: they are written to the author, and Step 4 decides how they read.

## Step 1 — Scope

**The change.** Set `head`, the ref under review, and `base_branch`, the branch it merges into:

- **A pull request number.** Run `gh pr view <n> --json title,body,baseRefName,headRefName,files` and `gh pr diff <n>`. Set `base_branch` to its `baseRefName`, and fetch its head so its files can be read: `git fetch --quiet origin pull/<n>/head`, then `head=$(git rev-parse FETCH_HEAD)`. On a repository not hosted on GitHub, review the branch the pull request comes from as a named branch, using `git` alone, never that platform's tools.
- **A named branch.** Set `target_branch` to its name.
- **No target.** Review the current branch. If `git status --porcelain` shows uncommitted changes, say once that the review does not include them.

Then compare against the remote base, so a stale local branch does not change the diff:

```sh
if [ -z "$base_branch" ]; then
  base_branch=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null)
  base_branch=${base_branch#origin/}
  base_branch=${base_branch:-main}
fi
if git remote get-url origin >/dev/null 2>&1; then
  git fetch --quiet origin "$base_branch"; base="origin/$base_branch"
else
  base="$base_branch"
fi
if [ -z "$head" ]; then
  head=HEAD
  if [ -n "$target_branch" ]; then
    head="$target_branch"
    if git remote get-url origin >/dev/null 2>&1 && git fetch --quiet origin "$target_branch" 2>/dev/null; then
      head="origin/$target_branch"
    fi
  fi
fi
git log "$base".."$head" --oneline
git diff "$base"..."$head" --name-status
```

Use `$head` for every later read. When it is not the checked-out `HEAD`, read files with `git show "$head":<path>`, never from the working tree.

**What it is for.** If a story or issue is linked (`Closes`, `Fixes` or `Resolves #N` in the pull request body, or named by the person), read it with `gh issue view` and take its deliverable, acceptance criteria and boundaries as the baseline. Judge the criteria first, by `skills/_shared/judging-acceptance-criteria.md`, and verify against the full set. A criterion that would be a guess becomes a question for the author, such as "What should happen when the upload fails? The story does not say." Otherwise infer the purpose from the commits and files and say it first: "This branch appears to add X. Verifying against that; correct me if not."

## Step 2 — Read the change in its system

Follow section 1 of `skills/_shared/review-checklist.md`. Read beyond the diff: the whole function or class around each change, the code that feeds it and uses it, the other parts of the system that handle the same data, and the project documentation the change touches. Most problems sit where the diff meets code it does not show.

## Step 3 — Look for concerns

Work through section 2 of `skills/_shared/review-checklist.md`. Give most weight to what decides whether the code holds up over time: is it robust when a dependency fails, modular, free of duplication, and does it follow the patterns of the surrounding code? You cannot run the formatter, so report only deviations you can see. A deviation from a rule the repository states or enforces is a concern. A lone departure from the neighbours, or a whitespace-only one, is a nitpick.

Report only what would change the outcome if the author acted on it. Leave out matters of taste. A small, objective blemish not worth a comment goes under Nitpicks.

Then check every concern and nitpick again by section 3 of the checklist, before you write any of them. The person may post these comments as they stand, so a wrong one costs the author's time and the person's credibility.

## Step 4 — Write each concern as a comment

Each concern and each nitpick is a comment the person may post, as it stands, on the author's change. Write it as one teammate's suggestion to another: plain and sure, neither an order nor a question. The author wrote the code and knows the codebase, so do not explain their own files, classes or settings to them.

1. **Lead with the finding or the fix.** State what you confirmed as a fact. Give the fix as "I'd ..." ("I'd catch `TwilioException` here"). Name the exact parameter, method, field or setting in backticks.
2. **Give one reason at most**, as a short clause ("so one bad number does not stop the batch"). Leave it out when the author can see it from the line. Point to an issue that explains it rather than retelling it.
3. **Keep a real condition, drop the hedges.** "If we don't want the job, I'd ..." stays. Do not stack "looks like", "might" and "if" in one comment.
4. **Ask only when the answer decides the fix** and you cannot know it: the author's intent, or a finding the code cannot confirm (section 3 of the checklist). Ask it in one plain sentence: "How will the SMS key get into Production?"
5. **Start a nitpick with "Nit:"**, in one line.

Most comments are one or two sentences. Casual phrasing is fine. The plain-English style rules for replies (`skills/user-facing-communication/SKILL.md`) do not apply to these comments. Leave out how the code came to be, the files the fix edits, how large the fix is, pasted code, and severity or category labels.

Prefer:

> If we don't want the job, I'd remove this command and `Export Frequency (minutes)` too, with a `RecurringJob.RemoveIfExists` at start-up so no stored job is left behind (see #12).

Over:

> Should the open question in the description also cover `Export Frequency (minutes)`? Only `Process Scheduled Exports` reads it. So in an environment that doesn't already store that job, the list still shows "Every N min" but nothing sends, and after this PR nothing can turn it on.

Prefer:

> Nit: nothing reads `Importer:PollIntervalMinutes` now, so I'd remove it.

Over:

> Nit: nothing reads `Importer:PollIntervalMinutes` now. Should we remove it, or keep it for when polling moves to start-up?

Stop once the suggestion or the question is clear.

If there are concerns to present, read `skills/tone/SKILL.md` and apply it to them for voice only. Keep the form and length this step sets.

## Step 5 — Report

Four sections in this order, each under its name in bold. Skip Concerns or Nitpicks when it has nothing in it rather than writing "none found".

**Summary.** One short paragraph on what the feature does, in terms a person outside the work understands. If the purpose was inferred, say so here.

**Verdict.** One line: ready to merge, or not ready yet, with the number of suggestions and of questions for the author. Then one sentence on the acceptance criteria: either all the others are met, or which are not. A criterion that is not met or only partly met is a concern, so do not list the criteria.

**Concerns.** What should change before the merge. Those that are wrong or break a consumer come first. Each one is the location on its own line, then the comment from Step 4 directly under it:

```
`infra/storage.bicep:91`
I'd turn on soft delete for containers, so a deleted `photos` container can be restored.
```

**Nitpicks.** Small, objective blemishes, in the same format as a concern.

Write nothing after the nitpicks. Say each thing once: no list of what the change touches, no checklist of criteria, no closing list of next steps.

If nothing needs resolving, give the summary, say it is ready in one sentence and stop.
