# Project Configuration

<!-- ClaudeProject schema: v1 -->
<!-- Format spec: docs/claudeproject-spec.md in the claude-plugins repo -->

Settings for the `synergy` plugin. All commands and the execute skill read this file. Keep it lean — it is auto-loaded into context on every workflow command, so prefer values over prose and remove sections your project does not use.

## Identity

| Setting        | Value              |
| -------------- | ------------------ |
| org            | `{org}`            |
| repo           | `{repo}`           |
| default-branch | `{default_branch}` |

## Package Manager

`{package_manager}`

## Quality Gate

Command to run before each commit:

```
{quality_gate_command}
```

If a remote CI run checks everything, nightly or on the pull request, this command can check only what the change touches: lint and format the changed files, and run the tests related to them. Say here when the full gate is needed instead, such as for a configuration or dependency change.

## Branch Convention

Pattern for feature branches:

```
{branch_pattern}
```

Example: `feature/{number}/{short-desc}`

## Issue Types & Fields

**Required.** Not because every org has native issue types — many do not — but because "this org has none" and "nobody wrote this section" look identical at runtime, and the second one silently produced a whole backlog of unclassified issues. So the section is always present and always says which of the two it is. `wf config-audit` reports a missing one as **CRITICAL**.

`/synergy:setup` writes this section from `wf org-capabilities`, which resolves what the owner actually has. Re-run it after enabling issue types or adding a field.

### Capability

| Setting | Value |
| ------- | ----- |
| type-capable | `yes` |

`yes` — the owner is an org with **native GitHub issue types** enabled (Bug, Feature, User Story, Epic). The native type is the classification, and `wf issue-apply` strips any `type-*` label off an issue it writes.

`no` — no native types (a user account, or an org that has not enabled them). `--mode feature` and `--mode maintenance` cannot run, because nothing classifies an issue; `--mode story` is unaffected. Say so here rather than deleting the section.

### Field names

Every purpose key the workflow writes, mapped to the field name **this** owner uses. Override a name only where the org named a field differently from the default; leave a row out only when the org genuinely does not define that field, and note it under *Missing* below so it is a recorded decision rather than an oversight.

| Purpose key          | Field name       |
| -------------------- | ---------------- |
| field-stage          | `Stage`          |
| field-priority       | `Priority`       |
| field-effort         | `Effort`         |
| field-type           | `Classification` |
| field-origin         | `Origin`         |
| field-ownership      | `Ownership`      |
| field-user-release-notes     | `User release notes`     |
| field-internal-release-notes | `Internal release notes` |
| field-shipped-version        | `Shipped in version`     |

**Three of these are required**, and the line is whether a decision reads the value: `field-priority` is the pool's order, `field-effort` its size ceiling, `field-ownership` whether a code agent may take the issue at all (`wf_core.MANDATORY_FIELD_KEYS`). An org that has not defined one is a critical preflight finding, and `wf issue-apply` refuses a spec that leaves one blank rather than creating an issue nothing can rank, size or route.

`field-type` (`Classification`) and `field-origin` are **optional**: nothing selects on them, so a create that leaves one unset gets a comment on the issue naming it and carries on. The rest are set where they apply.

`field-user-release-notes` and `field-internal-release-notes` are text fields written once, when a story reaches Done: `execute` and `bulk-execute` write the text the `release-notes` skill produced for that story, and a blank text leaves its field blank. Nothing ever reports them missing, and an org without them skips the write. `field-shipped-version` is mapped only so the workflow knows it: each project's own release script stamps it, and no `wf` command writes it.

`field-stage` answers a different question: **state**. The org must define it, but an issue may leave it blank. It is a single-select with eight options, `Backlog`, `In Progress`, `In Review`, `Blocked`, `Non-code`, `Needs refinement`, `Parked` and `Done`, and a blank `Stage` means available, the same as `Backlog`. Preflight fails the run when the org has no `Stage` field (`stage-absent`) or when it lacks one of the eight options (`stage-options`), because a transition to a missing option fails.

### Missing

Fields the owner does not define, and what the workflow does instead:

| Field | Consequence |
| ----- | ----------- |
| _(none)_ | — |

A missing optional field is skipped at runtime, not an error. A missing **required** field is refused: `wf issue-apply` will not create an issue the picker cannot rank, size or route, and `wf config-audit` reports it as `CRITICAL field-absent`. Create it in the owner's *Issue fields* settings and pin it to every enabled issue type. `Stage` (single-select, the eight options above), `Ownership` (single-select: Code agent, Browser agent, Human) and `Origin` (single-select: Security Audit, Feature Discovery, Code Review, Development, Stakeholder Request) are the three GitHub does not create by default. Create them in the org settings under *Planning* → *Issue fields*.

The purpose→value maps — which native type each kind of work becomes, and the Priority, Effort and Origin option names — are Python data in `synergy/scripts/wf_core.py`, not prose here. Run `wf org-capabilities` for the live option ids rather than copying them into this file, where they would go stale.

## Refinement

| Setting          | Value               |
| ---------------- | ------------------- |
| refinement-skill | `feature-discovery` |

