# Spec: GitHub

Read this when the input is a GitHub issue (step 1), when the spec names issues (step 9), and when the person asks to write the spec to GitHub (step 10 of `skills/spec/SKILL.md`). Use repository issues only, not a project board.

## Check that GitHub is available

Do this check once in a run, before the first `gh` command.

1. The session was told that the repository is on GitHub. If it was told another host, GitHub is not available.
2. Get the owner and the repository from `git remote get-url origin`. Do not guess them.
3. Run `gh auth status`. If the command is not found, or it fails, GitHub is not available.

If a check fails, or a `gh` command later says that you are not signed in, say in 1 line why GitHub is not available, and continue the spec without it, as `skills/spec/SKILL.md` says for each step. Do not try other ways to sign in.

## Rules for every call

- Give the repository to every `gh` command: `--repo {owner}/{repo}`, or the path in `gh api repos/{owner}/{repo}/...`.
- Save each result in the work folder, and use the saved file again. Do not read the same issue twice before a write.
- If GitHub returns a rate limit error, stop. Tell the person. Do not retry in a loop.
- Refer to each issue as number, title and state, for example "#332 — Turn web search on and off in the chat (Open)". Never give a bare number.
- If a hook blocks a write, tell the person what it blocked. Do not look for another way to make the write.

## Read the issue

1 call, at step 1. The REST call also works where GraphQL is blocked:

```bash
gh api repos/{owner}/{repo}/issues/{number} > .claude/work/{slug}/issue-{number}.json
```

Read the file as UTF-8: `title`, `state`, `body` and `labels`.

## Read the titles

At step 9, for each issue that the spec names, get its title and state:

```bash
gh api repos/{owner}/{repo}/issues/{number} --jq '{number, title, state}'
```

If GitHub is not available, use the titles and states that the input or the person gave. List each reference that has no title or state in your reply, so that the person can complete it.

## Write the spec

Do this only when the person asks.

### 1. Find the issue

