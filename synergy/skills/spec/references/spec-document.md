# The spec document

Read this at step 9 of `skills/spec/SKILL.md`. It gives the shape of the spec in `spec.md`, the rules for each part, the output format and the checklist. `example.md` (in this folder) shows a full spec. In Synergy mode, `github.md` (in this folder) maps this spec to the issue body.

The spec is a tracker body, so `skills/_shared/body-standard.md` applies: each paragraph and each bullet on 1 unwrapped line, and nothing from its **What never appears in a body**.

## Shape

`spec.md` has this shape. Leave out a section that carries nothing, except the title, Technical and the acceptance criteria.

```
# {Title}

## Overview
## Problem
## Goal
## {1 section for each part of the behaviour}

---

## Technical
### {1 subsection for each area of the change}
### Out of scope
### Examples
### Coverage

## Acceptance criteria
```

## Title

Follow the title rules in `skills/_shared/body-standard.md`: a short sentence that starts with a verb and says what the work adds or changes, in sentence case, with no prefix and no full stop, about 10 words or fewer. These rules replace the `<Area>: <Feature>` title of `functional-spec`. For example: "Turn web search on and off in the chat".

- Name the capability or the screen, as the other issues in the repository do.
- For a bug, say what is wrong now, such as "Dialogs only dim the screen".

## Overview

The Overview is for any reader, not only developers. It says what the work adds and why it matters.

- What the change lets people do, in plain language.
- Who benefits, and how.
- What the work involves, at a high level, with no detail.

Write 1-2 short paragraphs of prose. If the change is visual, say that the mock-ups are attached.

## Functional sections

These sections say what the change does and the rules it follows. They do not say how it is built.

- **Problem.** 2-4 sentences: what does not work today, for whom, and why it matters now. Name the event that showed the problem, if there was one.
- **Goal.** 1-3 sentences: what users can do when the work is done.
- Do not repeat the Overview in Problem or Goal. If the Overview already says all of it, leave that section out.
- **1 section for each part of the behaviour.** Name each section after the concept, the screen or the flow, such as `Versions`, `Admin page: Order History` or `Bulk cancel`. Order the sections as a reader meets the feature.
- **1 rule in each bullet.** Use a nested list for a set of conditions or results.
- When a rule has a table, end its bullet with "(see Examples: {table name})".

Write each rule by **How to write the rules** in `skills/functional-spec/SKILL.md`. Never name a table, class, endpoint, file or migration in these sections.

## Technical

Technical says what a developer must build and the decisions that are already made. It holds the decisions and constraints, not a design. Base it on `plan.md`, at the level of areas, not files.

- Say what to change, how, and in which area of the system, such as "the settings cache" or "the scheduled task host".
- Use short technical bullets, 1-2 sentences each, under a subheading for each area, such as `### API`, `### UI`, `### Data` or `### Scripts`.
- For existing code, give 3 things: where the code is, as a linked term; what it does now, in 1 short clause; and what it must do.
- For new code, say what to build and the decisions that it follows. The rules are already in the behaviour sections. Do not repeat them.
- Do not list files or classes. Do not give migration numbers. The builder chooses them.
- No reasoning chains, and no background on how the current code behaves beyond the 1 short clause.
- Say what to do, not what not to do. Add a "do not" only when a developer would probably do that thing otherwise.
- Keep a specific name or structure only when the spec depends on it: something fixed by an existing system, a contract that another team reads, or a field that is a requirement. Show a JSON structure or a column table only for such a contract.
- For work in several parts, such as a new field, an extraction and a report, use 1 numbered subsection for each part, in the order a developer builds them.
- If Technical has more than about 8 bullets, the work is probably 2 stories. Say so, and offer to split it.

**Out of scope.** 0-3 bullets, only for work that a developer could reasonably think is in scope. Leave the subsection out when nothing qualifies.

**Examples.** 1 entry for each table, by `skills/_shared/rule-examples.md`:

1. The table name in bold, exactly as `state.md` lists it under `Signed-off tables`, and the behaviour section that holds its rule.
2. The rule, in 1-2 plain sentences.
3. The table, in the product's words, with `(new)` on each result that the work adds or changes. When the whole feature is new, leave out the marks and say once that every row is new.

**Coverage.** The coverage list, by `skills/_shared/rule-examples.md`: 1 line for each behaviour rule and each criterion that the input gave, with how it is tested.

Do not repeat the tables in another section.

## Acceptance criteria

