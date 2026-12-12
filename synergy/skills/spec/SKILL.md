---
name: spec
description: 'Plan one story and write its full spec: code, interview, signed-off examples and coverage list; to a GitHub issue when asked. Trigger on "spec this", "write a spec" or "build spec".'
depends-on:
  - grill
  - spec-driven
---
# Spec

Plan one story or change, and write its spec. The input can be an idea, rough notes, a spec, a story or a GitHub issue. The output is a spec that a business reader, a tester and a builder can all work from, and a plan that the `build` skill can build from without more questions.

This skill can run alone, when the person plans the work now and builds it later. `build` also runs it, when there is no signed-off spec.

There are 2 routes to build a spec. In the manual route, the person runs `/synergy:build`, which builds on this machine and stops at local commits. In the agent route, a Synergy project files the spec as a GitHub issue, and `/synergy:execute` builds it through to a merged pull request.

## Output standard

Everything a person reads follows `skills/_shared/wording-standard.md` for how it reads, `skills/user-facing-communication/SKILL.md` for what it contains and in what order, and `skills/_shared/banned-patterns.md` for what must never appear. Give the outcome and the current state first, then anything open or assumed.

## Synergy or generic

Decide this once, at step 1, and record it in `state.md` as `Mode: synergy` or `Mode: generic`.

- **Synergy:** `ClaudeProject.md` is at the root of the repository, and the session was told that the repository is on GitHub. The issue follows the Synergy issue standard, and the issue fields are filled. When the spec goes to GitHub, `references/github.md` says how.
- **Generic:** any other repository. The spec has the shape in `references/spec-document.md`. It goes to a GitHub issue only when the repository is on GitHub and `gh` works. On another host, the spec is ready to copy by hand.

The spec in the work folder has the same shape in both modes, so `build` reads it the same way. Only the issue body differs.

## Files that you read and follow

| Step | Read and follow |
|---|---|
| 1, 9, 10 | `references/github.md`, only when the input or the target is a GitHub issue, or the spec names issues |
| 3, 8 | `references/plan-change.md`, run by a planning sub-agent |
| 4 | `skills/grill/SKILL.md` and `skills/_shared/judging-acceptance-criteria.md` |
| 5, 6 | `skills/spec-driven/SKILL.md`, job 1, and `skills/_shared/rule-examples.md` |
| 7 | `references/sign-off.md` |
| 9 | `references/spec-document.md` and `references/example.md` |

## Rules for the whole run

- **The repository root.** Run every command from the root of the repository. The work folder is relative to that root.
- **The work folder.** Keep the run's files in `.claude/work/{slug}/`. Its files never reach a commit.
  - `spec.md`: the input at first, then the drafts, and from step 9 the finished spec. It holds the tables and the coverage list.
  - `plan.md`: the plan from the planning agent.
  - `questions.md`: the record of the interview, and the questions for the sign-off.
  - `state.md`: the mode, the source of the input (an issue number, or "conversation"), the last step finished as `Spec step finished: {N}`, and from step 7 the sign-off record (see **The sign-off record** in `references/sign-off.md`).
- **Save progress.** Update the last step finished in `state.md` at the end of every step.
- **Few rounds.** Ask the person only at step 2 (when the input is thin), in the interview at step 4, at the sign-off at step 7 and before a write at step 10. After step 7, ask again only when an answer opens a new question that changes the code or the tests.
- **The contract.** Only the person changes an approved row. The sign-off is recorded in `state.md`, never as a line in the spec.
- **GitHub is optional.** This skill works fully without GitHub. GitHub is needed only to read an issue (step 1), to read the titles of issues (step 9) and to write the spec (step 10).
- **No writes unless asked.** Write to GitHub only at step 10, when the person asks, and after 1 confirmation. Make no code changes and no commits.

## When `build` runs this skill

Run steps 1-9. At step 9, show the spec, but leave out the offer. Then go back to `build`. `build` owns the branch and the commits.

## The work folder belongs to 1 checkout

`build` and a resume find the work folder only in the checkout that made it. A worktree that the harness or `wf worktree-reap` removes takes the folder with it, because git ignores it. Run `spec` and `build` in a checkout that stays, such as the person's own clone.

## Quick mode

When the person wants only the document now, such as "write a build spec" with no build, run a shorter flow: steps 1, 2 and 4, then step 9. Read the related code yourself in place of the planning agent. Agree each table in the interview, and leave out the sign-off and the final plan. Write `Spec mode: quick` in `state.md`. At step 9, use the table names agreed in the interview, because `state.md` has no `Signed-off tables` line yet. The spec is not signed off, so `build` runs steps 3 and 5-8 on it before it builds.

## Resume

If the person asks to resume, or a `.claude/work/*/state.md` shows a spec that is not finished (`Spec step finished` below 9), read that `state.md`. Read `spec.md`, `plan.md` and `questions.md` again. Then continue from the step after the last one finished. When `build` resumes a quick-mode spec that finished step 9, run step 3, skip the interview unless the plan raises a new important gap, then run steps 5-9. When step 9 is finished again, remove the `Spec mode: quick` line from `state.md`, so `build` sees a final plan. If more than one run is not finished, ask which one to resume.

## Step 1: Start

1. Go to the root of the repository: `git rev-parse --show-toplevel`.
2. Choose `{slug}`: a short name for the work, such as `script-retry-limit`. Create `.claude/work/{slug}/`. If that folder already holds a run for other work, choose another slug.
3. Make sure git ignores the work folder: `git check-ignore -q .claude/work/{slug}/state.md`. If it is not ignored, add the line `.claude/work/` to the file that `git rev-parse --git-path info/exclude` names. That file is local to this clone and also works in a linked worktree, so nothing is committed. Do not change `.gitignore`.
4. Decide the mode, as **Synergy or generic** says.
5. Write the input to `spec.md`, as the person gave it.
6. If the input is an issue number or an issue URL, read the issue once, by **Read the issue** in `references/github.md`. Write its title and body to `spec.md`. If GitHub is not available, ask the person to paste the title and the body.
7. Write `state.md`: the mode, the source, and `Spec step finished: 1`.

