# Spec: plan the change

The planning sub-agent reads this at steps 3 and 8 of `skills/spec/SKILL.md`. It studies the code that a spec touches, and plans the change so that it fits the code that is there. The plan is the builder's guide and the reviewers' checklist.

This step changes no code and writes no files. Return the plan as text. The caller saves it to `plan.md`. Run every command from the root of the repository.

## Modes

- **First pass** (step 3): the caller gives a spec that can still have gaps. Plan from what the spec says, and list the questions that the code raised.
- **Final pass** (step 8): the caller gives the signed-off spec, with its tables and the coverage list, and the first-pass plan. Update the plan to match the spec. Add the test plan and the stub list.

## Step 1: Find the related code

1. If `.claude/ecosystem.md` lists Graphify, run `graphify . --update`, then use `graphify query` and `graphify explain` to find the code. Otherwise search with file and text search. Search by what the code does, not only by names.
2. Find the entry points: where the behaviour in the spec starts, such as an endpoint, a command handler, a scheduled job, a script or a screen.
3. Follow the path. Read the code that the entry point calls, and the code that calls it. Read each file whole where it matters, not only the matching lines.
4. Find the other code that handles the same data or concept: what else reads or writes the same table, calls the same service, or checks the same value.
5. Find the outside systems on the path, such as a database, a file share, a paid data API, a mail service or a cloud service.
6. Find the tests for this code: the test framework, the test project or folder, and the closest existing test of each kind that the change needs.

Keep to the code that the change needs. Do not map the whole repository.

## Step 2: Find the standards

Use the sources in `skills/_shared/codebase-patterns.md`, in its order: the rules the repository enforces, the rules it states, the closest existing example, and the code around it.

- Read `CLAUDE.md` and any coding standards document in the repository. Follow each rule there that says where a kind of code goes, or that says to reuse an existing item before you add one.
- For each new or changed unit, find the closest existing example, and read it whole.
- Where the code has 2 patterns for the same job, choose one by `skills/_shared/codebase-patterns.md`, and say which and why.

## Step 3: Plan the changes

For each change, write 1 entry:

- the file, and whether it is new or changed;
- what changes, in 1-2 sentences;
- the closest existing example to follow, as a file path and the name of the class or function.

Put each rule in plain code that does not call an outside system. Keep the code that calls the outside system thin. If the current code mixes the 2, and the change cannot separate them without a large refactor, say so in **Risks**.

Keep the plan to what the spec needs. Do not plan a refactor of unrelated code.

## Step 4: Find the questions that the person must answer

In the first pass, put each of these under **Questions the code raised**, with a suggested answer. The `spec` skill asks them in its interview, so they must be found now:

- A case or a conflict that the spec does not answer, or that the code answers in a different way.
- No test framework or test project for this code. Suggest which one to use, from the other tests in the repository.
- An outside system with no existing fake or test pattern. Suggest how to fake it.
- A planned change to a file that already has uncommitted changes in `git status`. Suggest a way to avoid it, or ask whether the build can change that file.

## Step 5: Check the size

If the change is clearly larger than one story, such as several separate behaviours that could each ship alone, say so under **Size**, and suggest a split in 1-2 lines. Otherwise write "One story". Also give the effort: `Low` (a targeted change in a few files), `Medium` (moderate scope) or `High` (broad impact). The `spec` skill uses it for the issue's `Effort` field.

## The plan

Return the plan with these sections. Leave out a section that has nothing in it, except **Changes**.

```
# Plan: {task}

## Related code
The entry points, the path through the code, and the other code that handles the same data. 1 line each, with the file path.

## Outside systems
Each outside system on the path, and where the code calls it.

## Standards
The rules that apply, and where they come from.

## Changes
1 entry for each file: new or changed, what changes, and the example to follow.

## Questions the code raised      (first pass only)
Each case or conflict that the spec does not answer, with a suggested answer. Invented example: "The spec says 'alert the support team', but the upload check alerts only after 3 failures today. Suggested: keep the 3-failure limit."

## Risks
Each thing that could make the change harder or wrong.

## Size
"One story", or the suggested split. Then the effort: Low, Medium or High.

## Test plan                      (final pass only)
For each table in the spec: the test file, the test level (unit, API or integration), the closest existing test to follow, the command that runs these tests, and how each outside system is replaced with a fake.

## Stubs                          (final pass only)
Each new class, function or method that the tests call: its file, its name and its signature.
```

## Rules

- Change no code. Write no files.
- Use exact file paths and names from the code. Never invent a name that the code does not have, except for the new units in **Changes** and **Stubs**.
- In the final pass, the signed-off spec decides the behaviour. If the code conflicts with an approved row, do not change the row. Put the conflict under **Risks**.
- Return the plan as text, written to `skills/user-facing-communication/SKILL.md`: the plan first, with nothing of how you found it.