- **The person names an issue, or the input was an issue:** update it. If you have not read the issue yet, read it by [Read the issue](#read-the-issue).
- **There is no issue:** ask the person whether to create one. If they say no, the spec from step 9 is ready to copy by hand. Stop.
- **Before you create one in Synergy mode,** check that the work is not already filed. When `TYPESAFE_API_KEY` is set, run the `duplicate` check of `skills/jev/SKILL.md` with `--open-issues` and the spec's title and Summary as the subject. A `high` yes means the work is filed: name that issue, and offer to update it instead. Otherwise, search the open issues by 2-3 words from the title: `gh issue list --repo {owner}/{repo} --state open --search "{words}" --json number,title`.

### 2. Make the body file

Write the body to `.claude/work/{slug}/issue-body.md` by `templates/body-file-write.md`. Keep each paragraph and each bullet on 1 line, and keep the Markdown: headings, bullets, tables, bold and code. A link to code stays as the GitHub link from the spec. An issue reference is `#{number} — {title} ({state})`.

- **Generic mode:** everything in `spec.md` after the title, from the Overview to the acceptance criteria.
- **Synergy mode:** map the spec to the story shape of `skills/writing-github-issues/SKILL.md` (its **Story issues** and `references/story-template.md`), in this order. Leave out a section that would be empty.

  | Issue section | From the spec |
  | --- | --- |
  | `## Summary` | The Overview, the Problem and the Goal, in 2-4 plain sentences that stand alone |
  | `## Business rules` | The behaviour sections: 1 `###` sub-heading for each section when there are more than 3, else 1 list. Keep each "(see Examples: {table name})" |
  | `## Examples` | Each signed-off table, with its name in bold and its rule in 1-2 sentences, exactly as in Technical → Examples |
  | `## Changes` | Technical: the decisions and constraints for each area, as bullets |
  | `## Acceptance criteria` | The acceptance criteria |
  | `## Verification` | Each line of the coverage list marked "not tested locally", with its numbered manual test steps |
  | `## Out of scope` | Technical → Out of scope |

  The coverage list stays in `spec.md`: `build` and the reviews read it there.

  **When you update an issue,** follow **Rewriting an existing issue** in `skills/writing-github-issues/SKILL.md`: keep the headings of a repository template that the issue already has, and keep each machine-read marker, such as `## Dependencies`, `## Stories` or `## Architecture`, exactly as it is. When creating, and only then, resolve the repository's issue template by `templates/issue-template-resolution.md`. Where a template applies, use its headings and order, and put the content above under them.

### 3. Choose the fields (Synergy mode)

An issue is written with its fields in the same call, by `wf issue-apply`. Never call `gh issue create` or `gh issue edit` in Synergy mode: an issue made that way has no `Priority`, `Effort`, `Ownership` or `Stage`.

- **`area`:** run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" areas` once. Choose the row whose `description` best covers the work, and use its `name`. When `TYPESAFE_API_KEY` is set, the `area` check of `skills/jev/SKILL.md` can choose it. When the command returns a `count` of 0, the project does not use areas: leave `area` out.
- **`kind`:** `story` for new or changed behaviour, `bug` when the spec fixes behaviour that is wrong now.
- **On an update,** leave out `area` and each field below that the issue already has, so you do not overwrite a value that a person set. Leave out `kind` too when the issue already has a type: with no `field-type`, `wf issue-apply` writes the kind's default `Classification` over the one the issue has. Add a field only when the person changes it at the confirmation, or when `wf issue-apply` exits 22 because the issue has no value for it.
- **`field-priority`:** `Urgent`, `High`, `Medium` or `Low`. Suggest a value with the `priority` check of `skills/jev/SKILL.md` when the key is set, else judge it. The person confirms it in **4. Show the change**.
- **`field-effort`:** from the plan's **Size**: `Low`, `Medium` or `High`. A quick-mode spec has no plan: judge it by the same scale in `references/plan-change.md`, and the person confirms it.
- **`field-ownership`:** `Code agent`. Use `Human` only for a spec that a person must finish, with the `[Manual] ` title prefix and a `## Manual step` section, by `skills/writing-github-issues/SKILL.md`.
- **`field-type`:** the kind-of-change value and each area the work touches, by **Classification** in `skills/writing-github-issues/SKILL.md`, for example `["Enhancement", "Back end"]`.
- **`parent`:** only when the person names a feature, by its issue number. A story needs no parent.
- **`blocked_by`:** only the issues that the spec says must be built first. On an update, leave the key out to keep the edges that the issue has.
- **`state`:** on an update, add `"state": "backlog"` only when the issue's `Stage` is `Needs refinement`, so the pool can offer the specced issue. A `state` always wins, also over `In Progress`, so leave it out in every other case. If you cannot see the stage, ask the person at the confirmation.

### 4. Show the change, and get 1 confirmation

The person saw the spec at step 9, so do not show it again. Show only what changes, 1 line each:

- the issue, as number, title and state, or "new issue";
- the title: the old title and the new title, or "no change";
- the body: "replaced" or "filled". GitHub keeps the old text in the edit history of the issue;
- in Synergy mode: the area, the priority, the effort, the ownership and the classification.

Write after 1 confirmation. In Synergy mode, ask with `AskUserQuestion`, with the suggested priority first, so the person can change it.

### 5. Write

**Synergy mode:** 1 call. Write the spec file `.claude/work/{slug}/issue-spec.json` with the Write tool, with 1 entry. Add `"number"` to update an issue; leave it out to create one. On an update, also leave out each key that **On an update** in step 3 drops.

```json
{"issues": [{"key": "{slug}",
             "number": {number, only to update},
             "title": "{title}",
             "body_file": ".claude/work/{slug}/issue-body.md",
             "kind": "story",
             "area": "{area name}",
             "fields": {"field-priority": "{Urgent|High|Medium|Low}",
                        "field-effort": "{Low|Medium|High}",
                        "field-ownership": "Code agent",
                        "field-type": ["{kind-of-change value}", "{area}"]}}]}
```

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh" issue-apply .claude/work/{slug}/issue-spec.json
```

Read the exit code. **0**: done; the issue number is written back into the spec file. **22**: the spec is wrong, such as a missing field or an unknown area; fix it and run again. **23** or **24**: the issue exists, but some metadata did not land; run the same spec again, which fills only what is missing, and never report the issue as filed while a required field is unset. **21**: the org defines no issue types or fields; say so, and do not file it by hand. **20**: the environment is broken, such as a `ClaudeProject.md` that it cannot read or a failed GitHub call; give its `reason`, and stop.

**Generic mode:** 1 call. The repository has no `ClaudeProject.md`, so `wf issue-apply` cannot run there, and `gh` is the write path. Leave out `--title` when the title does not change:

```bash
gh issue edit {number} --repo {owner}/{repo} --title "{title}" --body-file .claude/work/{slug}/issue-body.md
gh issue create --repo {owner}/{repo} --title "{title}" --body-file .claude/work/{slug}/issue-body.md
```

Leave the assignee and the labels out, unless the person asks for them. If the command fails, stop and tell the person. Do not retry.

### 6. Check the result

`wf issue-apply` reads each write back. In generic mode, read the issue once, and compare the title and the body with the text that you sent, after you remove each `\r`:

```bash
gh api repos/{owner}/{repo}/issues/{number} --jq '{title, body, html_url}'
```

Do not report success from the exit code alone. Write the issue number to `state.md` as the source. Then give the person the link, the issue as number, title and state, and what changed. If a check failed, say which one. Offer the next step: `/synergy:build {slug}` on this machine, or, in Synergy mode, `/synergy:execute {number}` for an agent to build it.
