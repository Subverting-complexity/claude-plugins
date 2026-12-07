# Rules with examples

The single standard for stating a rule with worked examples, and for keeping those examples as the contract between the person who decides the behaviour and the person or agent who builds it. A spec writer uses it to add examples, a builder turns the examples into tests before the code, and a reviewer checks that the tests still match the examples. It works in any language and any test framework.

`grill`, `functional-spec`, `user-story`, `writing-github-issues` and `feature-discovery` use it when they write a rule. `spec-hardening` checks the examples against the code. `_shared/judging-acceptance-criteria.md` counts each row as a criterion. `templates/coding-method.md` turns them into tests, and `_shared/review-checklist.md` checks those tests. `skills/spec-driven/SKILL.md` runs the whole method on its own.

## A default, never a gate

Examples are the default way to state a rule that needs them. They are never required: no spec, story, build or review fails because it has none. If the person says they do not want examples, write none.

Who settles a case depends on whether a person is present:

- **A person is present,** such as in `grill`, `feature-discovery`, `functional-spec`, `user-story`, `verify-feature` or `build`: settle each case with the person. Ask about every cell that nothing answers, with the result you suggest. Never fill a cell with a guess.
- **No person is present,** such as in `execute`, `bulk-execute` or `orchestrate`: do not wait for a person, and do not stop the run for a missing example. Write the examples the story does not give, and mark them `derived`. Where a cell would be a guess, choose the result that matches the closest existing behaviour in the code, and mark it `assumed`. List the derived and assumed rows in the pull request body under `## Test plan`, so a person can read them later.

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

| When the order is | Cancel | Change address |
| --- | --- | --- |
| Placed | Allowed | Allowed |
| Packed | Allowed | Rejected (new) |
| Shipped | Rejected | Rejected |

## Gaps

A table shows the cases that nobody decided. While you draft, put `?` in each cell that nothing answers. With a person present, ask about each `?` before the spec is final, with the result you suggest. A decided cell gets its value. A cell that is still open stays out of the spec, and you list it in your reply. With no person present, settle it as `assumed`, as above. A spec never goes to a builder with a `?` in it.

## The examples are a contract

A row that a person wrote or agreed, in a spec, a story or an issue, is approved. Only a person changes an approved row.

- A builder or a reviewer never changes, deletes, skips or loosens an approved row, or the test made from it, to make a test pass.
- If the code cannot meet an approved row, or the row looks wrong, report it, and leave the row and its test as they are. With no person present, hand the story to a person, because the story contradicts itself.
- A `derived` or `assumed` row is not approved. The builder can correct it, and says so in the pull request body.
- A builder can add a row for a case the spec does not cover. Mark it `derived`.

## From examples to tests

- Each row becomes 1 test case, or 1 entry in a table-driven test. A grid becomes 1 case for each cell.
- Name each case in the product's words, so a failure says which example broke.
- The expected values in the test are the values in the row, exactly.
- Write the tests in the project's own framework, at the level where the rule lives, and follow the closest existing test (`_shared/codebase-patterns.md`).
- Write them before the code. A row with no `(new)` mark passes now. A `(new)` row fails now, for the reason the row states. Then build until every row passes.
- If the tests are merged before the code, mark each `(new)` test with the framework's expected-failure marker, so the build stays green. Remove the marker in the change that makes the test pass.

## Where the examples go

- **Functional spec:** under the rule's bullet, in the section for that part of the behaviour.
- **User story:** a `## Examples` section after the Overview.
- **GitHub story:** a `## Examples` section after `## Changes`, or after `## Business rules` when there is one.

Do not repeat the examples in another section, such as the acceptance criteria or a technical section.
