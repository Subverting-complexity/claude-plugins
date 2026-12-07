# Story Template

Each story is a single-session unit of work for an autonomous agent.

A story is an issue, so it is written the way every other issue is written: open with the actual point, and include only what someone needs to understand the work, make the change and verify it. Prefer a short story over a comprehensive record of the discovery session.

The `writing-github-issues` skill is the full standard and this template is its story shape. Read it before writing stories destined for GitHub.

## The usual shape

Most stories need three sections:

```markdown
## Summary
What this story delivers and why, in 1-3 short paragraphs. The reader
should understand the story from this section alone.

## Changes
What has to change, as outcomes and rules rather than a development
diary or a design. Name an existing file, setting or identifier only
where the builder must hook into it or the value is already fixed.

## Acceptance criteria
- [ ] Specific, verifiable criterion
- [ ] The agent can self-evaluate each one
```

A very small story may be a Summary and acceptance criteria alone.

Write each paragraph on **one single line**. Never hard-wrap prose at 72, 80 or any other column: the tracker reflows markdown to the reader's own width, so wrapping only fixes the breaks where they suit nobody and makes the story painful to edit later.

## Sections to add only when they carry information

Each of these is optional. An empty or obvious one is worse than none, and none of them may repeat what the Summary already said.

| Section | Add it when |
| ------- | ----------- |
| `## Business rules` | Concrete, testable rules the implementer would otherwise guess. Numbered. |
| `## Examples` | A rule could be applied in more than one way, such as a rule with two inputs or a limit. A small table of worked examples, written by `skills/_shared/rule-examples.md`, with `(new)` on each result the story changes. The builder writes them as tests before the code. |
| `## Data model` | Tables or entities created or modified. Markdown table: Column, Type, Description. |
| `## API contract` | Method, path, request and response shape, status codes, auth. |
| `## UI/UX` | Where it appears, the user flow, and the loading, empty, error and success states. |
| `## Edge cases` | Scenarios whose expected behaviour is not obvious. Scenario, then expected behaviour. |
| `## Verification` | Verification needs more than the acceptance criteria convey: a physical device, several environments, a regression check, specific commands. |
| `## Dependencies` | Rarely. A dependency between two issues is a native blocked-by edge, not a sentence; use this section for the *reason*, or for a dependency on something outside GitHub. |
| `## Out of scope` | There is a realistic risk the work expands into something that should stay separate. |
| `## Manual step` | The story cannot be finished by a code agent, including a decision or research a person has to make. Say exactly what has to be done and why. A story with this section also takes the matching title prefix and `Ownership` value — `[Manual] ` with `Human`, `[Browser] ` with `Browser agent` — so it is visible in a list and never picked up by an agent that cannot finish it. Work of the other kind that belongs to a *different* story is that story, linked by a native blocked-by edge. |

Do not reach for these out of habit, and do not add a "Definition of done" section: the acceptance criteria and the project's quality gate already cover it.

A story states the outcome and the rules. It leaves the design to the builder: it does not name the classes, endpoints, entities, commands or components that will be created, and it does not list tables, columns or fields unless a field is itself a requirement. A story that needs a long list of changes to describe is too large, so split it. `skills/_shared/body-standard.md` → **Level of detail** is the rule.

## The one convention the workflow reads

A dependency is a **native blocked-by edge**, written from a spec's `blocked_by` by `wf issue-apply`. Selection skips a story with an open edge, and `wf unblock` releases it when every edge closes. Prose is not parsed, so a `Blocked by #N` sentence with no edge behind it holds nothing back. `wf issue-audit --blockers-only` finds those where the blocker is still open and writes the edges to add.

## What not to include

- How the story was discovered, or which part of the interview produced it.
- Justification for something the Summary already makes obvious.
- File-by-file narration of the intended implementation, or a list of the classes, endpoints and components the builder will create.
- Alternatives, when the approach is already settled. Where it is not settled, keep the uncertainty in the words the discovery used ("this will likely need either...").

A story too vague to implement gets refined, or its stage set to `Needs refinement` so nothing picks it up. Never pad a thin story with invented detail to make it look complete.