Skill the execute flow offers when a story is too thin to implement: `feature-discovery` (default). It runs the `grill` interview and turns the answers into a fuller spec with acceptance criteria. A story a person has not approved yet belongs at `Stage` `Needs refinement`, which keeps it out of the pool without needing a label.

## Areas

One row for each part of the product. Each row becomes the label `area: {name}`, and every issue carries exactly 1 of them: that label is the issue's area, which release notes are grouped by. The table is optional, because areas are opt-in. Delete this section to turn areas off: issues then get no area label, and release notes are one list (the plugin's `references/area-epics.md`).

| Name          | Description                  | Colour   | Epic | Was |
| ------------- | ---------------------------- | -------- | ---- | --- |
| `{area-name}` | {one sentence on what it covers} | `{rrggbb}` |      |     |

`Description` is the label description, so GitHub allows 100 characters at most. Write a `|` in it as `\|`. `Colour` is 6 hex digits. `Epic` is optional and only for a repository that still has area epics from a version before 19.0.0: the number of the area epic this row replaces, which `wf area-backfill` reads. `Was` is optional: the name this area had before a rename. A name must not appear 2 times.

## Release Targets

One row for each thing the project releases separately, such as `mobile` or `web`. Each row becomes the labels `release: {name}` and `released: {name}`.

| Name            | Description                    | Colour     |
| --------------- | ------------------------------ | ---------- |
| `{target-name}` | {one sentence on what ships in it} | `{rrggbb}` |

The same limits apply as for an area. Remove the row if the project has one release only. With at least 1 row, the labels `release: internal` and `released: internal` are added too, for work that ships to nobody outside the team.

## Jev (optional)

| Setting | Value |
| ------- | ----- |
| jev     | `on`  |

Jev is the TypeSafe decision model, an outside service that `wf jev` sends issue text to. Set `off` when the content of this repository must stay on the machine: `wf jev` then answers `unavailable` and each workflow decides without it. With no row, the value is `on`.

## AI Attribution (optional)

| Setting        | Value     |
| -------------- | --------- |
| ai-attribution | `blocked` |

`blocked` makes synergy deny any commit, pull request, issue or comment that holds an AI attribution line, such as `Co-Authored-By: Claude` or "Generated with Claude Code", and tells each session not to add one. `allowed` stops synergy blocking those lines; it does not add them and does not require them. Any other value is blocked, and the denial names it. With no row, the value is `blocked`. Claude Code adds the lines from its own `attribution` setting, so a global setting of empty strings still stops them; a project that wants them can commit Claude Code's `attribution` setting in its `.claude/settings.json`.

## Pre-release test pass (optional)

| Setting                | Value                  |
| ---------------------- | ---------------------- |
| pre-release-test-title | `{title text to find}` |

Remove this section if the project files each device check as its own `[Manual]` issue. Where it is present, a check that only a device or a real browser can answer is added as a checkbox to the one open issue whose title contains the value, instead of becoming an issue of its own (`writing-github-issues` → `references/scope-and-hierarchy.md`). The value is a piece of title text, never an issue number, because the issue changes each release. Say in this section how to add a check and when the pass is closed and replaced.

## Pre-release privacy pass (optional)

| Setting                   | Value                  |
| ------------------------- | ---------------------- |
| pre-release-privacy-title | `{title text to find}` |

Remove this section if the project files each privacy policy publish or store privacy answer as its own `[Manual]` issue. Where it is present, a person's half of a privacy policy change (approving and publishing the wording, confirming the live page, entering the store privacy answers, and a release check that the policy covers something) is added as a checkbox to the one open issue whose title contains the value, instead of becoming an issue of its own (`writing-github-issues` → `references/scope-and-hierarchy.md`). The wording stays a code story, and a decision stays its own issue. The value is a piece of title text, never an issue number, because the issue changes each release. Say in this section how to add a check and when the pass is closed and replaced.

## Session Budget

Target ~100k tokens per session. One story per session, run start-to-finish. Commit and push early so work survives an unexpected end.

## Story Template

Issues should include at minimum: **Context** (what/why), **Requirements** (acceptance criteria + constraints), and optionally **Notes** (dependencies, references, edge cases).

## Project Board (optional)

Informational only. A board is a view for people: group its columns by `Stage` and it shows each issue's state. It is recorded here for them and for GitHub's own "Auto-add to project" workflow, which keeps cards on it. Nothing in the workflow reads a column from it or moves a card on it, so remove this section if the project has no board.

| Setting             | Value      |
| ------------------- | ---------- |
| project-number      | `{n}`      |
| project-title       | `{title}`  |
| project-node-id     | `{id}`     |

## Reference Docs (optional)

Paths to architecture docs or specs consulted for cross-cutting concerns not covered in individual issues.

- `{path/to/doc}`

## Bundled Skills

Available as `/synergy:*`: acceptance-criteria, build, bulk-execute, code-architect, demo, pr-review, ecosystem-setup, execute, feature-discovery, functional-spec, grill, mockup, pr-body, preflight, spec, spec-driven, spec-hardening, support-request, tone, ui-ux, user-facing-communication, user-story, verify-feature, writing-github-issues.
