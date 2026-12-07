---
name: spec-driven
description: 'Spec-driven development in any language: give a spec worked examples, then write them as failing tests before the code. Trigger on "spec-driven", "test first" or "tests from the spec".'
---
# Spec-driven development

This skill states each rule of a feature with worked examples, gets them agreed, and turns them into tests before the code exists. The examples are the contract between the person who decides the behaviour and the person or agent who builds it. It works in any language and any test framework.

`_shared/rule-examples.md` is the standard: when a rule needs examples, how to write them, the gaps, the contract and the step from examples to tests. Read it first. `skills/user-facing-communication/SKILL.md` shapes your reply: the spec or the test result and its current state first, then what is open, failing or assumed. Text you write into a spec follows `_shared/wording-standard.md` and `_shared/banned-patterns.md`, and `_shared/body-standard.md` when it goes into a tracker.

The spec itself comes from `functional-spec`, `user-story` or `writing-github-issues`, and those skills already add examples by the standard. `grill` and `feature-discovery` settle the cases in their interview. This skill adds examples to a spec that has none, and writes the tests. `spec-hardening` checks the examples against the code. `acceptance-criteria` writes steps for a person to test in the UI, which is a different job.

Examples are a default, never a gate. With a person present, settle every open case with them, and never fill a cell with a guess. With no person present, never stop for a missing example: mark what you add `derived` or `assumed`, as the standard says.

## Choose the job

- A spec, a story or notes with rules but no examples, or "add examples": job 1.
- A spec with examples, and a request for tests or a build: job 2.
- "Spec-driven", "test first", or a spec with no examples and a request for tests: job 1, then job 2.

## Job 1: Add examples to a spec

1. **Read the spec and its sources** in full. If the work changes an existing product, read the code that does the job today. You then know today's behaviour, and the examples use the product's own words.
2. **List the rules that need examples,** by the standard. Leave the other rules as they are.
3. **Build each table.** Fill the cells from the spec, the sources and the code. Put `?` in each cell that nothing answers.
4. **Mark the changes.** Compare each row with what the code does today, and mark each result that the work adds or changes with `(new)`. If you could not check a row against the code, say so in your reply.
5. **Settle the gaps.** Ask about every `?` cell in 1 batch, with the result you suggest for each. When many cells are open, or the answers depend on each other, run `skills/grill/SKILL.md` on them instead. With no person present, settle each cell as `assumed`.
6. **Put the tables into the spec,** where the standard says for that kind of spec. Change nothing else in the spec. If a table shows that 2 rules contradict each other, do not choose: ask.
7. **Hand over** the changed spec. In your reply, list the cells that are still open and the rows you could not check against the code.

## Job 2: Write the examples as tests

1. **Find the test setup.** Find the framework, the runner and the closest existing test of the same kind, by `_shared/codebase-patterns.md`. Test each rule at the level where it lives: a unit test for a calculation or a guard, an API or integration test for a rule that passes through the system, and a UI test only for a rule about the screen. Read `references/frameworks.md` for the table-driven form, the case names and the expected-failure marker in that framework. If the project has no test framework, ask which one to add before you add one.
2. **Map the words to the code.** For each input, state and result in the tables, find where the code holds it. Keep this map in the plan or your reply, never in the spec. A word that has no place in the code is a finding: report it.
3. **Write small helpers in the product's words,** such as `an_order_that_is(status)` and `the_customer_cancels()`. They set up the state, act and read the result, so each test reads like its row. Reuse the project's fixtures and helpers.
4. **Write the tests.** Keep the table as data in the test, in the same order and with the same columns as the spec, so a reader can compare the two. Name each case after its row. Check every result of a row, and report every mismatch, not only the first, where the framework allows it.
5. **Run them before you build.** A row with no `(new)` mark must pass. If it fails, the spec is wrong about today's behaviour or the code has a bug: report it, and do not change an approved row. A `(new)` row must fail, and for the reason the row states, not because of the setup. If a `(new)` row passes, report it: the work may be done already, or the test does not test the rule.
6. **Build** by `templates/coding-method.md` until every row passes. Then run the full test suite.
7. **If the tests are merged before the code,** for example in their own pull request, mark each `(new)` test with the framework's expected-failure marker. Remove the marker in the change that makes the test pass.
8. **Hand over** each table with its result: passing, or failing as expected. List the findings from steps 2 and 5, and each `derived` or `assumed` row.

## The contract

Never change, delete, skip or loosen an approved row, or its test, to make a test pass. Only a person changes an approved row. If the build cannot meet one, report which row, what it expects and what the system does. A `derived` or `assumed` row is yours to correct, and you say so.
