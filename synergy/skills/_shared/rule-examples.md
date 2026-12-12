# Rules with examples

The single standard for stating a rule with worked examples, and for keeping those examples as the contract between the person who decides the behaviour and the person or agent who builds it. A spec writer uses it to add examples, a builder turns the examples into tests before the code, and a reviewer checks that the tests still match the examples. It works in any language and any test framework.

`spec`, `grill`, `functional-spec`, `user-story`, `writing-github-issues` and `feature-discovery` use it when they write a rule. `build` writes the examples of a signed-off spec as tests before the code. `spec-hardening` checks the examples against the code. `_shared/judging-acceptance-criteria.md` counts each row as a criterion. `templates/coding-method.md` turns them into tests, and `_shared/review-checklist.md` checks those tests. `skills/spec-driven/SKILL.md` runs the whole method on its own.

## What is a default and what is required

A table of examples is the default way to state a rule that needs one. It is never required: no spec, story, build or review fails because a rule has no table. If the person says they do not want examples, write no tables.

The coverage list is required. Whoever writes the tests puts every rule and every acceptance criterion in it before any test is written, as [The coverage list](#the-coverage-list) says.

Who settles a case depends on whether a person is present:

- **A person is present,** such as in `grill`, `feature-discovery`, `functional-spec`, `user-story`, `verify-feature` or `build`: settle each case with the person. Ask about every cell that nothing answers, with the result you suggest. Never fill a cell with a guess.
- **No person is present,** such as in `execute`, `bulk-execute` or `orchestrate`: do not wait for a person, and do not stop the run for a missing example. Write the examples the story does not give, and mark them `derived`. Where a cell would be a guess, choose the result that matches the closest existing behaviour in the code, and mark it `assumed`. List the derived and assumed rows, and the coverage list, in the pull request body under `## Test plan`, so a person can read them later.

## When a rule needs examples

Give a rule examples when a reader could apply it in more than 1 way. That is usually true when:

- the result depends on 2 or more inputs, such as a status and an action;
- the rule has a number, a limit or a date, so the cases at and around it matter;
- the rule changes behaviour that users know today;
- 2 readers of the rule could disagree on 1 case.

A rule with 1 obvious result needs no table. Do not add examples to every rule.

## How to write them

1. **State the rule first,** in 1-2 plain sentences. The table shows the rule; it does not replace it.
2. **Use the product's words** for the columns and the values. Inputs come first, results last. No class, field, endpoint or table names.
3. **Use concrete values,** such as `3 days` or `Shipped`, never `a few` or `any status`.
4. **Add the cases at a limit:** just under it, at it and just over it.
5. **Make each row show something new.** Where possible, a row differs from another row in 1 input. Keep a table to 3-10 rows.
6. **Mark what the work changes.** When the work changes behaviour that exists, put `(new)` after each result that the work adds or changes. A row with no mark is what the system does today, and it must keep doing it. When the whole feature is new, leave the marks out and say once that every row is new.

Example, a rule with a limit and a changed case:

> A loan that comes back late costs 0.50 a day, up to 10.00. A member with a carer card pays nothing.

| Days late | Carer card | Fee |
| --- | --- | --- |
| 0 | No | 0.00 |
| 1 | No | 0.50 |
| 20 | No | 10.00 |
| 21 | No | 10.00 |
| 5 | Yes | 0.00 (new) |

## Choose the shape

- **A row for each case,** as above, when each row is its own story and the columns say all of it.
- **A grid,** when every combination of 2 inputs matters, such as each status against each action. The rows are 1 input, the columns are the other, and each cell is the result.
- **Data in, data out,** for ETL and other data work: a few input rows, and the exact output rows that the step must make. A missing value, a duplicate and late data each get their own input row.
- **Event and effects,** for behaviour such as sending an email, writing a file or starting the next step of a pipeline. The columns are the starting state, what happens, and the expected effects. Name the effects that must not happen too, such as "no email".

A grid:

| When the order is | Cancel | Change address |
| --- | --- | --- |
| Placed | Allowed | Allowed |
| Packed | Allowed | Rejected (new) |
| Shipped | Rejected | Rejected |

Data in, data out:

> The nightly load puts each sale in the daily sales report, 1 row for each order. A sale with no amount is left out. When an order comes in twice, the copy that arrived last wins. A sale that arrives on a later day goes in the report for the day it arrives.

Input rows:

| Order | Sale date | Arrived | Amount |
| --- | --- | --- | --- |
| A1 | 3 March | 3 March, 10:00 | 20.00 |
| A2 | 3 March | 3 March, 11:00 | (empty) |
| A3 | 3 March | 3 March, 12:00 | 15.00 |
| A3 | 3 March | 3 March, 16:00 | 18.00 |
| A4 | 3 March | 4 March, 09:00 | 12.00 |

Expected output rows:

| Report date | Order | Amount |
| --- | --- | --- |
| 3 March | A1 | 20.00 |
| 3 March | A3 | 18.00 |
| 4 March | A4 | 12.00 (new) |

Event and effects:

> A script that fails runs again, up to 3 more times. If the 4th try fails, the run stops and the owner gets 1 email.

| Starting state | What happens | Expected effects |
| --- | --- | --- |
| Run started | The script succeeds | Status Done, no email, the next step runs |
| Run started | The script fails 3 times, then succeeds | Status Done, no email, the next step runs |
| Run started | The script fails 4 times | Status Failed, 1 email to the owner (new), the next step does not run |
| Run failed, owner emailed | The owner starts the run again, and the script succeeds | Status Done, no new email, the next step runs |

## The coverage list

Whoever writes the tests makes the coverage list before any test is written. It shows each rule that has no test, so nobody can leave a rule out without a person seeing it. It names every rule and every acceptance criterion, given and derived, each with 1 line for how it is tested:

- **A table:** the table's name and its rows, such as "Late fees, rows 1-4".
- **1 test, no table:** the reason the rule needs no table, such as 1 obvious result.
- **Not tested locally:** the reason, such as a rule that needs the real database. See [Rules that pass through an outside system](#rules-that-pass-through-an-outside-system).

Nothing may be missing from the list. Check it against the spec, rule by rule and criterion by criterion.

- **A person is present:** show the list with the tables at sign-off, before any test is written.
- **No person is present:** put the list in the pull request body under `## Test plan`, with the derived and assumed rows.

Example:

| Rule or criterion | How it is tested |
| --- | --- |
| A late loan costs 0.50 a day, up to 10.00 | Table "Late fees", rows 1-4 |
| A member with a carer card pays nothing | Table "Late fees", row 5 |
| The member sees the fee on the loan page | 1 test, no table: 1 obvious result |
| The fee reaches the finance system overnight | Not tested locally: it needs the real finance system. Manual test steps for a person |

## Rules that pass through an outside system

When a rule passes through an outside system, such as a database, a queue or a cloud service, the builder puts the rule in plain code that does not call that system. Keep the code that calls the system as thin as possible. Local tests can then check the rule without the system.

Some rows still need a real environment, such as a row that depends on how the real database sorts or locks. The coverage list marks these rows "not tested locally", with the reason. For each of these rows, write manual test steps for a person with `skills/acceptance-criteria/SKILL.md`. The builder's report lists the rows as "not tested by the build".

## Gaps

A table shows the cases that nobody decided. While you draft, put `?` in each cell that nothing answers. With a person present, ask about each `?` before the spec is final, with the result you suggest. A decided cell gets its value. A cell that is still open stays out of the spec, and you list it in your reply. With no person present, settle it as `assumed`, as above. A spec never goes to a builder with a `?` in it.

## The examples are a contract

A row that a person wrote or agreed, in a spec, a story or an issue, is approved. When a person signs off a table, every row in it is approved, also the rows that were hidden or marked `derived` when the person saw it. Only a person changes an approved row.

- A builder or a reviewer never changes, deletes, skips or loosens an approved row, or the test made from it, to make a test pass.
- If the code cannot meet an approved row, or the row looks wrong, report it, and leave the row and its test as they are. With no person present, hand the story to a person, because the story contradicts itself.
- A `derived` or `assumed` row is not approved. The builder can correct it, and says so in the pull request body.
- A builder can add a row for a case the spec does not cover. Mark it `derived`.

### The sign-off record

The `spec` skill records a sign-off in `state.md` in its work folder, never in the spec. The `spec` skill's sign-off reference holds the format, and `build` and its reviewers read it there.

## From examples to tests

- Each row becomes 1 test case, or 1 entry in a table-driven test. A grid becomes 1 case for each cell.
- A data in, data out table becomes 1 test. Load the input rows, run the step, and compare the whole output with the expected rows. A missing row and an extra row both fail the test.
- For an event and effects row, replace each outside system with a fake that records each call, and check the recorded calls: how many, and with what values. Also check that each effect the row rules out did not happen. Follow the closest existing test for how the project fakes that system. If none exists, ask the person. With no person present, follow the closest pattern, and mark the choice `assumed`.
- Name each case in the product's words, so a failure says which example broke.
- The expected values in the test are the values in the row, exactly.
- Write the tests in the project's own framework, at the level where the rule lives, and follow the closest existing test (`_shared/codebase-patterns.md`).
- Write them before the code. A row with no `(new)` mark passes now. A `(new)` row fails now, for the reason the row states. Then build until every row passes.
- If the tests are merged before the code, mark each `(new)` test with the framework's expected-failure marker, so the build stays green. Remove the marker in the change that makes the test pass.

## Where the examples go

- **Spec from the `spec` skill:** in its Technical section, under `### Examples`, 1 entry for each table: its name, the behaviour section that holds its rule, the rule in 1-2 sentences, and the table. The rule's bullet in the behaviour section points to the table by name. The coverage list follows, under `### Coverage`.
- **Functional spec:** under the rule's bullet, in the section for that part of the behaviour.
- **User story:** a `## Examples` section after the Overview.
- **GitHub story:** a `## Examples` section after `## Changes`, or after `## Business rules` when there is one.

Do not repeat the examples in another section, such as the acceptance criteria or a technical section. Apart from a spec from the `spec` skill, the coverage list does not go in the spec: [The coverage list](#the-coverage-list) says where it goes.
