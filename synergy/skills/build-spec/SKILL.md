---
name: build-spec
description: 'Write a build spec: a functional spec of the behaviour, then a short Technical section of decisions and constraints, as in a user story. Trigger on "build spec" or "a spec with technical notes".'
---
# Build spec

A build spec is a functional spec with a short Technical section after it. The spec part says what the feature does and the rules it follows. The Technical section says what a developer must build and the decisions that are already made. A business reader, a tester and a developer can all work from the same item.

This skill does not repeat the 2 skills it combines. Read both before you write, and follow them, except where this file says otherwise:

- `skills/functional-spec/SKILL.md` gives the process, the problem, the goal, the behaviour sections, the rules, the examples and the checklist.
- `skills/user-story/SKILL.md` gives the Technical section, the optional acceptance criteria and the output format.

`skills/user-facing-communication/SKILL.md` shapes your reply around the build spec. The build spec is a tracker body, so `_shared/body-standard.md` applies: each paragraph and each bullet on 1 unwrapped line.

## Shape

1. **Title.** Use the `functional-spec` title: `<Area>: <Feature>`.
2. **Problem** and **Goal.** Use the `functional-spec` sections. They replace the Overview of `user-story`.
3. **1 section for each part of the behaviour,** with examples where a rule needs them. Use the `functional-spec` rules.
4. `---`, then **Technical.** Use the `user-story` Technical section: decisions and constraints, not a design.
5. **Acceptance criteria,** only when the person asks for them. Use the `user-story` format.

## Rules for the combination

- **The Technical section is allowed.** This overrides the `functional-spec` rule that leaves out a technical section. All other `functional-spec` rules still apply to the spec part.
- **Each statement goes in 1 part only.** What the user and the system do goes in the behaviour sections. A decision about how to build it goes in Technical. Technical does not repeat a rule, and a behaviour section does not name a table, class, endpoint or file.
- **Technical uses direct build steps,** as in `user-story`: where the code is, what it does now, and what it must do.
- **Technical stays short.** If Technical has more than about 8 bullets, the item is probably 2 items. Say so, and offer to split it.
- **Examples go in the behaviour sections only.** Do not repeat them in Technical or in the acceptance criteria.
- **Output.** For a project management tool, use the code blocks of `user-story`. For a GitHub issue, `skills/writing-github-issues/SKILL.md` takes priority, as it does for `user-story`.

## Check

Use the `functional-spec` checklist, then check these once:

- Technical states no behaviour that a behaviour section does not already state.
- Each decision in Technical was made by the person or is fixed by an existing system.
- The build spec holds no open point, no step to record or confirm, no sign-off, no ownership statement, no highly technical detail and no speculation. Ask about each one before you write, as `user-story` says.
