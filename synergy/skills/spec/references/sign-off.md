# Spec: the sign-off

Read this at step 7 of `skills/spec/SKILL.md`. The sign-off is the last time the `spec` skill asks the person for input. It covers the tables, the coverage list and the questions that the tables raised (`?` cells). The gap questions were settled in the interview at step 4. Do not ask them again. Make it quick: the person must be able to answer in a few clicks, and read it in about 2 minutes.

## What goes into the sign-off

All of it is in `.claude/work/{slug}/`:

1. **The sign-off questions,** from `questions.md`: 1 for each `?` cell. Each one has a suggested value.
2. **The tables,** from `spec.md`, short form.
3. **The coverage list,** from `spec.md`, short form.
4. **The sign-off question.**

## Leave out what is already approved

- Leave out each table that `state.md` names under `Signed-off tables` and that has no `derived` row. Say in 1 line how many tables are already approved.
- Leave out the coverage list when `state.md` shows `Spec signed off: yes` and the list has no `derived` line.
- If nothing is left to ask or to sign off, skip the sign-off. Say in 1 line that the tables and the coverage list are already approved, and go to step 8.

## 1. One opening line

Say what the sign-off is about, and how many answers you need. Example: "I need 2 answers and your sign-off on the examples. Then the spec is ready."

## 2. The tables, as text

Show only these rows:

- each row with a `(new)` mark;
- each `derived` row;
- each row with a `?` cell, with the suggested value in the cell and the word "suggested".

Under each table, say how many rows are hidden and what they show. Example: "3 rows without changes are hidden: they show how the script behaves today. Ask to see all of them."

If the whole feature is new, show every row.

Say once, before the sign-off question: "Your sign-off approves every row in these tables, also the hidden ones."

## 3. The coverage list, as text

Show only the exceptions:

- each rule with 1 test and no table, and the reason;
- each rule that is not tested locally, and the reason.

Then add 1 line: "All other rules and criteria have a table."

## 4. The questions, with `AskUserQuestion`

Ask the sign-off questions with the `AskUserQuestion` tool, not as plain text. The tool rules in `skills/grill/SKILL.md` apply: the suggested answer first with "(Recommended)" at the end of its label, 2-4 options, each question clear on its own, and at most 4 questions in 1 call. For more questions, make several calls, one after the other, grouped by topic.

Put the sign-off question last, in the last call, with these options:

- "Approve (Recommended)"
- "Change a row": the person says which row, in "Other" or in the next message.
- "Show all rows first"
- "Stop here"

## After the answers

- **"Approve":** go back to step 7 in `skills/spec/SKILL.md` to update `spec.md` and record the sign-off in `state.md`.
- **Other answers:** put each answer into `spec.md`. If an answer changes a table, update the table.
- **A table changed a lot, or an answer opens a new important question:** do 1 short follow-up. Show only the changed rows and the new question, and ask for sign-off again. Do not repeat the whole sign-off.
- **"Show all rows first":** show the full tables, then ask the sign-off question again.
- **"Stop here":** stop. Do not record a sign-off. Update `state.md`, and report the state of `spec.md`. If `build` runs this skill, `build` stops too.

## The sign-off record

This file owns the format. `build`, `spec-driven` and the reviewers that `build` spawns read it.

- A spec never holds a sign-off line or a date line, in the work folder, in the conversation or in an issue.
- The `spec` skill records the sign-off in `.claude/work/{slug}/state.md`, at its sign-off step:

  ```
  Spec signed off: yes
  Signed-off tables: Which runs are listed; Who gets the email
  ```

  `Spec signed off: yes` covers the coverage list and each table under `Signed-off tables`. Write each table name exactly as the spec names the table. When the spec has no tables, write `Signed-off tables: none`.
- `build` reads `Spec signed off: yes` to know that the spec is signed off. Its reviewers treat each row in a table under `Signed-off tables` as part of the contract.
- Outside the `spec` skill, such as in a functional spec or an issue, the sign-off is in the conversation.