The acceptance criteria are test notes for a tester or a stakeholder, who uses the product and does not read the code. Write them in this form:

```
* **Added** {what changed} so that {what it enables}. Test the following:
   * {1 thing to do and confirm}
   * {1 thing to do and confirm}
```

- 1 bullet for each change that a user would notice. Start it with a bold past-tense verb: **Added**, **Updated**, **Changed**, **Fixed** or **Removed**. End it with "Test the following:".
- Each sub-bullet is 1 action in the product and the result to confirm.
- Each step comes from a rule in the behaviour sections. Add no behaviour here.
- Test what the change does. Cover its main behaviours, and the 1 or 2 things that would catch a person out. Do not test what worked before the change.
- When the change reaches many screens or records, name a few as examples, and ask the tester to try several.
- Include an empty state or an error path only when the change is about it, or a person would plainly meet it.
- No code identifiers, unless the person sees them in a config editor. No developer words.
- Do not copy the table rows.
- Keep it as short as the change allows.

## A small config task

A small task with 1 step, such as a config change, can be a title and 1 paragraph, with its acceptance criteria. It has no Overview, no Technical subsections, no tables and no coverage list. It is not work for `build`.

## Writing rules

- Follow `skills/_shared/wording-standard.md`: ASD-STE100 simplified English, British spelling, sentences of 20 words or fewer, 1 point in each sentence.
- No em dashes, except in an issue reference.
- **Bold** the names of systems, components, fields and UI elements at first mention.
- Use `code` format for field values, JSON property names, config values and technical identifiers.
- Explain a product or domain term the first time, if a business reader may not know it.
- No filler, such as "we need to" or "the idea is to". Lead with what is built.

## What never goes in a spec

- A status, draft, date, author, "written by", attribution, "for review" or source line. Start with the title, then the content. This includes a sign-off or `Approved:` line: the sign-off is recorded in `state.md`, not in the spec.
- A "Results to Record" section, a list of unknowns, an item "to confirm", or a step that tells the developer to record or find out something.
- A step in which a person or a team confirms, records, decides or agrees something.
- A statement of who owns a table, a secret, a step or a decision.
- Speculation, such as "it probably does not".
- A point that the interview left open.

If a point is unknown, research it first. Ask the person about what is left, and write the answer as a rule.

## Links and references

**Links to existing code.** When the spec names existing code and the repository is on GitHub, link the term to the file on the default branch. The path stays in the link, not in the text.

1. Get the owner and the repository from `git remote get-url origin`, and the default branch from `git symbolic-ref --short refs/remotes/origin/HEAD`, else `main`.
2. Run `git fetch origin {default branch}` once in the run. If the fetch fails, use the local copy as it is, and say in your reply that the links were checked against a copy that may be old.
3. Check that each file exists: `git cat-file -e origin/{default branch}:{path}`.
4. Link: `https://github.com/{owner}/{repo}/blob/{default branch}/{path}`.
5. If the file does not exist on the default branch, do not link it, and say so in your reply.

On another host, name the area in words, with no link.

**Issue references.** Write each GitHub issue as number, title and state: "#332 — Turn web search on and off in the chat (Open)". GitHub shows `#332` as a link. Never write a bare number or a range of numbers. Get the titles and states by **Read the titles** in `github.md` (in this folder).

## Output format

Show the spec in 2 fenced code blocks, so that the person can copy each part:

1. The title.
2. The body: the Overview to the acceptance criteria. In Synergy mode, the issue body that `github.md` maps.

When a part holds a fenced code block, such as JSON, fence that part with 4 backticks.

## Checklist

Check the spec once against this list, and fix what you find:

- The title follows the body standard: a short sentence that starts with a verb, in sentence case, with no prefix and no full stop.
- The Overview, the Problem and the Goal make sense to a reader who did not see the chat, and do not repeat each other.
- Each rule is testable, appears once and does not contradict another rule.
- Each rule that needs a table has one under Examples. Each table agrees with its rule, has no `?` cell, and has the name that `state.md` lists under `Signed-off tables`.
- The coverage list names every behaviour rule and every criterion that the input gave.
- Technical states no behaviour that a behaviour section does not state. Each decision in it was made by the person or is fixed by an existing system.
- Technical names no file, class or migration number.
- Each acceptance criterion is a step in the product, and comes from a rule.
- Each issue reference has a number, a title and a state.
- Each link to code points to a file that exists on the default branch.
- The spec holds nothing from [What never goes in a spec](#what-never-goes-in-a-spec).
