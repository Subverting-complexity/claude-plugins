---
name: spec-driven
description: 'Spec-driven development in any language: give a spec worked examples, then write them as failing tests before the code. Trigger on "spec-driven", "test first" or "tests from the spec".'
---
# Spec-driven development

This skill states each rule of a feature with worked examples, gets them agreed, and turns them into tests before the code exists. The examples are the contract between the person who decides the behaviour and the person or agent who builds it. It works in any language and any test framework.

`_shared/rule-examples.md` is the standard: when a rule needs examples, how to write them, the coverage list, the gaps, the contract and the step from examples to tests. Read it first. `skills/user-facing-communication/SKILL.md` shapes your reply: the spec or the test result and its current state first, then what is open, failing or assumed. Text you write into a spec follows `_shared/wording-standard.md` and `_shared/banned-patterns.md`, and `_shared/body-standard.md` when it goes into a tracker.

The spec itself comes from `spec`, `functional-spec`, `user-story` or `writing-github-issues`, and those skills already add examples by the standard. `grill` and `feature-discovery` settle the cases in their interview. This skill adds examples to a spec that has none, and writes the tests. `spec-hardening` checks the examples against the code. `acceptance-criteria` writes steps for a person to test in the UI, which is a different job. This skill uses it only for rows that need a real environment.

A table of examples is a default for each rule, never a gate. The coverage list is required: every rule and acceptance criterion is in it, with how it is tested. With a person present, settle every open case with them, and never fill a cell with a guess. With no person present, never stop for a missing example: mark what you add `derived` or `assumed`, as the standard says.

`spec` runs steps of job 1 and `build` runs steps of job 2; each says which steps, and owns all contact with the person.

## Choose the job

- A spec, a story or notes with rules but no examples, or "add examples": job 1.
- A spec with examples, and a request for tests or a build: job 2.
- "Spec-driven", "test first", or a spec with no examples and a request for tests: job 1, then job 2.

## Job 1: Add examples to a spec

1. **Read the spec and its sources** in full. If the work changes an existing product, read the code that does the job today. You then know today's behaviour, and the examples use the product's own words.
2. **List the rules that need examples,** by the standard. Leave the other rules as they are.
3. **Build each table** in the shape that fits the rule: a row for each case, a grid, data in and data out, or event and effects. Fill the cells from the spec, the sources and the code. Put `?` in each cell that nothing answers.
4. **Mark the changes.** Compare each row with what the code does today, and mark each result that the work adds or changes with `(new)`. If you could not check a row against the code, say so in your reply.
5. **Settle the gaps.** Ask about every `?` cell in 1 batch, with the result you suggest for each. When many cells are open, or the answers depend on each other, run `skills/grill/SKILL.md` on them instead. With no person present, settle each cell as `assumed`.
6. **Make the coverage list** by the standard. Put every rule and acceptance criterion in it, with 1 line each: a table and its rows, 1 test with no table and the reason, or not tested locally and the reason.
7. **Put the tables into the spec,** where the standard says for that kind of spec. Change nothing else in the spec. If a table shows that 2 rules contradict each other, do not choose: ask.
8. **Hand over** the changed spec. Show the coverage list with the tables, and get sign-off on both before any test is written. With no person present, keep the list for the pull request body. In your reply, list the cells that are still open and the rows you could not check against the code.

## Job 2: Write the examples as tests

1. **Find the test setup.** Find the framework, the runner and the closest existing test of the same kind, by `_shared/codebase-patterns.md`. Test each rule at the level where it lives: a unit test for a calculation or a guard, an API test for a rule that passes through the product's own layers, and a UI test only for a rule about the screen. If a rule passes through an outside system, such as a database, a queue or a cloud service, follow the standard. Put the rule in plain code that does not call that system, and test it there. Keep the code that calls the system thin. Read `references/frameworks.md` for the table-driven form, the case names and the expected-failure marker in that framework. If the project has no test framework, ask which one to add before you add one.
2. **Check the coverage list.** The list is signed off when the person signed it off in this conversation, or when `state.md` in the work folder shows `Spec signed off: yes`. If the spec has no signed-off coverage list, make one by the standard before you write a test. With a person present, show it with the tables and wait for sign-off. With no person present, keep it for the pull request body.
3. **Map the words to the code.** For each input, state and result in the tables, find where the code holds it. Keep this map in the plan or your reply, never in the spec. A word that has no place in the code is a finding: report it.
4. **Write small helpers in the product's words,** such as `an_order_that_is(status)` and `the_customer_cancels()`. They set up the state, act and read the result, so each test reads like its row. Reuse the project's fixtures and helpers.
5. **Write the tests.** Keep the table as data in the test, in the same order and with the same columns as the spec, so a reader can compare the two. Name each case after its row. Check every result of a row, and report every mismatch, not only the first, where the framework allows it. For an event and effects table, replace each outside system with a fake that records each call, by the standard.
6. **Add a stub for each new unit.** For each new class, function or method that the tests call, create it with its final name and signature, but no logic. Make it raise the language's not-implemented error, such as `NotImplementedError` in Python or `NotImplementedException` in C#. A `(new)` row then runs and fails at the rule, not because the code does not compile, an import fails or a method is missing. The stubs become the real code in step 8.
7. **Run them before you build.** A row with no `(new)` mark must pass. If it fails, the spec is wrong about today's behaviour or the code has a bug: report it, and do not change an approved row. A `(new)` row must fail, and for the reason the row states, not because of the setup. If a `(new)` row passes against a stub, the test does not check the rule: fix the test so that it checks the row. If a `(new)` row passes with no stub in its path, report it: the work may be done already, or the test does not test the rule.
8. **Build** by `templates/coding-method.md` until every row passes. Then run the full test suite.
9. **If the tests are merged before the code,** for example in their own pull request, mark each `(new)` test with the framework's expected-failure marker. Remove the marker in the change that makes the test pass.
10. **Hand over** each table with its result: passing, or failing as expected. List the findings from steps 3 and 7, each `derived` or `assumed` row, and the coverage list. List each row that is not tested locally as "not tested by the build", with its manual test steps from `skills/acceptance-criteria/SKILL.md`. With no person present, the coverage list goes in the pull request body under `## Test plan`.

## The contract

Never change, delete, skip or loosen an approved row, or its test, to make a test pass. Only a person changes an approved row. If the build cannot meet one, report which row, what it expects and what the system does. A `derived` or `assumed` row is yours to correct, and you say so.