## Step 2: Get the details

Decide whether the input is a full spec or only an idea. A full spec says what the change does, for whom, and the rules that a builder follows.

- **A full spec:** skip this step.
- **An idea or a few lines:** ask the person for more details in 1 plain, open question, with no options: what they want, for whom, and why. Add the answer to `spec.md`. Ask only once. The interview at step 4 settles the rest.

## Step 3: Explore

Spawn a planning sub-agent. Use the `Plan` agent type when it is available, and a general-purpose agent when it is not. Tell it to:

- read and follow `references/plan-change.md` (give the full path) in **first pass** mode;
- read `.claude/work/{slug}/spec.md`;
- return the plan as text, with every section that the reference names.

Save the plan to `plan.md`. The planning agent changes no code.

## Step 4: Interview

**The importance test:** a gap is important when 2 reasonable answers would give different code or different tests. Decide each gap that fails this test yourself, mark it `derived`, and list it at the hand-over.

**Skip the interview** when all of these are true:

- step 2 found a full spec;
- its criteria are enough, by `skills/_shared/judging-acceptance-criteria.md`;
- the plan's **Questions the code raised** has no important gap;
- the plan's **Size** says one story.

Then say in 1 line that the spec and the code leave no important gaps, so you skipped the interview. Go to step 5.

**Otherwise,** run `skills/grill/SKILL.md` with the person. Give it `spec.md` and `plan.md` as the plan to question. Use the plan for the related code, and do not search again. Give the grill these topics as its coverage list, and leave out a topic that the code or the documents answer:

- the plan's **Questions the code raised**, each with its suggested answer;
- the scope: what is in, and what is out;
- the main path, from start to end;
- failures and awkward cases: wrong input, missing data, a failed call to another system, no permission, the same thing done twice;
- each rule with several cases: draft its table by `skills/_shared/rule-examples.md`, and each cell that nothing answers is a gap;
- data: new or changed data, and what happens to the data that exists;
- other parts of the system that use this code or this data;
- each exact name that matters and that you cannot check, such as a customer, a role, a policy or a table. Never write a guess.

If the plan's **Size** says that the work is larger than one story, ask about the split first, alone, because the answer changes the other questions. The person decides.

After the interview:

1. Write the grill's recap to `questions.md`: **Decided**, **Examples**, **Open** and **Still shaky**. Add **Other stories** if the person accepted a split.
2. Put each decision into `spec.md`. If the person accepted a split, keep only the first story in `spec.md`.
3. An open or shaky point never goes into the spec. List it at the hand-over.

## Step 5: Draft the tables

Run job 1 of `skills/spec-driven/SKILL.md`, steps 1-4, in `spec.md`. Start from the tables that the interview agreed. Put `?` in each cell that nothing answers.

- If `state.md` already names a table under `Signed-off tables`, keep that table as it is. Draft a table only for a rule that needs one and has none, and mark its rows `derived`.
- Add each `?` cell to `questions.md` under **Sign-off questions**, with the value that you suggest and the reason.

## Step 6: Draft the coverage list

Run job 1 of `spec-driven`, step 6. Put every behaviour rule in the list, and each acceptance criterion that the input gave, with how it is tested. Write it in `spec.md`. If `state.md` already shows `Spec signed off: yes`, the coverage list is approved: add only the lines for the new rules, and mark them `derived`.

## Step 7: Sign-off

Follow `references/sign-off.md`. In 1 round, get sign-off on the tables and the coverage list, and ask the questions under **Sign-off questions**.

After the answers, update `spec.md` and `state.md`:

1. Put each answer into the spec, and fill each `?` cell.
2. Each row in a signed-off table is approved: the hidden rows, the shown rows and the `derived` rows. Remove the `derived` mark from each row and line that the person signed off.
3. Record the sign-off in `state.md`, by **The sign-off record** in `references/sign-off.md`. Write no date or sign-off line in `spec.md`.

## Step 8: Plan, final pass

Spawn a planning sub-agent again, the same way as in step 3. Tell it to follow `references/plan-change.md` in **final pass** mode, with `spec.md` and `plan.md`. Save the result to `plan.md`.

## Step 9: Write the spec

1. Write the spec by `references/spec-document.md`. `references/example.md` shows a full spec. Use `plan.md` for the Technical section and for the links to existing code.
2. Save it to `spec.md`, in place of the drafts. Keep each table name exactly as `state.md` lists it under `Signed-off tables`.
3. Check it once by the checklist in `references/spec-document.md`, and fix what you find.
4. Show the spec in the conversation, in the output format of `references/spec-document.md`. Only when the mode is Synergy, show the issue body, mapped as `references/github.md` says.
5. In your reply, list each `derived` decision and each open point from `questions.md`, 1 line each.
6. Offer the next steps in 1-2 lines: write the spec to GitHub, as the title and the body of the issue, or of a new issue if there is none (step 10); build it on this machine with `/synergy:build {slug}`; or, in Synergy mode once the issue exists, let an agent build it with `/synergy:execute {number}`.

## Step 10: Write to GitHub

Do this only when the person asks. Then follow **Write the spec** in `references/github.md`. It updates the issue, or creates a new issue when there is none and the person asks for one. It shows what will change, and writes after 1 confirmation. If GitHub is not available, say why in 1 line. The spec from step 9 is ready to copy by hand.
