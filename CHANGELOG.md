# Changelog

Notable changes to the plugins in this marketplace. Until 13.0.0 there were two plugins, versioned independently; each older entry says which one it applies to.

See [README.md](README.md#picking-up-a-new-version) for how to pick up a
new version, and why a stale marketplace cache is the usual reason an
update appears to do nothing.

## synergy 22.4.0

- A project can allow AI attribution. Add an `## AI Attribution` section to `ClaudeProject.md` with the row `ai-attribution` set to `allowed`. Then synergy no longer denies a commit, pull request, issue or comment that holds a `Co-Authored-By: Claude` or "Generated with Claude Code" line, and the session start message no longer tells Claude to leave the lines out.
- With no row, no `ClaudeProject.md` or the value `blocked`, nothing changes: the lines stay blocked. Any other value blocks them too, and the denial names the value and the 2 values accepted.
- `allowed` only stops the block. synergy does not add the lines. Claude Code adds them from its own `attribution` setting, so a global setting of empty strings still stops them; a project that wants them can commit that setting in its `.claude/settings.json`.
- `/synergy:setup` asks once whether to allow AI attribution, with No as the default, and writes the row.
- The guard reads the setting only after its text check finds a line, so an ordinary tool call still starts no Python. The session start sentence now comes from a new hook, `hooks/attribution-standard.sh`, which uses bash built-ins only.
- This repository keeps attribution blocked.

## synergy 22.3.0

- `/synergy:bulk-execute 41 43 47` now builds every story you name that can be built, with its open prerequisites, however much effort they add up to. Before 22.3.0 the effort budget of 7 also applied to named stories, so 1 High and 3 Medium stories became a run of 1 story.
- A run is no longer cut for its size when you named the stories. The 6-hour timeout, the API quota and a red quality gate still stop it, and a run that cannot start an agent still stops when its context is nearly full.
- A larger set stays safe to build. `wf bulk-schedule` puts at most 7 stories in one parallel batch, and `wf sibling-pr` and the merged pull request check read up to 100 closing issues of a pull request, where they read 10.
- The budget stays where the run chooses the stories: the open pool, and `--parent`. Every other rule stays, including the split between feature and maintenance pull requests.
- `wf plan-set --issue` returns `budget` as `null`, and its `reason` says there was no budget. The new `--within-budget` flag, on `wf plan-set` and on `/synergy:bulk-execute`, holds named stories to the budget. `/synergy:orchestrate` passes it for a list of stories, so its rounds keep their size.

## synergy 22.2.0

- A `Parked` Epic or Feature no longer holds back the stories under it. Each story's own `Stage` decides whether an agent can take it, so a story at `Backlog`, or with a blank `Stage`, is picked under a `Parked` parent or grandparent. `wf pick`, `wf candidates`, `wf plan-set` and a pick by name all use this rule. Before 22.2.0, a pick by name ignored the parent and the other 3 did not.
- `Parked` on an Epic or Feature is now information for a person. **To stop the work, set each story under it to `Parked`.** In a repository that parked only the parent, its `Backlog` stories enter the pool with this version.
- `wf plan-set` no longer takes a `Parked` story as the prerequisite of a story it chose itself, so a parked story stays out of every automatic set. Naming the story that waits on it still brings it in.

## synergy 22.1.1

- `wf issue-apply --repo owner/name` sets `Stage` in the named repository. Before 22.1.1 the stage step read the blocked-by edges and current stages, removed retired labels, wrote `Stage` and posted the unset-field comment in the repository `ClaudeProject.md` names, so with `--repo` it acted on the issue with the same number in the wrong repository, through GraphQL and through REST alike.

## synergy 22.1.0

- `wf issue-apply` files and updates issues in a session that blocks GraphQL and every `orgs/...` address, such as a Claude Code cloud session. It reads the issue types, field ids and option names from the repository's own issues, and creates the issue and sets its type, Priority, Effort, Ownership, Classification, parent, labels, blocked-by edges and Stage through repository REST addresses. Before 22.1.0 it stopped at the org capability lookup and filed nothing.
- A required field (Priority, Effort, Ownership or Stage) that no issue in the repository carries a value for is named, and nothing is filed, because its id cannot be found without GraphQL or the org addresses.
- A capability record cached by an earlier run where GraphQL worked is not used once GraphQL turns out to be blocked: the spec is checked again against what the repository's issues say, because GraphQL ids are not REST ids.
- The REST field id lookup asks the org's field list last, after the repository's issues, so a field an issue already carries costs no request to an address a cloud session refuses.

## synergy 22.0.0

Breaking: `build` now asks questions and needs a sign-off before it writes code, and `build-spec` is removed.

- There are 2 routes to build. `execute` is the agent route: it takes a GitHub issue to a merged pull request with no person in the loop, as before. `build` is the manual route: the person takes part in the spec, and the run ends at local commits.
- New `spec` skill. It plans 1 story or change and writes its full spec: a planning sub-agent explores the code, the grill interviews the person, `spec-driven` drafts the example tables and the coverage list, the person signs them off, and a final plan names the stubs and the tests. It writes to a GitHub issue only when asked, after 1 confirmation. In a repository with `ClaudeProject.md`, the issue takes the story shape of `writing-github-issues`, and `wf issue-apply` writes its `Priority`, `Effort`, `Ownership`, area and `Classification` in the same call, so `execute` can build it. Elsewhere it uses `gh`, or gives the spec to copy. A quick mode writes the document only.
- `build` is rewritten. It builds from a signed-off spec, and runs `spec` first when there is none. It adds stubs, writes the examples as failing tests, builds, and always runs 2 reviews by fresh `Reviewer` agents in local mode; the second does not see the findings of the first. It runs the quality gate once at the end, or, when no gate is named, compiles the changed projects and runs the tests from the tables. It keeps its state in `.claude/work/{slug}/`, which git ignores, so a new session can resume it in the same checkout. Before 22.0.0, `build` planned with `code-architect` and did not stop for confirmation.
- `build-spec` is removed. `spec` writes the same shape (a functional spec and a Technical section) with examples, a coverage list and acceptance criteria, and it triggers on "build spec".
- `pr-body` reads a `build` work folder when it describes a branch from `build`, and can open or update the pull request when the person asks.
- The `Reviewer` agent's local mode reads a `spec` work folder: its signed-off rows are the contract, and it never changes the spec, the plan or the state file.
- Ported from the `ForzaNet` project skills, made generic.

## synergy 21.12.0

- `spec-driven` and `_shared/rule-examples.md` require a coverage list. A table stays optional for each rule, but every rule and acceptance criterion is in the list, with 1 line for how it is tested: a table and its rows, 1 test with no table and the reason, or not tested locally and the reason. A person sees the list with the tables at sign-off, before any test is written. With no person present, it goes in the pull request body under `## Test plan`. Before this, a build could leave out a rule and nobody saw it.
- `_shared/rule-examples.md` has 2 more table shapes, each with a worked example: data in, data out for ETL and data work, and event and effects for behaviour such as an email, a file or the next pipeline step. An effect is tested with a fake that records each call, made the way the closest existing test makes it.
- A rule that passes through an outside system, such as a database, a queue or a cloud service, goes in plain code that local tests can check, and the code that calls the system stays thin. The coverage list marks the rows that need a real environment, and they get manual test steps from `acceptance-criteria`. Reviews accept those rows without a local test.
- Job 2 of `spec-driven` adds a stub for each new class, function or method before the tests run, with its final name and signature and the language's not-implemented error. A `(new)` row then fails at the rule, not on code that does not compile or a missing method. A `(new)` row that passes against a stub has a test to fix.

## synergy 21.11.0

- `execute` now stops at 2 hours, not 45 minutes. Runs at a high reasoning effort take longer per story, so the 45-minute timeout stopped stories that were nearly done.

## synergy 21.10.0

- `bulk-execute` now stops at 6 hours, not 90 minutes. Runs at a high reasoning effort take longer per story, so the 90-minute timeout dropped stories that the budget had room for.

## synergy 21.9.0

- `user-story`, `functional-spec` and `build-spec` ask about each unclear point before they write, through a `grill` session, and never put an unknown in the story or spec. Ownership, sign-offs from people, teams or departments, and highly technical detail are not in the scope of a story or spec. A story or spec also holds no open questions, no "Results to Record" section and no speculation. A spike states only its question and its checks.
- The `user-story` Technical section uses direct build steps: where the code is, as a link; what it does now; and what it must do. It says what to do, not what not to do. Out of Scope lists only work that a developer would probably pull in by mistake, usually 0 to 3 bullets.
- `_shared/body-standard.md` keeps "likely", "may" and open questions as written, except in a story or a spec, which holds none.

## synergy 21.8.0

- New skill: `build-spec` writes a functional spec, then a short Technical section of decisions and constraints, for a reader who needs both the behaviour and the build decisions in 1 item. It reads `functional-spec` and `user-story` and follows them, and states only the rules that combine them: the Technical section is allowed, each statement goes in 1 part only, and Technical stays at about 8 bullets or fewer.

## synergy 21.7.0

- New skill: `spec-driven` runs spec-driven development in any language and test framework. It gives the rules in a spec worked examples, asks about each case nobody decided, and writes the examples as tests before the code. Rows for today's behaviour pass first, and rows for the new rule fail first, for the reason they state. Its framework table covers pytest, Jest, Vitest, Playwright, Go, JUnit, .NET, RSpec and Gherkin, and it needs no extra library.
- New shared standard: `_shared/rule-examples.md` says when a rule needs examples, how to write them, how to mark what the work changes with `(new)`, and how they become tests. Approved examples are a contract: a builder or reviewer never changes, deletes, skips or loosens a row or its test to make it pass.
- Examples are a default, never a gate. With a person present, `grill`, `feature-discovery`, `functional-spec`, `user-story`, `verify-feature` and `build` settle every open case with the person, and never fill a cell with a guess. `grill` builds the table from the sources and asks about each cell they do not answer. With no person present, `execute`, `bulk-execute` and `orchestrate` never stop for a missing example: the builder writes the rows the story does not give as `derived`, settles a guess by the closest existing behaviour as `assumed`, and lists both in the pull request's `## Test plan`.
- `functional-spec`, `user-story`, `writing-github-issues` and `feature-discovery` add examples to a rule that could be applied in more than one way, unless the person does not want them. `spec-hardening` checks each row against the code. Each row counts as an acceptance criterion. `execute`, `bulk-execute` and `build` write the examples as tests before the code, and the reviews check those tests.

## synergy 21.6.0

- `verify-feature` writes each concern as a short suggestion to the author, such as "I'd remove it", not as a question. Before, its rules opened every comment with a question and asked for the reason behind it, so comments came out long, question-led and hedged. A comment now leads with the finding or the fix, gives one reason at most, and asks a question only when the answer decides the fix. The tone pass changes only the voice, not the form or the length.

## synergy 21.5.0

- New skill: `ui-ux` holds the UI and UX rules for web business apps. A screen shows the exception and keeps the normal case quiet, keeps 1 task on 1 surface, and removes each mark that carries no meaning. It designs a screen, or reviews one and names the rule, the element and the change.
- `mockup` builds by these rules. `execute`, `bulk-execute` and `build` use them when a change touches a web screen, and a review checks that change against them. A break is blocking only when a user cannot finish, loses work, is misled or has no access.
- The research and the blind tests behind the rules are in `docs/ui-ux-research.md`.

## synergy 21.4.0

- `execute`, `bulk-execute` and `orchestrate` now build every story in its own `synergy:Builder` sub-agent. Before, `execute` built its story in the session, and `bulk-execute` used sub-agents only for a batch of two or more stories. When no agent can be started, the session builds the story itself and the final report says so.
- Every sub-agent of these workflows runs on the model and reasoning effort of the session that started it. The Builder and Reviewer agents declare `model: inherit` and no `effort`, and the workflows pass neither.

## synergy 21.0.3

- Fix: `wf pick` no longer returns a story as claimed when it cannot assign it. Before, a failed assignment only printed a warning, so the claim stayed held with nobody assigned. After 4 hours another session took that claim for abandoned and built the same story again, which is the gap `plan-set --claim` closed in 21.0.2. A pick that cannot assign its story now writes no `Stage` at all, so the story keeps the one it had, unassigns it in case the assignment half landed, releases the claim ref and session label, and stops with an `error` that names the story and the reason. It stops rather than tries the next story, because the cause is almost always the account or the network, which the next story would hit too. This covers both the GraphQL assignment and the REST assignment used where GraphQL is blocked. `wf claim --issue N --marker` still keeps its claim when the assignment fails, but it now says so on stderr and reports no marker.

## synergy 21.0.2

- Fix: `wf plan-set --claim` now assigns every claimed story where GraphQL is blocked, as in a Claude Code cloud session. It assigned through GraphQL only, so there each story kept a `session:` label with nobody assigned. After 4 hours another session took that label for abandoned, removed it and built the same story, which is what made a CadenceReader bulk run on 6 November 2026 build 6 stories a second time. The assignment now falls back to the REST assignees route for every story GraphQL did not assign.
- A story that still cannot be assigned is no longer returned as claimed with `assigned: false`. It goes in `dropped` with the reason, its claim is released, and every story in the set that waits on it is dropped and unassigned too. When no story can be assigned, `plan-set` answers `all-blocked`.
- The REST assignment reads the issue GitHub returns. GitHub answers 201 even when it silently drops an assignee it cannot assign, so a missing login is now a failure, not a success. The single-story claim of `pick` uses the same call where GraphQL is blocked, so it now warns about such a failure, but it still keeps the claim.
- `wf drop-story` and `wf block` now unassign through REST where GraphQL is blocked. Before, a cloud story was never assigned, so this did not matter. Now a dropped or blocked story would stay assigned, and the pool leaves out assigned issues, so no later plan would offer it again. `drop-story` also posts its comment through REST there.

## synergy 21.0.1

- Fix: the daily full `board-sync` sweep no longer fails on a repository with more than 2,000 closed issues. It stopped at 40 pages of 50 issues and reported the repository as failed, so CadenceReader (about 3,100 closed issues) was never swept and an issue closed more than a week earlier could keep a stale `Stage`. The cap is now 200 pages, which is 10,000 issues of one state in one repository. The sweep also reads a closed issue's `Stage` only, not its blockers, pull requests, assignees or cards, because a closed issue is `Done` or it is not. This makes the sweep lighter, and a closed issue with more than 50 blockers is no longer skipped.
- The daily sweep now reads closed issues updated in the last 60 days (`--closed-days 60`), not all history, so it ignores the old ones that already have the right `Stage`. The hourly run still reads 7 days. A manual dispatch of `Board sync` still reads every closed issue, for a one-off full correction.

## synergy 21.0.0

- Breaking: the `walkthrough-mockup` skill is renamed `demo`, because it builds an explainer, not a mock-up. Use `/synergy:demo`. It no longer adds a `Mock-up · test data` banner; it adds a banner only when the person asks. Its files are named `<yyyy-mm-dd> <Subject> Demo v<x.y>.html`.
- A new `mockup` skill runs a grooming session on the UI, UX, feel and functionality of an existing or designed system, then builds a clickable mock-up that looks exactly like the product. The grooming is a `grill` interview with a coverage list in `references/grooming.md`: purpose, users and tasks, screens, flows, look and feel, content, functionality, states, feedback, sizes, accessibility and open points. It ends with a short brief that the person confirms before the build.
- For an existing system, the mock-up takes its colours, type, spacing, components and words from the codebase, so a user cannot tell it from the real product outside the change. Every visible control works, every agreed state can be reached, and a review panel, closed by default, links to each screen and state.
- The mock-up is one standalone `.html` file that works with no network, never a hosted page. It names no AI tool anywhere, including comments and metadata, uses invented data, and has no banner or tag that marks it as a mock-up unless the person asks for one. `references/verification.md` holds the checks: script syntax, duplicate ids, outside requests, screenshots of each screen and state at each size, a click test of each flow, and a search for banned words and names.
- The every-chat budget goes from 1520 to 1560 for the new skill's description.

## synergy 20.10.0

- A new `walkthrough-mockup` skill builds a one-screen, interactive HTML walkthrough that explains a system or a proposal to business readers. The skill describes the feeling such a page must have (premium and calm, visual first, one idea per step, motion that shows the flow, everything explorable, one screen, accessible) and has each mock-up choose its own palette, type, layout and diagram style, so 2 mock-ups do not look like copies.
- `references/example-dark-system-walkthrough.html` is 1 worked example with invented data, to study and borrow techniques from, not to copy. A menu of components lists what each is good for. `references/patterns.md` holds the layout, navigation, motion and accessibility rules, and `references/verification.md` the checks: a script syntax check, a duplicate id check, headless browser screenshots of every step at 2 sizes, an optional click test, and a search for banned words and names.
- The page is a plain `.html` file that anyone can open, never a hosted page. It uses invented data, names no AI tool, keeps a `Mock-up · test data` banner unless the person asks to remove it, and shows open points as open.

## synergy 20.9.0

- A claim no longer loses to a `session:` label that a crashed run left on an issue. The old label came first for ever, so every later run answered "claimed by another run" until someone ran `claim-reap`. Now a label counts as stale when the issue is open, nobody is assigned to it, and the label is 4 hours old or more. The claim takes it off and goes on. A live claim is assigned within moments, so it is never stale. A pull request, a closed issue, an assigned issue, a younger label and a label whose age cannot be read keep their old behaviour.
- `plan-set` (and so `bulk-execute` and `orchestrate`) no longer limits a set to stories one `Priority` level apart. The set is still taken in priority order, so urgent work leads, and a lower-priority story joins when it fits the effort budget and the two-group limit. Before this, one High story and several Low stories could leave the budget unfilled.

## synergy 20.8.0

- `execute`, `bulk-execute` and `build` now run the quality gate command from `ClaudeProject.md` as written, and add no full test suite beside it. A project whose remote CI run checks everything, nightly or on the pull request, can scope its gate to the change: lint and format the changed files, and run the tests related to them. Before, `bulk-execute` and `build` asked for the full gate or the full suite at the end of every run, and several runs at the same time used most of a machine's memory.
- `build` with no quality gate configured runs the linter, the type check and the tests for the changed areas when a remote CI run checks everything, and the full suite only when none does. Its report says whether the gate checked the whole project or only the changed areas.
- The `ClaudeProject.md` template, the specification and the setup questions say that the gate command can be scoped to the change when a remote CI run checks everything.

## synergy 20.7.3

- The plugin description in `plugin.json` and the marketplace manifest now says that `synergy` runs in a Claude Code cloud session: `wf` falls back to REST where GraphQL is blocked, and a claim is a `session:` label where claim refs are refused. The description had not changed since 20.2.0.

## synergy 20.7.2

- `wf scratch-clean` now deletes `.claude/release-notes-comment.md`, the file a run writes the release notes comment to before posting it on the pull request, and `wf` lists it in the clone's ignore block. Before, the file was neither deleted nor ignored, so every `wf exit-cleanup` after a run that posted notes reported the worktree `dirty` with this file left over, and the run had to discard it by hand with `wf tree-clean`.

## synergy 20.7.1

- Releasing a claim held by a claim ref now removes the session label that claim added, even when the session id changed in between, such as after `/clear`. Before, the release removed the label of the new id, which was not on the item. GitHub answered 404, the release reported success, and the old `session:` label stayed on the open issue or pull request, so every later claim on it lost until `wf claim-reap` judged the label stale. A ref claim now records its label's id in `.claude/claim-<target>.session`, beside its marker, and the release removes that label. A claim held by the label alone already worked this way.

## synergy 20.7.0

- Cloud and local sessions now see each other's claims. Every claim adds the label `session: <guid>` to the issue or pull request, where the GUID names the Claude session, so a cloud run skips a story a local run holds and a local run skips one a cloud run holds. Before, each kind of session checked only its own kind of claim, and every session signs in as the same login, so a cloud run and a local run could take the same story.
- Where the claim ref push works, the ref stays the primary lock and the label goes beside it. In a session that refuses claim refs, such as a Claude Code cloud session, the label is the only lock, and the run reads the claim ref first, so a story a local run holds is taken.
- When 2 sessions label the same story at the same moment, the session whose label was added first keeps it, and the other removes its label and walks on.
- Every run and every Builder in one Claude session shares the GUID, so a second run in the same session treats the first run's claims as its own.
- The label replaces the assignment as the cloud lock that 20.6.0 added. `wf` still assigns a picked story, so GitHub shows who works on it, but the assignment no longer decides who holds the claim.
- The GUID is the Claude Code session's own id. A new `SessionStart` hook reads the `session_id` Claude Code passes it and makes it available to `wf`, so every run and every Builder in one session uses the same label. Without it, `wf` falls back to a random GUID.
- Releasing a claim, such as when a run drops, refines or blocks a story or exits without building it, removes the label from that issue or pull request only. A label that could not be removed fails the release, so a re-run takes it off.
- A closed, completed issue and a merged pull request keep their session label for good, as the record of the session that built them. `handoff` leaves the label on the issue it hands to review, and `wf pick --issue N` takes it off an issue whose pull request closed without merging.
- `wf claim-reap` frees a crashed claim by taking every `session:` label off the open story, so it can be claimed again, and reaps a crashed cloud claim held by its label alone on the same evidence it uses for a claim ref. It deletes a `session:` repository label only when no issue or pull request, open or closed, carries it.

## synergy 20.6.0

- `wf` now claims stories in a session that refuses claim refs, such as a Claude Code cloud session. There, every push to `refs/claims/` and every write to the REST git data API answers HTTP 403, so `wf pick` could not claim anything and `execute` could not run. When a claim push is refused with 403, `wf` claims through an issue assignment instead: it assigns the run's login through the REST issues API, reads the assignees back, and goes on only when that login is the only one. A story already assigned to another login is not claimed.
- The review claim that `handoff` and `claim --pr` take on a pull request falls back the same way. `exit-cleanup`, `claim-release`, `drop-story`, `refine` and `block` release an assignment claim by removing the assignment. `handoff` releases the issue claim and leaves the issue assigned through review, as it does after releasing a claim ref.
- An assignment names only the GitHub login, so two sessions run by the same person on the same pool at the same moment can take the same story. `wf` says so once, in the line it prints when it falls back.
- `WF_CLAIM_REFS=off` starts a run on assignment claims without trying a push.
- Where the claim ref push works, nothing changes.

## synergy 20.5.1

- `wf pick --issue N` now resets an issue whose pull request was closed without merging in a session that blocks GraphQL, such as a Claude Code cloud session. Before, the read of closed pull requests failed there, so the issue stayed assigned or `In Review` and the pick refused it. On REST, `wf` reads the newest thousand closed pull requests and finds the ones that close the issue from the closing keywords in their bodies, then removes the assignees and posts the reset comment through REST.
- A merged pull request still never counts as abandoned on REST: `wf` reads a closed pull request as merged when GitHub records a merge time for it.
- With GraphQL available, nothing changes.

## synergy 20.5.0

- `wf post-merge` now settles a merge in a session that blocks GraphQL, such as a Claude Code cloud session. Before, it could not read the merged pull request or write anything, and the agent closed the issues and set their fields by hand through REST. Once a run has switched to REST, `post-merge` closes each issue the pull request closes, sets its `Stage` to Done, writes its release notes fields, closes a Feature or Epic the merge finished, and releases the issues that waited on them, as it does on GraphQL.
- Each field `post-merge` writes through REST is read back from GitHub's answer. When GitHub does not store the release notes, `post-merge` reports it and still sets `Stage` to Done. Before, the REST `Stage` write dropped the release notes and still reported success.
- REST has no list of the issues a pull request closes, so `post-merge` reads the closing keywords in the pull request body. An issue linked to the pull request by hand, with no keyword, is not settled unless the caller names it with `--issue`.
- `settle-merged` lists the merged pull requests through REST too. On REST, the unblock sweep does not report blocked issues whose blocker merged a pull request that closed nothing (`partials`).
- With GraphQL available, nothing changes.

## synergy 20.4.0

- `wf` now opens, finds and labels pull requests in a session that blocks GraphQL, such as a Claude Code cloud session. `gh pr create`, `gh pr view`, `gh pr list`, `gh pr edit` and `gh pr checkout` all read through GraphQL inside `gh`, so before this they failed there, and the agent opened, labelled and merged its pull requests by hand. Once a run has switched to REST, `pr-create` opens the pull request through REST with the same title, body and base, flags a possible duplicate, and reads the stored body back.
- `review-next` and `update-next` read the same pool through REST and pick the same pull request as the GraphQL path, and `review-next --checkout` fetches and checks out the branch with `git`. The REST read costs two requests for each open pull request that is not a draft, because REST lists comments and reviews on their own.
- `review-finish`, `handoff`, `claim --pr` and `exit-cleanup` add and move the review labels through REST. A missing review label is created with its colour and description before it goes on, as it is today.
- `sibling-pr` reads the closing keywords in each open pull request body, because REST has no list of the issues a pull request closes. An issue linked to a pull request by hand, with no keyword, is not seen.
- With GraphQL available, nothing changes. Settling issues after a merge (`post-merge`) does not have a REST path yet.

## synergy 20.3.0

- `wf` now works in a session that blocks GraphQL, such as a Claude Code cloud session, which answers every GraphQL request with HTTP 403 while the REST API still works. Before, every `wf` step failed there, and the agent picked the story and set its `Stage` by hand through REST, outside the checks `wf` makes. The first 403 from GraphQL switches the rest of the run to REST, and `wf` prints one line to say so, because the REST path takes more requests. Set `WF_GRAPHQL=off` to start a run on REST.
- On REST, `wf pick` reads the same pool and picks the same story: the open issues oldest first, with their field values, type, parent, open sub-issues, blocked-by edges and the open pull requests that close them. GitHub's REST API has no list of the issues a pull request closes, so `wf` reads the closing keywords in each pull request body, as GitHub does. The claim, the assignment, the `Stage` write and the comments on issues passed over all go through REST, and `pick --issue`, `stage-set` and `refine` work the same way.
- A `Stage` write through REST is read back from GitHub's answer, so a write that GitHub took but did not store is reported. The REST write needs the field's REST id, which `wf` finds without the org endpoint when that is refused too: from the issues it has already read, from the id a past run kept, from the issue being written, from the org field list, and last from the recently updated issues.
- Opening and listing pull requests and settling issues after a merge do not have a REST path yet.

## synergy 20.2.1

- A claim push now sends 2 small objects instead of the whole project. `wf` built each claim commit on the project's tree with no parent, so git could not tell that GitHub already had the tree and sent every object in it, about 16 MB a claim in a large repository. A bulk run claims all its stories at once, and GitHub rejected some of those pushes at random, which released the whole set. The claim commit is now built on the empty tree, still with no parent, so it can never carry unpushed local commits. Its message is unchanged.

## synergy 20.2.0

- `verify-feature` and the review that `build` runs now use one shared checklist, `_shared/review-checklist.md`. Before, the two checklists had drifted apart, and the `build` reviewer did not check modularity, extensibility or conventions.
- The checklist reads past the diff: the whole function or class around each change, the code that feeds it and uses it, the other parts of the system that handle the same data, and the project documentation the change touches. It uses Graphify for this when the project has it.
- The checklist gives more weight to robustness: what the code does when a dependency fails, rather than a list of every possible input.
- Each finding is checked again against the code before it is reported or fixed, and dropped if the code shows it is wrong.
- `verify-feature` reads the files of the pull request or named branch under review. Before, it read them from the working tree, which can hold a different branch. It also finds a linked issue from `Fixes` and `Resolves`, not only `Closes`.
- `build` runs only the tests related to the change while it works, and the full quality gate once, at the very end, after the review. It sorts each failing test as caused by the change (fixed), already failing, a local problem such as a missing service or credential, or unclear, and names the ones it did not fix in the report. Before it commits, it checks that no test was deleted, skipped or loosened to make it pass, and that each acceptance criterion has a test. The `build` reviewer also runs only the related tests.
- `build`, `verify-feature` and the local review judge a story's acceptance criteria before they use them, by the new `_shared/judging-acceptance-criteria.md`. When the criteria are missing, vague, cover only the success path or leave part of the story out, the run writes the missing ones from the story and the codebase, marks them as derived, and uses the full set. A criterion that would be a guess becomes a question.
- New `_shared/codebase-patterns.md` says how to match a codebase's standards: enforced rules first, then stated rules, then the closest existing example of the same kind of code, then the code in the same folder. The coding method follows it, and the `build` plan names the example each new file or unit follows. Where the codebase has two patterns, new code follows the newer one. The review checklist compares each new unit with its example, and a pattern finding must name the rule or the example it departs from, or it is dropped as taste.
- The coding method that `build`, `execute` and `bulk-execute` follow now says to run the formatter and linter on the changed files when they can run on single files, and to read the related parts of the system and their documentation, to keep each unit to one job, to reuse existing functions, to start a bug fix with a failing test, and to decide what happens when each call fails.

## synergy 20.1.1

- The plugin description in `plugin.json` and the marketplace manifest no longer mentions the destination checks that 20.0.0 removed.

## synergy 20.1.0

- `verify-feature` writes each concern and nitpick as a question or a request to the author, not an instruction: "Can we catch `TwilioException` here?", "How will the key get into Production?". It adds a reason only when the author cannot see it, and does not explain the author's own code. These comments are exempt from the plain-English style rules for replies. Review findings that an agent reads keep their detailed format.

## synergy 20.0.0

- The plugin no longer checks where a tool call writes. A write to Azure DevOps, GitLab or Bitbucket no longer asks, and `~/.claude/synergy/github-allowlist.json` is no longer read. Keep those rules in a guard on your machine. You can delete the allowlist file.
- The PreToolUse hook is now `hooks/attribution-guard.sh`. It denies AI attribution as before, and starts Python only for a call whose text holds an attribution line.

## synergy 19.8.0

- `wf start` no longer discards uncommitted work. On the story branch it changes nothing. In a checkout that is not a new worktree, a dirty tree makes it stop with `dirty` and list the paths. `build` now cleans only the paths its own run created.
- The `Builder` and `Reviewer` agents and the `pr-review` skill allow every command their flows run, so an unattended run does not stop at a permission prompt. A new check in `lint-skills.sh` fails when a flow runs a command its agent or skill does not allow.
- `wf` commands report `partial` (exit 24) when one of their writes fails: `close_resolved`, `post-merge`, `refine`, `handoff` and `claim-reap`. `close_resolved` sets `Done` only after the issue closes. An unexpected exception gives an `error` result with exit 20, and a `ClaudeProject.md` that does not parse is a critical preflight finding.

## synergy 19.7.0

- Areas are opt-in. A project turns them on with an `## Areas` table in `ClaudeProject.md`. A project with no table passes preflight, files issues with no area label, and gets release notes in one list.
- Preflight reports `areas-table` only for a repository with no table that still has area epics from a version before 19.0.0, and then as a warning, not a critical finding.
- `/synergy:setup` asks whether the project uses areas, with no as the default, and writes the table only on a yes.

## synergy 19.6.0

- `/synergy:build` now reviews its own work. After the commit, a review agent in a fresh context reads the commits from the run, fixes the Blocking findings and Quick fixes, and commits the fixes on the same branch. A second agent reviews those fixes only when they were substantial. Nothing is pushed, no pull request is opened, and no status is set anywhere.
- `build` accepts a story as well as a task: pasted text, a file, or a story from another tracker.
- The `Reviewer` agent has a local mode for this. It calls no `gh` command, never pushes, and leaves files that were dirty before the run alone.
- Say "no review" to skip the review step.

## synergy 19.5.0

- AI attribution is not allowed. `forge-guard.sh` denies a commit, a `gh` or `hub` call, or an MCP write whose text holds `Co-Authored-By: Claude`, `Generated with Claude Code` or `noreply@anthropic.com`, and the denial tells the run to remove the line. Claude Code adds those lines by default, so a session that followed its default was writing them.
- The session start message tells Claude not to add attribution, so a run does not have to hit the denial first.
- The pull request review comment footer no longer ends with `🤖 Reviewed with Claude Code`. The `Reviewed at <SHA>` line, which later runs read, is unchanged.
- Nothing here can change Claude Code's own setting. To stop it adding the lines at all, set `attribution` to `{"commit": "", "pr": ""}` in `~/.claude/settings.json`.

## synergy 19.4.0

- `verify-feature` writes a shorter report that a junior developer can follow. It has four parts: a summary, a verdict, the concerns and the nitpicks. Each concern and nitpick is the file and line, then the suggested fix and what goes wrong if the code stays as it is.
- The report says each thing once. The list of what the change touches, the checklist of acceptance criteria and the closing list of next steps are gone; a criterion that is not met appears as a concern.
- A comment no longer gives the history of the code, the list of files to edit, a severity or category label, or the size of the fix. Where the story does not mention something, the report suggests the fix and does not ask whether the gap was deliberate.

## synergy 19.3.0

- Pull request descriptions and stories now say what the work does, not what is in the diff. `_shared/body-standard.md` has a new **Level of detail** section: describe by capability, count instead of listing identifiers, keep rules and decisions, drop mechanics, and keep a pull request or story to a handful of bullets.
- A story states the outcome and the rules, and leaves the design to the builder. It no longer names the classes, endpoints, entities or components the builder will create, and `user-story` offers to split a story whose Technical section runs past about 8 bullets.
- The new section adds about 330 tokens to every run of a workflow that writes a body, so the CI load budgets for `execute`, `bulk-execute`, `build`, `setup` and the pull request review path rise to match.
- The `pr-body` examples and the component format drop long lists of class and method names, and `pr-body` has a new worked example of a large change written by capability.

## synergy 19.2.0

- `wf quota` now shows how it reaches the budget for the day. `week.budget_basis` writes the sum in words: the percent of the weekly limit left when the day started, the days left (today counts as a whole day), the share, and the budget.
- `wf quota` now says where the start of the day came from. `week.day_start_source` is `stored` (an earlier check of the same day stored it, so it is exact), `first_check` (this check stored it) or `estimate` (a `--no-record` check with nothing stored). For the last two, `week.day_start_note` says how many hours of the day came before the reading, because use of the plan in those hours is not counted in `used_today` and the room left may be overstated. `week.day_started_at` gives the time the day began.
- The `orchestrate` skill says that today counts as a whole day, tells the run to say so when the start of the day is not stored, and tells a dry run to report the sum and the note.

## synergy 19.1.0

- `grill` now continues until no weak point of the plan is left. After each round of questions it reads the decisions as a whole, lists every point that is still weak, and asks about those. It closes when that sweep finds nothing. A point leaves the list only when the user answers it, a source settles it, or the user chooses to leave it and says why.
- A batch of questions is no longer held to 4. `grill` asks every question that is ready in one turn, across topics when the answers do not depend on each other. `AskUserQuestion` takes 4 questions in a call, so a larger batch goes as several calls, one straight after the other.
- The **Still shaky** part of the recap now lists only the points not cleared when the user stopped the interview early. It is empty after a grill that ran to the end.

## synergy 19.0.0

**Breaking. Do this before you take this version.** A repository that has no `## Areas` table in `ClaudeProject.md` fails preflight with `areas-table`, so `execute`, `bulk-execute` and `pr-review` do not start.

- A repository with area epics (an open `Epic` whose `Stage` is `Area`): on 18.16.0 or 18.17.0, write the `## Areas` table with the number of each area epic in the `Epic` column, run `wf labels-ensure`, then `wf area-backfill --dry-run` and `wf area-backfill`. `synergy/references/area-epics.md` gives the steps. The command is still in 19.0.0, so the move can also be done after the update, and the preflight finding names it.
- A repository that never had area epics: agree the areas with a person, write the table (`/synergy:setup` asks for the rows), and run `wf labels-ensure`.
- A release script that reads an issue's area from its parent chain must read the `area: {name}` label instead.
- A script that reads `wf areas` must read the new output, below.

What changed:

- An issue's area is its 1 `area: {name}` label and nothing else. Area epics are removed, because GitHub allows a parent at most 100 sub-issues and an area epic that reached 100 refused new issues.
- No issue needs a parent. `wf issue-apply` and `wf issue-audit` accept a `User Story`, `Bug` or `Feature` with no parent. A parent that is given must still have the correct type.
- `wf areas` prints the rows of the Areas table as `areas`, each with `name`, `description` and `label`, and makes no GitHub request. The `rows` key and the list of epics are gone. `wf areas --issue N` reads only the labels of issue N, and gives `area: null` with a `reason` for no area label, more than 1, or a label that names no row.
- `wf issue-audit` reports `no-area-label` and `many-area-labels` in place of `no-area`, and proposes `area: TODO`.
- Preflight's `areas-table` (critical) replaces `area-epics` (warning). It is skipped offline.
- The `Stage` field needs 8 options, not 9. `Area` is no longer a stage, `stage-area` is not a purpose key, and `"state": "area"` in a spec is refused.
- An epic still at `Stage` `Area` is an ordinary `Epic`. It is not in the pool, `wf board-sync` leaves its stage, and `wf post-merge` closes it when its last sub-issue closes. The `preflight --fix` sweep leaves an epic at `Stage` `Area` out of the finished containers, so it does not close one directly before the move. `post-merge` no longer reports `skipped_areas`.
- `/synergy:setup` asks for the areas and writes the table. `report-issue`, `feature-discovery` and `writing-github-issues` choose an area and no area parent.
- The workflow puts 2 kinds of label on an issue, `area:` and `release:`, and the documents that said it puts none now say so.

## synergy 18.17.0

- A merged pull request now leaves each issue it closes with a `release: {target}` label for each release target its work ships in, so a release script can tell what waits for a mobile, web or backend release. `wf post-merge` adds the labels. It adds `release: internal` when no target applies, and it never removes a release label.
- The targets are decided before the merge, where `execute` and `bulk-execute` write the release notes. New `wf release-targets --pr N` command returns, for each issue the pull request closes, the folders its work touched, the targets the Jev `target` check is sure of, and the targets the agent decides. In a bulk pull request each story gets the paths of its own commits, matched by the `(#N)` that ends the commit's first line. With `TYPESAFE_API_KEY` unset, or Jev off, the agent decides every target and nothing stops.
- The targets go in the release-notes file and the release-notes comment on the pull request, as a `targets` list for each issue. An issue can have more than 1 target.
- `wf settle-merged` treats a closed issue with no `release:` label as unsettled, so a merge from the queue or by a person gets its labels at the next run. A merged pull request with no targets on it is listed under `needs_targets`, and the run decides them. After a repository adds a Release Targets table, the next run lists its recent merged pull requests there once.
- New `synergy/references/release-labels.md` is the contract for a project's release script: an issue waits for a target while it is closed, has `release: {target}` and lacks `released: {target}`. The script adds `released: {target}` and writes `Shipped in version`.
- A repository with no row in its Release Targets table sets no release label and merges as before.

## synergy 18.16.0

- Every issue now gets exactly 1 area label, so release notes can place it without a parent. A spec entry for `wf issue-apply` takes an `area` key that holds a name from the Areas table in `ClaudeProject.md`, and the command writes the `area: {name}` label with the issue. A name the table does not have is refused, and so is an `area:` name in `labels`.
- In a repository with an Areas table, `wf issue-apply` refuses a new entry that has no `area`, with exit 22, before it writes anything. An area epic needs none. A repository with no table works as before.
- An update that names another area adds the new label and removes the old one in one call, so a correction never leaves 2. The read-back fails with exit 23 unless the issue holds exactly that 1 area label.
- New `wf area-set` command gives a picked issue its area label when it has none. `execute` and `bulk-execute` run it on each story they claim, before the build starts, and name the area in the final report. With `TYPESAFE_API_KEY` set it asks the Jev `area` check and writes a `high` answer. In every other case it returns the table rows and the agent chooses one.
- `wf areas` now also returns `rows`, the Areas table. `report-issue`, `feature-discovery` and `writing-github-issues` choose the area from those rows and pass it as `area`.
- `wf issue-apply` now matches label names without case and reads every label in a repository that has more than 100.
- New `wf area-backfill` command reads every issue of the repository, open and closed, resolves each to the area epic above it in its parent chain, and adds the `area: {name}` label that the `epic` column of the Areas table gives that epic. An issue that already carries an area label is skipped, so a second run writes nothing and a run that failed part way can be started again.
- `area-backfill` stops before any write, with `status: refused` and exit 22, when an area epic has no row, a row names an epic that is not an area epic (a closed `Epic` a row names counts as one, whatever its `Stage`), two rows name one epic, or a label does not exist. It reports each issue that resolves to no area by number and title and writes nothing to it.
- `area-backfill --dry-run` prints the counts per area and writes nothing, and the GitHub guard treats it as a read. `area-backfill --close-epics` closes the area epics only in a run whose read found no issue left to label, and leaves the parent links and the `Stage`.
- The `area-backfill` read starts at 100 issues a page and halves the page on a GraphQL resource-limit error, down to 5.

## synergy 18.14.0

- `orchestrate` now reads the Claude plan limits before the first round and after every round, and starts a round only when it is expected to fit. Three checks must pass: the 5-hour limit stays at or below 85%, the weekly limit stays at or below 90%, and the day stays inside its budget. The budget for a day is what was left of the weekly limit when the day started, divided by the days left in the week, times `--daily-share` (100 by default). With 30% used after 3 days, 70% is left for 4 days, so the budget is 17.5% a day, and a share of 40 lets a run use 7%. A day is 24 hours counted from the weekly reset. The cost of a round is a reserve (15% of the 5-hour limit, 3% of the weekly limit) until one round has run, then the measured rise of the last round.
- At a limit the run stops and names the time it can continue. With `--on-limit wait` it pauses until then, unless the pause is longer than `--max-wait-hours` (5).
- Every setting has a default. On first use `orchestrate` asks whether the person wants the defaults or their own settings, and writes the answer to `~/.claude/synergy/quota.json`, so it asks once. A flag overrides the file.
- `orchestrate --dry-run` shows the ledger, the plan limit decision with its figures and the task the first round would get. It starts no agent, asks nothing and changes nothing.
- New `wf quota` command makes the decision from a reading the caller passes in, and `wf quota --save` writes the settings file. The reading comes from the Claude desktop app's usage tool. A session without it, such as the terminal CLI, cannot read the limits: the run then continues and says so, or stops with `--on-unknown stop`.

## synergy 18.13.1

- `wf plan-set`, `wf pick`, `wf candidates` and `wf unblock` now recover when GitHub still answers "Resource limits for this query exceeded" at 50 issues a page. They halve the page and ask for the same page again, down to 5 issues, and keep the smaller size for the pages that follow. No issue is skipped or read twice. Before, a repository with enough sub-issues and blockers could still stop the whole read. The read still covers at most 2000 open issues.

## synergy 18.13.0

- New `orchestrate` skill, run as `/synergy:orchestrate`. It runs `bulk-execute` in rounds over an Epic or Feature (`--parent`), a list of stories, or the open pool. It starts one `synergy:Builder` agent per round and never two at once. After each round it checks the reported merges and closed stories against GitHub, and it keeps a ledger of every story as waiting, built, merged, dropped or excluded. It stops when a round claims nothing, a pull request does not merge, the quality gate fails, the API quota falls below 300, the round limit (5 by default) is reached, or the same story is dropped in 2 rounds. The final report gives the outcome, a table of stories and pull requests, what needs a person, and why the run stopped.
- The `synergy:Builder` agent now has a third job: it runs `/synergy:bulk-execute` when the prompt says to, instead of `/synergy:execute`.

## synergy 18.11.0

- A workflow that no pull request starts is no longer counted as a CI pipeline. `bypass-ci-when-no-pipeline` needs zero active pipeline workflows, and `bypass-ci-on-billing-failure` needs at least one. Both used to count every active workflow under `.github/workflows/`, so a scheduled health check or billing check made a project with CI switched off look as if it had a pipeline. The merge then paused at the no-checks guard for a check that was never coming. Now only a workflow whose `on:` lists `pull_request`, `pull_request_target`, `push`, `merge_group` or `workflow_run` counts. A workflow with only `schedule`, `workflow_dispatch` or similar triggers is skipped. A file that cannot be read, or an `on:` that cannot be understood, still counts, which keeps the stricter behaviour.
- `wf preflight` applies the same rule when it checks `bypass-ci-when-no-pipeline`. It reads each workflow file from the default branch. The definition is in `auto-merge.md`, under "Counting workflows", and `ci-bypass.md`, the config guide and the template point to it.

## synergy 18.10.2

- `wf plan-set`, `wf pick`, `wf candidates` and `wf unblock` no longer fail with "Resource limits for this query exceeded". They read the open issues 100 at a time, with each issue's labels, field values, sub-issues, blockers and linked pull requests. GitHub rejected that page with `RESOURCE_LIMITS_EXCEEDED` on every issue, even in a repository with 153 open issues. They now read 50 at a time. The most they read in all is still 2000 open issues.

## synergy 18.10.1

- `wf preflight` and `wf config-audit` no longer crash on Windows when the plugin and the project are on different drives, for example the plugin cache on `C:` and the project on `Z:`. A plugin file that has no path relative to the project is named by its absolute path instead.
- When `wf preflight` exits with any code other than 0 or 26, the preflight skill now says plainly that the checks did not run. Before, a crash read as "nothing blocks", so no preflight check ran in any project on another drive.

## synergy 18.10.0

- A new issue is never filed as `Parked`. `wf issue-apply` refuses a create that asks for `"state": "parked"` (exit 22), and `feature-discovery` and `report-issue` no longer offer it. A feature or story that cannot be built now is still filed at `Backlog`, or at `Blocked` when a `blocked_by` edge says what it waits on. `Parked` stays available on an update, for work a person sets aside.
- `"state": "backlog"` on an update puts a `Parked` or `Needs refinement` issue back in the pool. This already worked; the spec reference and the creation instructions now say so.

## synergy 18.9.0

- Replies, progress notes and questions are now written in ASD-STE100 Simplified Technical English, about 80% of the way: one idea per sentence, active voice, the simplest exact word, one word for one thing, and the condition before the action. The rules live once, in `user-facing-communication`, which every skill, command and agent already cites, and the `SessionStart` message repeats them so a plain question gets the style too. Text in the user's voice (`tone`) and the body of an issue or pull request are not changed. `lint-skills.sh` fails if the skill or the hook drops the style.
- The target-project `CLAUDE.md` template carries a one-line version of the same rule.

## synergy 18.8.0

- New `wf worktree-reap` removes the finished `agent-*` worktrees of a clone, and `exit-cleanup` runs it at the end of every run. The harness makes one worktree per subagent and removes it only in its own sweep (30 days by default), so a project that installs dependencies in each one piled up gigabytes between sweeps. A run cannot delete the worktree it is standing in, so each run now removes the ones before it. A worktree is removed only when it is not the current one, is not locked, has been idle for six hours, has no uncommitted or untracked-and-unignored file, and, on a detached HEAD, has a branch or tag holding its commit. Its branch stays. Symlinks and junctions inside it (the harness links `node_modules`) are unlinked first, so a delete never reaches the shared install. `--dry-run`, `--min-age-hours` and `--pattern` are the options; a person's named session worktrees are left alone unless a pattern names them.
- `docs/worktree-config.md` no longer recommends two settings that its source does not support. `cleanupPeriodDays: 1` also deletes session transcripts and checkpoints after a day, and `worktree.bgIsolation` is documented as a boolean where `true` turns isolation off, not the strings the guide showed. It now explains why worktrees pile up and how the sweep works.

## synergy 18.7.0

- `writing-github-issues` now treats a person's half of a privacy policy change as a checkbox in the project's pre-release privacy issue instead of a separate `[Manual]` issue. That half is approving and publishing the wording, confirming the live page, entering the store privacy answers (the App Store privacy label and the Play Data safety form), and a release check that the policy covers something before it reaches readers. The issue is found from the `pre-release-privacy-title` setting in an optional `## Pre-release privacy pass` section of `ClaudeProject.md` (added to the template), never from a title or number written into the plugin. The wording stays a code story and a decision stays its own issue. A project with no such section files the work as before.

## synergy 18.6.0

- `writing-github-issues` now treats a check that only a device can answer as a checkbox in the project's pre-release test issue instead of a separate `[Manual]` issue. The issue is found from the `pre-release-test-title` setting in an optional `## Pre-release test pass` section of `ClaudeProject.md` (added to the template), never from a title or number written into the plugin. A project with no such section files the check as before, and human work that is not a test still gets its own issue.

## synergy 18.5.0

- `acceptance-criteria` now writes criteria that cover what the change does, each behaviour once, rather than a full test plan. Length follows the change, with no fixed cap. It names a few example screens rather than every one, leaves out existing behaviour (such as going back), other routes to the same screen and edge cases, and folds or drops a knock-on adjustment that only protects the main change.

## synergy 18.4.0

- `verify-feature` now checks modularity (one job per unit, layering, dependency direction), extensibility (whether the next case of the same kind means editing code in several places) and adherence to the repository's formatter, linter and neighbouring-code conventions. Each concern's heading carries its category. The skill body is tighter.

## synergy 18.2.0

- `execute` and `bulk-execute` write the release notes and post them on the pull request as soon as it opens, before the review, and the reviewer checks them. `pr-review` checks the notes on any pull request it reviews and writes them when there are none.
- `wf settle-merged` treats an issue at Done with no release notes as unsettled, in an org that has the fields. The board sync and a notes-less `post-merge` both set Done, so the old Done-only test let missing notes stay missing for good. A pull request still without notes is listed under `needs_notes`, and the run writes them and settles it again.

## synergy 18.0.0

- **Breaking:** the `Needs attention` stage is gone. `Stage` now has nine options, and nothing reads or writes the old one. Issues still at `Needs attention` need moving by hand.
- A run that gives up, times out with nothing shippable, or pauses on the rate limit now hands each claimed issue to a person with `wf block --non-code human`: `Ownership` becomes `Human`, the title gets `[Manual] `, and the stage becomes `Non-code`.
- Anything that needs a decision, research or an investigation is owned by `Human` and sits at `Non-code`: block-story, report-issue, feature-discovery, execute and pr-review all route it there, and `Blocked` is now only for waiting on another issue or an upstream fix.
- `wf issue-apply` refuses a `spike` entry that is not owned by `Human`.

## synergy 17.15.0

- A merge that lands after the run (a queued auto-merge, or a person merging an approved PR) is now settled: the new `wf settle-merged`, run at the start of every `execute`, `bulk-execute` and `pr-review`, sets its issues to Done and writes their release notes. Before, nothing came back for them.
- Release notes are written and posted on the PR whenever the verdict is Approved, not only when the run merges, and `post-merge` reads them from that comment when no `--notes` file is given.
- `post-merge` exits `partial` instead of `ok` when a stage, a release note, a close or a container did not land, and a linked issue with no notes is reported as a gap in orgs that have the fields.
- A failed stage write is retried once and then listed as outstanding, rather than "Continuing.".
- `user-story` and `writing-github-issues` say an issue must be filed through `wf issue-apply`, and a `partial` filing is re-run rather than reported as filed, so `Priority`, `Effort`, `Ownership` and `Stage` are always set.

## synergy 17.14.0

**`issue-audit` can find a dependency that was written in the body and never as an edge.** `wf issue-audit --blockers` reports `missing-blocker-edge` where a body line starts `Blocked by` or `Depends on` and names an open issue the issue has no blocked-by edge to. `--blockers-only` writes a spec of just those edges (`number` and `blocked_by`, with the issue's existing edges kept), with no placeholder, so `wf issue-apply` can take it as it stands. Both are opt-in. `pick`, `unblock` and `issue-apply` still read native edges only, and a closed blocker is not a gap. Run it against the whole backlog: with `--limit` or `--since` a blocker outside the slice is skipped.

## synergy 17.5.0

**`bulk-execute` fills an effort budget instead of counting linked stories.** `wf plan-set` takes stories by priority, linked or not, until their `Effort` reaches 7 (Low 1, Medium 2, High 6), keeps every story within one `Priority` level of the rest, and splits the set into at most two pull requests on the feature/maintenance boundary. The groups are built, reviewed and merged one after another; when group 1's review had to run inline, `wf drop-group` returns group 2 to the backlog unbuilt. `--max-groups 1` keeps a run with no tool to start agents to one pull request. All of it is enforced in `wf` and covered by offline tests.

**Breaking:** `--size` is removed from `plan-set`, `candidates --parent` and `bulk-execute`, and `nearby`, `unrelated`, `components` and the top-level `waves` are gone from the `plan-set` result, which now reports `groups`, `weight` and `budget`. `bulk-mark`, `bulk-schedule` and `bulk-integrate` take `--group`. `.claude/bulk-set.json` records a `branch` and `waves` per group; a record written by an earlier version is read as one group.

**`wf_pick.py` is split by concern.** The tree and single-issue reads are in `wf_pick_tree.py`, the claim walk and selection in `wf_pick_select.py`, and `candidates` in `wf_pick_candidates.py`, with no change in behaviour. A new test fails when a `wf_*.py` shell module is missing from `_SHELL_MODULES`, which is what lets a patch through `wf` reach it.

## synergy 17.3.0

**`execute` no longer starts on the wrong request.** A `/synergy:verify-feature` typed after a branch name such as `feature/1963-seo-fix` is not run by Claude Code, and `execute` read the 1963 as a story number and began the GitHub workflow in an Azure DevOps repository. `execute` and `bulk-execute` now stop first when the repository is not on GitHub, when the message names another synergy command, or when the only number is in a branch name. `verify-feature`, `tone`, `support-request`, `acceptance-criteria`, `user-story` and `user-facing-communication` are no longer hidden from Claude, so Claude can run them when they are named mid-message or asked for in plain words, and a session no longer reports that they do not exist. Every chat loads about 230 more tokens. `ecosystem-setup` stays hidden, because `/synergy:setup ecosystem` reaches it.

## synergy 17.1.0

**Related means linked, not identical.** `plan-set` treats two stories as related when a blocked-by edge joins them either way, they share a prerequisite, a parent or an Epic. An open pool gets its best-ranked related group of two or more rather than one story, a blocker is never cut while its dependent stays, and `--mode` or `--max-effort` never hold back a prerequisite. `candidates --parent` returns the same set `plan-set --parent` would. Waves no longer depend on input order.

**Dependencies are read more carefully.** A blocker in another repository is kept by repository: open, it excludes the story; closed, it is satisfied. Edges that could not be fully read are reported as unknown rather than as none, and `pick`, `unblock` and `issue-apply` refuse to decide from a partial read. A `Blocked` issue whose blockers have all closed is released and considered in the same round, so `pick` no longer sweeps and retries on an empty pool. `pick --issue N` sets N to `Blocked` only from a blank or `Backlog` stage, and the pool never marks an issue another run claimed a moment earlier.

**`bulk-execute` hands the mechanics of a wave to `wf`.** `wf bulk-schedule` splits each wave into batches that share no planned file, and `wf bulk-integrate --wave K` cherry-picks the builders' branches in build order, aborts a conflicting one, pushes once, marks what landed and deletes the temporary branches.

**Fewer hand-run steps and GitHub requests.** `wf refine` sends a claimed issue back for refinement in one call. `wf scratch-clean` removes a run's scratch files, and `wf` keeps them out of `git status` through `.git/info/exclude`, so no consuming project needs `.gitignore` entries. `sibling-pr` answers several issues from one read, `review-finish` accepts `needs-re-review`, and the unblock sweep and `drop-story` batch their writes and comments.

**Fixes.** `claim-reap` no longer crashes on a target it cannot read. The handoff keeps the preflight marker, and the marker expires after four hours, so one run no longer repeats preflight. The pull request review releases its claim and checks out the prior branch on every path, and read-only mode never posts or relabels. `issue-apply` writes created numbers back after each level. The projected config is always rebuilt when `ClaudeProject.md` is missing or changed.

**Less loads per run.** `user-facing-communication` no longer loads its description into every session, the project config is projected by a script rather than an inline block, and the Builder agent has one clear job per spawn, with an allowlist that matches the `wf` calls it makes.

## synergy 17.0.1

**The marketplace listing describes 17.0.0 in full.** The plugin and marketplace descriptions now mention Classification areas on filed issues and the reduced GitHub requests, and the keywords add `bulk-execute`, `dependencies` and `parallel-agents`. No behaviour changes.

## synergy 17.0.0

**A dependency decides the build order, never whether a story is taken.** `wf plan-set` plans a bulk set from the blocked-by edges and the issue tree: two stories are connected by an edge either way, a shared blocker or a shared parent, and a story waiting on another story in the set is built after it rather than left out. Named stories bring the open prerequisites they need. The set is 2 to 7 stories, grouped into waves of stories that do not wait on each other, and `--claim` claims, assigns and sets `In Progress` for all of them in a handful of requests. `wf drop-story` returns a story and everything waiting on it to the pool, and `wf bulk-mark` records the branch and each story built. The three per-path selection references are replaced by one.

**`bulk-execute` builds a wave in parallel** when its stories touch different files, each in its own worktree, cherry-picked onto the shared branch in build order. The timeout is now 90 minutes.

**`pick --issue N` builds N's prerequisites first.** When N waits on open work this run can build, `pick` sets N to `Blocked`, claims the first prerequisite, and reports `prerequisite_for` with the build order. It refuses N only when a blocker is work nobody here may build, and says which. It also refuses an issue an open pull request already closes (`open_prs`), so `execute` no longer runs its own in-flight guard first.

**A blocker inherits the priority of what waits on it.** A low-priority issue that blocks an urgent one now sorts with the urgent one, and pick results carry `unblocks`.

**Breaking:** `candidates --parent` is no longer what `bulk-execute` reads, and `.claude/bulk-set.json` gains `waves` and per-story `blocked_by`. `synergy/settings.json` is removed, so the Builder is no longer the default agent of every session. The claim walk validates before it assigns, so a blocked candidate is never assigned and unassigned.

**Fewer GitHub calls (#300).** `pick` reads the pool and the claim refs at once, takes field values from that read instead of a second query, reuses the edges and closing pull requests it already read, and writes `Stage` and `Start date` in one mutation. `post-merge`, `handoff` and `claim-release` cost the same for one issue as for several, preflight reads the org once, and `wf.sh` and `wf.ps1` remember the Python they found.

**Stale `Stage` on long-closed issues is corrected.** `wf board-sync --closed-days 0` reads every closed issue, and the scheduled workflow runs that full sweep once a day.

**Area values are set in `Classification` when filing issues (#282)**, and an area the org does not define is dropped with a note instead of refusing the whole spec.

**`count-tokens.sh` counts the shared standards (#301)** and other skills' `SKILL.md` files a workflow cites, so the every-run figures are real; the CI budgets are re-measured.

**Less loads into every session.** Shorter hook output, agent and skill descriptions; `user-story` no longer loads its description; the write guard starts Python for fewer commands; the Reviewer carries a pointer to the rubric instead of a copy.

## synergy 16.2.0

**`--mode bug` works.** `execute` and the guide documented `bug` as shorthand for `maintenance`, but `wf pick` and `wf candidates` rejected it. They now accept it and treat it as `maintenance`.

**The agents can run the commands their workflows give them.** The Builder's tool list now allows the marker-file steps `execute` runs (`rm -f`, `touch` and `test -f` on `.claude/` files, `echo`, `git rev-parse`, `git ls-files`), and the Reviewer's allows `git rev-parse`, `git symbolic-ref` and the `git merge` that conflict resolution uses before an auto-merge.

**The write guard asks where it used to stay silent, and denies less by mistake.**

- **Asks now:** a command the guard cannot parse, such as a `<<\EOF` heredoc, used to skip the check for Azure DevOps, GitLab and Bitbucket; it now asks when the command names one of them. `<<\EOF` itself is parsed. `git remote add -t main az <url>` records the remote as `az`, and an MCP tool named like `myAdo` is checked.
- **No longer denied:** `cd "$(git rev-parse --show-toplevel)" && git push`, a push naming no remote after `git remote add upstream`, and a local command that could not be parsed in a folder called `github`.
- **Still caught:** a push naming no remote follows a push remote the command itself sets with `remote.pushDefault` or `branch.<name>.pushRemote`.
- **Old Python:** an interpreter too old to run the check is no longer cached as one that allows everything.

**The write guard starts Python far less often.** With a GitHub allowlist, a GitHub call now starts Python only when it could write: in local transcripts about 6,500 of 27,500 shell and MCP calls were reads such as `gh pr view` that paid about 300 ms each. Every write the guard's tests know still reaches Python with the same decision, and a test keeps the hook's word lists in step with the Python ones. A call that does start Python forks fewer processes and runs the interpreter by its full path.

**The repository host is read from the host name, faster.** `hooks/repo-host.sh` used to match the whole remote URL, so `github.com/acme/gitlab-ci-templates` or a `gitlab-bot@github.com` remote was reported as GitLab and Claude was told not to use `gh`. It now matches the host alone. It also reads an upper-case `URL =` key, reads the working directory on macOS, where its `sed` did not work, and starts no process at all: about 115 ms per session and per subagent, down from about 350 to 480 ms.

**`wf` cannot hang on a credential prompt, and a failed claim release is reported.** Every `git` and `gh` call `wf` makes runs with `GIT_TERMINAL_PROMPT=0` and `GCM_INTERACTIVE=never`, so expired credentials fail the call instead of waiting for a person. A claim ref that could not be deleted used to be listed as released and kept its issue out of every pool until `claim-reap`; `claim-release` now lists it under `failed`, and `pick` and `handoff` report `claim_released` beside each issue. Exit codes are unchanged.

**Every `wf` command starts about 0.7 seconds sooner.** The sign-in check asks `gh auth token`, which reads the local credential store, instead of `gh auth status`, which asks GitHub. On gh older than 2.17 it still falls back to `gh auth status`.

**Documentation agrees with itself.** The plugin README lists `/synergy:build` and no longer says the Builder has full tool access; the guide covers local work; the exit-code table includes 12 (`needs-refinement`); and the Reviewer's read-only arrangement names `bulk-execute` as well as `execute`.

**A local review loads far less.** The pull request steps of `pr-review` moved into `references/pr-workflow.md`, read only when the target is a pull request, so reviewing uncommitted work, a branch or a commit falls from 5,418 to 621 tokens. A pull request review loads the same instructions as before, and CI now gates that path on its own. Worked examples load only when wanted: `pr-body` falls from 5,006 to 1,078 tokens, `writing-github-issues` from 6,786 to 5,114 and `user-facing-communication` from 3,034 to 1,982. No instruction was changed. The read-only reviewer reference no longer says `execute` spawns two reviewers; it spawns one.

**`count-roundtrips.sh` accepts file names again.** Given only files, it stopped with "Unknown workflow". CI only ever used `--workflow`, so its counts are unchanged.

## synergy 16.1.0

**Claude is told where the repository is hosted.** A new `SessionStart` and `SubagentStart` hook, `hooks/repo-host.sh`, reads the remote from the git config file and says whether the repository is on GitHub, Azure DevOps, GitLab or Bitbucket. In a repository that is not on GitHub it tells Claude not to use `gh` or the GitHub workflows. It reads the file rather than running `git`, so it still works in a repository git refuses to open because another Windows user owns it, and it never prints the remote URL.

**The write guard is faster and misses less.** The check that runs before every shell and MCP call now uses bash built-ins only, which took it from about 270 ms to about 110 ms per call on Windows with the same decisions. It now also checks Azure DevOps MCP tools named `azdo` or `AzureDevOps`. An allowed GitHub write is no longer denied when the repository path holds a letter such as Ł or č, which Windows could not decode.

**Less is loaded on every run.** Branches most runs never reach now live in reference files read only when they apply: issue creation in `feature-discovery`, the CI bypass steps in auto-merge, each set-selection path in `bulk-execute`, audit mode and failure handling in `build`, and Phase 9 rework in `execute`. Every-run load falls from 15,826 to 14,527 tokens for `execute`, 22,126 to 17,983 for `bulk-execute`, 5,828 to 4,865 for `build` and 10,320 to 4,875 for `feature-discovery`. No instruction was dropped or changed. Every-chat load is 984 tokens, including the new host message.

**Removed: the two `gh issue create` and `gh pr create` warning hooks.** Their matchers named a command, but a hook matcher only ever matches the tool name, so they never ran.

**`wf.ps1` fixes.** It exits 20 again when Python is missing (it exited 1), it no longer runs `python python` when `python` is the only interpreter, it skips the Microsoft Store stub, and a failed virtualenv or requirements install is reported instead of "setup complete".

**Documentation.** The root README no longer describes install-time options the plugin does not have, and the setup steps, required `ClaudeProject.md` sections, hooks folder and bundled skill list now match the plugin.

## synergy 16.0.0

**The 15.0.0 skill renames are reverted.** `interview` is `grill` again, `correspondence` is `tone` again, and the `onboard` command is `setup` again, with its modes unchanged. The clashes are resolved by removing the other skills from the account instead, so projects keep the names they have always used. `docs/skill-names.md` and the preflight warning about the old names are gone with the rename.

**Upgrading.** Refresh the marketplace and update as usual, then restart Claude Code. A project still on `/synergy:grill`, `/synergy:tone` and `/synergy:setup` needs no change. A project already edited to `/synergy:interview`, `/synergy:correspondence` or `/synergy:onboard` needs those changed back.

## synergy 15.1.0

**The write guard closes the gaps found after 14.1.0** (Issue #295). It now blocks writes to another owner that it let through, stops denying some ordinary writes inside the allowed org, and fails closed where it used to fail open.

- **Blocked now:** `-R` placed before the subcommand, `GH_REPO` in the environment, commands run through `bash -lc`, `eval`, `Invoke-Expression`, `xargs` or a heredoc piped into a shell, `curl` or `Invoke-RestMethod` writes to `api.github.com`, `hub`, a push to a remote or URL set earlier in the same command or through `git -c`, `gh api` fields attached to their flag, GraphQL mutations whose node IDs belong to another owner, GitHub MCP connectors without `github` in their name, forks to the personal account, deploy and SSH keys, `gh` aliases such as `gh pr new`, a remote URL set with `git config`, a `pwsh -EncodedCommand` script, and `rtk proxy gh`. The hook's quick text check also missed a write that starts any line after the first, so a multi-line command never reached the guard at all; it no longer does. `wf` is judged by the org in `ClaudeProject.md` as well as the git remote.
- **No longer hidden:** a comment with an apostrophe, a PowerShell path ending in a backslash, or `<<EOF` inside quotes used to hide the commands after it, from the Azure DevOps check as well. The parser now knows Bash and PowerShell quote differently.
- **No longer denied:** an allowlist saved with a byte-order mark, a `cd` to `~` or a Git Bash `/c/...` path, SSH alias remotes such as `git@github-work:org/x.git` and `ssh.github.com:443`, `gh api repos/:owner/:repo`, `repos/$slug` taken from `gh repo view`, `gh project item-edit --project-id`, and `gh pr create -r` (a reviewer, not a repository).
- **Fails closed:** with an allowlist present, a GitHub write the guard cannot judge is denied, including a push whose destination it cannot work out and a tool call it cannot read. Reads still pass. A cached Python that exits without running the check is detected and replaced.

To learn who owns a node ID, the guard makes one GraphQL read, and only for a GraphQL write that names node IDs.

## synergy 15.0.0

**Three skills renamed so they stop clashing with other skills** (Issue #288). A person usually types the short name, so a plugin name that matches or nearly matches another skill can run the wrong one without anyone noticing.

- `grill` is now `interview`. It clashed with the Anthropic skill `grill-me`. Its description no longer triggers on "grill me" or "poke holes in this".
- `tone` is now `correspondence`. It clashed with the Anthropic skill `adrienne-tone`.
- The `setup` command is now `onboard`. It clashed with the Anthropic skill `setup-claude`. Its modes are unchanged: `/synergy:onboard harden`, `ecosystem`, `reap`, `issues` and `wf`.

`bulk-execute` keeps its name; its description no longer says "batch", so a request to batch something does not also match the built-in `/batch`. `docs/skill-names.md` records every plugin name, what it was checked against, and why it was renamed or kept.

`wf preflight` now warns when a project's `CLAUDE.md` or `ClaudeProject.md` still names `/synergy:grill`, `/synergy:tone` or `/synergy:setup`.

**Upgrading.** This is a breaking release. Refresh the marketplace and update as usual, restart Claude Code, then in each project replace `/synergy:grill` with `/synergy:interview`, `/synergy:tone` with `/synergy:correspondence` and `/synergy:setup` with `/synergy:onboard` in `CLAUDE.md`, `ClaudeProject.md` and any scheduled routine. The `Available as /synergy:*` list in `ClaudeProject.md` names `grill` and `tone` too.

## synergy 14.1.0

**Nothing is posted outside GitHub without asking.** The plugin posts only to GitHub, through `gh`. A new hook checks every shell and MCP tool call, and anything that would write to Azure DevOps, GitLab or Bitbucket becomes a permission prompt: their CLIs (`az repos`, `az boards`, `glab`), a REST call to their hosts, a push to a remote they host, or one of their MCP tools. It finds a write inside `$( )`, behind `if`, `timeout` or `bash -c`, after a `cd`, or aimed at a URL held in a variable, and ignores text inside quotes and heredocs. Reads pass untouched, and the check adds nothing to what a chat loads.

**GitHub writes only where this machine allows.** Each person can keep their own list, on their own machine and never in a repository, at `~/.claude/synergy/github-allowlist.json`:

```json
{ "account": "AdrienneBosch", "owners": ["Subverting-complexity"] }
```

With the file present, a GitHub write (a push, a pull request, an issue, a comment, a label, a merge, a `gh api` write, a `wf` command that writes, a GitHub MCP write) is blocked outright when its owner is not listed, when its owner cannot be worked out, or when `gh` is signed in as a different account. A personal account is not allowed unless it is listed. Reads and clones anywhere still work. Without the file nothing changes.

**Reviews outside GitHub stay in the chat.** `verify-feature` and the local review in `pr-review` return their report in the conversation only, never as a comment or vote on any platform, and no longer remark on where the repository is hosted. Asked to review a pull request on another platform, `pr-review` reviews its branch locally.

## synergy 14.0.0

**Renamed from `github-workflow` to `synergy`** (Issue #283). Since 13.0.0 the plugin also covers local work with no GitHub at all, so the old name no longer described it. Every command is now `/synergy:*`, the agents are `synergy:Builder` and `synergy:Reviewer`, and an install named `github-workflow@subverting-complexity` no longer resolves. `preflight` warns about a project `CLAUDE.md` or `ClaudeProject.md` that still names `/github-workflow:` commands, and `wf` keeps using a virtualenv set up under the old name.

**The automated review is `pr-review`** (Issue #291). Claude Code has a built-in `/code-review`, so typing the short name ran the built-in instead of the plugin's review, with no review labels and no merge. Nothing in the plugin is named `code-review` any more.

**`verify-feature` is back** as the review a person reads before merging (Issue #287). 13.0.0 folded it into the automated review's local mode, which fixes things and reports tersely. `/synergy:verify-feature` reads a branch or pull request, changes nothing, and reports what the feature touches, its concerns and nitpicks, the acceptance-criteria verdict and what to do next. It runs by name only, so it adds nothing to what every chat loads.

**Fixes.**

- `wf` re-reads its cached configuration when `docs/review.config.md` is newer than the cache, so review-label names edited after the cache was built take effect (Issue #289).
- `wf handoff` and `wf claim --pr` create a missing review label and retry, so a pull request on a repo without the labels still gets its entry label and the review picker finds it (Issue #290).

**Upgrading.** This is a breaking release. On each machine, from a normal shell:

```bash
claude plugin marketplace update subverting-complexity
claude plugin uninstall github-workflow@subverting-complexity
claude plugin install synergy@subverting-complexity
```

Then restart Claude Code. In each project, replace `/github-workflow:` with `/synergy:` in `CLAUDE.md`, `ClaudeProject.md` and any scheduled routine, and replace `/github-workflow:code-review` with `/synergy:pr-review`.

## github-workflow 13.3.0

**A smaller plugin to run.** The workflows read much less on each run, and the `wf` scripts are split by concern. No command, skill name or `wf` subcommand changed.

- **Merge mechanics load only when a run can merge.** `execute` reads the new `references/merge.md` only when auto-merge is enabled and nothing stops the merge, and `code-review` checks `Auto-Merge on Approval` before it loads `auto-merge.md`.
- **Shorter orchestrator bodies.** The phases `execute` and `bulk-execute` share live in `execute/references/shared-phases.md`, and paths only some runs take moved into references read when needed. Every-run load: `execute` about 28,500 to 15,900 tokens, `bulk-execute` 32,600 to 22,200, `code-review` 10,100 to 5,400.
- **Setup reads only the mode it runs.** `harden`, `reap`, `issues` and the full onboarding each have their own reference. A full setup no longer runs reap or the backlog audit; it suggests them at the end. Every-run load for a full setup went from about 11,300 to 7,100 tokens.
- **Smaller writing skills.** `tone` keeps 9 of its 32 voice examples (about 11,300 to 5,700 tokens), and `writing-github-issues` reads the issue template only when creating an issue.
- **`wf.py` and `wf_core.py` split into modules.** Each module has one concern, the decision logic stays free of I/O, and both files still export every name they did, so callers and tests are unchanged. The module map is in `scripts/README.md`.

## github-workflow 13.0.0

**One plugin instead of two.** `local-workflow` is merged into `github-workflow`, and the fifteen skills the two plugins shared through a sync step now exist once. The plugin loads far less into every session: the skill, command and agent descriptions went from about 17,000 characters across both plugins to about 3,000, each is capped at 240 characters, and the `SessionStart` hook is one short paragraph.

- **Added:** `build`, the local plan, build, verify and commit run that was `/local-workflow:build`.
- **Merged into `code-review`:** reviewing a local change with no pull request (was local-workflow's `code-review` and `verify-feature`), and the React Native and Expo checklist (was `mobile-audit`).
- **Merged into `feature-discovery`:** planning a new project's vision, tech stack and deployment (was `repo-scaffolding`).
- **Merged into `pr-body`:** the component-section format, used where a repository has no `ClaudeProject.md` (was `pr-description`).
- **Merged into `preflight`:** the local environment checks for a project with no `ClaudeProject.md`.
- **Folded into the orchestrators:** `structured-coding` and `debugging` are replaced by a short `templates/coding-method.md` that `execute`, `bulk-execute` and `build` follow.
- **Removed:** `security-audit`, `doc-writer` and the DocWriter agent, and `code-architect`'s three textbook reference files.

**Upgrading.** This is a breaking release. If you used `local-workflow`, uninstall it (`claude plugin uninstall local-workflow@subverting-complexity`) and install or update `github-workflow`. `/local-workflow:*` commands become `/github-workflow:*`: `pr-description` is `pr-body`, `mobile-audit` and `verify-feature` are `code-review`, and `repo-scaffolding` is `feature-discovery`. A project that named a removed skill in its own `CLAUDE.md` should drop the reference.

## github-workflow 12.6.2

**The cached org field list expires.** `.claude/issue-fields-cache.json` used to be trusted forever once it held a type or a field, so an org that changed its fields after the file was written went on being read as it was. On CadenceReader, preflight failed a bulk run with `stage-absent` although the org had defined `Stage` for days: the main checkout's cache predated it, and the new worktree started with a copy of that file. A record is now stamped with `fetched_at` and re-queried after an hour, and after five minutes when it lacks `Priority`, `Effort`, `Ownership`, `Stage` or one of `Stage`'s options. A record with no stamp, or one stamped in the future, is re-queried on the next call, so an existing stale cache heals without `--refresh`.

## github-workflow 12.5.0

**`board-sync` moves work for a person or a browser agent to `Non-code`.** An open issue whose `Ownership` is `Human` or `Browser agent` and whose `Stage` is blank, `Backlog` or `Blocked` is set to `Non-code`, the stage `issue-apply` already gives it. Abandoned work of that kind goes to `Non-code` rather than back to `Backlog`. `Parked`, `Needs refinement`, `Needs attention` and work somebody is still doing are left alone.

## github-workflow 12.4.0

**`wf pick` and `wf candidates` choose work from the issue tree.** They read every open issue in one paged query and judge each by one rule set: not at another `Stage`, not assigned, claimed or already closed by an open pull request, owned by the code agent, no open blocker, and not under a `Parked` Epic or Feature. An issue with an open blocker is set to `Blocked` and its siblings are still offered. The rules are listed under **Choosing from the issue tree** in `github-workflow/scripts/README.md`.

**An Epic or Feature can be picked.** A `Feature` is picked through its pickable stories: `pick` claims the highest-priority one and returns the others in `offered`, and `execute` decides while planning whether to build them together. An `Epic` takes its highest-priority pickable `Feature`. `candidates` lists a container with its `stories`.

**Unclear work goes to refinement.** An Epic or Feature with no sub-issues, or a story whose body is nearly empty or has no acceptance criteria, is not claimed. `pick` stops with the new `needs-refinement` status (exit 12) so the person running it can clarify the issue with `grill`; `pick --unattended` sets it to `Needs refinement`, says why on the issue, and picks the next one.

**A `User Story` or `Bug` with no `Ownership` is code work.** Any other type with no `Ownership` is still left out.

**After upgrading:** Epics and Features that were parked only because the old picker offered a whole Feature as one piece of work can go back to `Backlog`.

## github-workflow 12.3.0

**A scheduled workflow keeps boards and `Stage` in step on its own.** `.github/workflows/board-sync.yml` runs `wf board-sync` every 6 hours across every repository in the org. It adds a card for any open issue missing from a board linked to its repository, as a backup to GitHub's own "Auto-add to project" workflow, and it corrects `Stage` where the issue shows something else: `Done` once closed; `In Review` once a ready pull request closes it, and `In Progress` while only a draft does or somebody is assigned; `Blocked` while an edge is open; `Backlog` once every blocker has closed; and `Backlog` again for `In Progress` or `In Review` work nobody is assigned to, holds a claim on or has a pull request for.

Started work is judged by the same rule `wf preflight --fix` uses to repair `stage-drift` (12.1.0), so the scheduled sync and preflight never pull an issue two ways. It never touches `Parked`, `Needs refinement`, `Needs attention` or `Non-code`, and it leaves a `Blocked` with no blocked-by edge alone, because a person set it. A second run over unchanged issues writes nothing, and the logs carry totals only. `--dry-run` reports what would change.

**Setting it up** needs a GitHub App and two Actions secrets, `BOARD_SYNC_APP_ID` and `BOARD_SYNC_PRIVATE_KEY`; the permissions are listed under `board-sync` in `github-workflow/scripts/README.md`. Until they exist the scheduled run fails at the token step and changes nothing.

## github-workflow 12.2.0

**Preflight stops reading a project's instructions for board wording.** Nothing in the workflow reads or writes a board, so `instructions-retired` has no reason to look at how a project describes one. The patterns added in 12.1.0 and the ones they extended from 12.0.0 are both gone. The check still reports the `Ready` opt-in, retired lifecycle, priority and scope labels, and dependencies written as prose.

## github-workflow 12.1.0

**Preflight finds and repairs an issue whose `Stage` is behind its work.** The new `stage-drift` warning names every open issue whose `Stage` is blank or `Backlog` although an open pull request closes it or somebody is assigned. `wf preflight --fix` sets it to `In Review` when a ready pull request closes it, and to `In Progress` when a draft pull request closes it or it is only assigned. Any other stage is left alone, so nothing a run or a person chose is overwritten.

The case it exists for: a bulk run on CadenceReader under 11.3.0 moved four issues' board cards to In Progress and In Review and never wrote `Stage`, so every one still read `Backlog`. Any backlog worked on before 12.0.0 can carry the same thing, and so can a `Stage` write that failed after its claim. Run `wf preflight --fix` once after upgrading.

**`instructions-retired` catches the 11.x wording for board state.** A `ClaudeProject.md` saying "an issue's status is the column its card sits in", "moving a card out of `Backlog`" or "the board's `Backlog` column" is now reported. Those lines tell a session to move cards, which nothing reads any more.

## local-workflow 2.16.0

**`feature-discovery` and the story template describe stages, not board columns.** The instructions for filing a set of stories through github-workflow now say that `issue-apply` writes each issue's `Stage` — `Non-code` for work a person or a browser agent owns, `Blocked` for an open edge, `Backlog` otherwise, and `Needs refinement` from `"state": "refinement"` — and that nothing moves a card. Same behaviour on this plugin's own side; it is the other plugin's contract that changed.

## github-workflow 12.0.0

**An issue's state is the org's `Stage` field, and nothing writes to a project board.** Every transition that moved a card now writes one single-select issue field: `In Progress` at the claim, `In Review` when the pull request opens, `Done` at the merge, `Blocked` while a blocked-by edge is open, `Non-code` when `Ownership` is a person or a browser agent, and `Backlog` when a sweep releases the issue. The pick pool is every open, unassigned issue whose `Stage` is blank or `Backlog`, read from the repository rather than from a board.

Three things this fixes, each of which cost work on real backlogs: an issue with no card had no state and could not be picked at all; a board past its item limit could not be read, so a full backlog reported as empty; and an issue on two boards had two states. A board is now a view — group it by `Stage` and it shows what every command already agrees on.

**Migrating.** The `Stage` field is required, and it is created in the org settings (Planning → Issue fields), not through the API, so `wf preflight` reports it rather than repairing it:

1. Create `Stage` as a single-select org issue field with the options `Backlog`, `In Progress`, `In Review`, `Blocked`, `Non-code`, `Needs refinement`, `Parked`, `Needs attention` and `Done`, and pin it to every enabled issue type.
2. Set `Stage` on the issues that are in a state worth keeping — anything in progress, in review, blocked, parked or awaiting refinement. Everything else can be left blank: blank means available.
3. Delete the `status-field-name`, `status-field-id` and `### Status Options` rows from `ClaudeProject.md`. `## Project Board` is now optional and informational.
4. Re-point each board's view at `Stage` if you want the board to keep showing the work.

**`wf board-move` is gone; `wf stage-set {number} --stage stage-in-review` replaces it.** It accepts a purpose key or the option's own name, always exits 0, and reports `set` and `reason`.

**Preflight drops five checks and gains two.** `board-lane`, `board-column`, `board-orphan`, `board-unset` and `board-retired` are gone, along with their repairs, because none of them describes a way an issue can now be invisible. `stage-absent` and `stage-options` replace them, and both are critical: without the field, or without an option, a transition fails at GitHub and the issue keeps the state it had. `Stage` is checked for pinning beside `Priority`, `Effort` and `Ownership`.

**Result keys renamed.** `board_column` → `stage`, `board_column_kept` → `stage_kept`, `board_moved` → `stage_set`, `board_message` → `stage_message`, and `candidates --parent` entries carry `stage` instead of `column`.

## github-workflow 11.3.0 and local-workflow 2.15.0

**New shared `grill` skill, and every interview now runs through it.** `/github-workflow:grill` and `/local-workflow:grill` question a plan until each open question is answered or deferred with a reason: they look for where the plan will break before asking, take the hardest topic first, lead every question with a recommendation, and ask bounded questions through `AskUserQuestion` pop-ups. With nobody present to answer, the grill never guesses: it records the open questions and, under github-workflow, moves the issue's card to Needs refinement.

`feature-discovery` and `repo-scaffolding` no longer carry interview rules of their own. Each states its scope tier and carries on rather than asking for confirmation, runs the grill, and uses its section list as a coverage check at the end. `feature-discovery` has lost its validation mode: a request to stress-test a plan without producing stories goes to `grill`, as do `code-architect`'s design interview and `execute`'s interactive discovery gate.

## github-workflow 11.2.2

**`bulk-execute`'s Phase 1 spells out what `wf` means before using it bare.** The bare `wf candidates` / `wf claim` / `wf post-merge` mentions in `SKILL.md` used to assume the reader had already opened `references/set-selection.md`, which carries the real invocation (`bash "${CLAUDE_PLUGIN_ROOT}/scripts/wf.sh"`). A run that acted on the bullet summary without opening that file could mistake `wf` for a system-installed CLI and go looking for it with `which`, `find`, `npm`, or `gh extension list`. Phase 1 now says up front that `wf` is always the bundled launcher, never a PATH lookup.

## github-workflow 11.2.1

**The marketplace listing and plugin description mention the Epic and Feature tree.** Both now say that a bulk run can take its set from the stories under one Epic or Feature, and that an Epic or Feature is closed once its last sub-issue closes. No behaviour changes.

## github-workflow 11.2.0

**`bulk-execute --parent N` chooses the set from an Epic or Feature.** `wf candidates --parent N` walks the sub-issues under it and returns the one set it offers: the stories of a single Feature, only those a code agent may take, plus any story in Blocked that has an open blocker and whose every open blocker is another story in the same set. Every other story is listed with the reason it was left out, and nothing is asked. Non-code work is never taken.

**A merge closes the Epic or Feature it finishes.** `wf post-merge` walks up from each issue it settles and closes any Epic or Feature whose sub-issues are now all closed, as completed, moving it to Done with a comment naming the child that finished it. Closing a Feature can finish its Epic in the same run. A container with no sub-issues is never closed, and a parent in another repository is left alone. A new `container-finished` preflight warning finds the ones that finished before this release, and `wf preflight --fix` closes them.

**`wf issue-apply` writes the title and body on an update.** An update entry's `title`, `body` or `body_file` used to be ignored, and the run still reported `ok`. Each is now compared with the issue and written only when it differs, listed in `changed`, and read back, so a mismatch is reported.

**A pull request is locked from the moment it is handed to review.** `wf handoff` takes the pull request's review claim before it releases the issue claims, so a scheduled `code-review` run can no longer claim a run's own pull request in the gap before that run's review starts. `wf claim --pr N --keep-held` keeps a claim the same checkout already holds, rather than reading its own lock as a rival's; without the flag a second session sharing the checkout still loses.

## github-workflow 11.1.0

**Two org fields are no longer part of the workflow.** The `field-parent` purpose key is gone: an issue's parent is GitHub's native Parent issue relationship, which `wf issue-apply` already writes from a spec's `parent`. The `field-retired` preflight check is gone too. An org that still defines either field now sees it reported as `field-unmapped`, like any other org field no purpose key names.

## github-workflow 11.0.0

**Every user story sits under a feature, and a feature under an epic when the work has one.** `wf issue-apply` refuses a spec that files a `User Story` with no `Feature` parent, or a story or feature under the wrong type, and writes nothing. A feature with no epic is allowed: an epic groups several features toward one outcome, and one invented to hold a single feature would only restate it. A parent that already exists is judged by its live type, and an update is judged by the parent it has or the one it names. The rule is enforced only where the org has the parent type enabled, and `Bug`, `Chore` and `Epic` need no parent. `feature-discovery` now plans stories under features, and features under an epic only when the outcome spans more than one; it attaches to an existing epic or feature before creating one. `issue-audit` reports an issue outside the tree as a `hierarchy` gap. This is the breaking change: a spec that filed parentless stories against an org with `Feature` enabled now exits 22.

**An epic is never offered as work.** `story` mode applied no type filter, so the pool offered a freshly filed epic beside its own stories. It now leaves `Epic` out in every mode.

**An update names only what it changes.** An update entry had to restate Priority, Effort and Ownership even when the issue carried all three. It is now refused only when a value it leaves out is missing from the issue too. A `TODO` it writes is still refused. The one-issue-one-party rule is judged against the title and owner the issue will have afterwards, so setting `Human` on an unprefixed issue is refused as a create would be.

**An update no longer moves a card it does not own.** Found live: setting one field on an in-progress issue moved its card back to Backlog, where a second agent could pick it up. An update writes only Backlog, Blocked and Non-code, and leaves a card in any other lane where it is. A spec entry can name a lane outright with `"state": "backlog" | "refinement" | "parked"`.

**`blocked_by` is the complete set.** A restated list removes the edges it omits, and `[]` releases them all; leaving the key out leaves the edges alone. A card in Blocked is re-placed once its last edge goes.

**An issue nobody owns goes to Needs refinement**, not Backlog, because nothing can route it.

**Preflight finds the rest of the retired workflow, and `--fix` clears what it safely can.** New checks: `board-retired` (a `Ready` column survives), `label-retired` (open issues still carry a label the fields replaced), `field-retired` (the org still defines `Status reason`), `field-options` (an option on a required field no decision knows) and `instructions-retired` (a `CLAUDE.md` or `ClaudeProject.md` still describes the `Ready` opt-in, `Status reason` or a lifecycle label). `--fix` now takes retired labels off open issues, and empties a `Ready` column into Backlog before deleting it, only once every card has moved. It never deletes an org field or rewrites somebody's instructions. `field-unpinned` is critical, as the code always had it.

**Instructions match the code.** Every command, skill, template and reference was swept for the `Ready` opt-in, `Status reason`, priority, state and scope labels, and dependencies written as prose.

**Action for maintainers:** delete the `Status reason` issue field in the org settings. Preflight reports it as a warning and will not delete it, because deleting an org field deletes its values on every issue in every repository the org owns.

## local-workflow 2.14.0

**`feature-discovery` plans epics, features and stories.** The shared skill now breaks work into three levels, attaching to an existing epic or feature before proposing a new one, where it used to add epics only for large scope. The synced body standard and story template carry the same wording sweep as github-workflow 11.0.0.

## github-workflow 10.1.2

**The listing describes the workflow it actually has.** The marketplace entry and the plugin's own description still said the plugin picks an issue "from your backlog" and supports "configurable label mappings", which 10.0.0 removed: the pool is a board column and there is one issue label left, deciding nothing. Both now say what a run reads — the board column is the status, and Priority, Effort and Ownership are org issue fields — and both carry `project-board` and `issue-fields` keywords. Metadata only; no behaviour changed.

## github-workflow 10.1.1

Everything here came out of running 10.1.0 against a live board for the first time.

**`--fix` no longer eats the prose around the `### Status Options` table.** It replaced the whole section, so on the repository this plugin is developed in it deleted four paragraphs, including the one recording why `col-backlog` kept its old option id through a rename. Only the table's own lines move now.

**A lane the board has and the file does not record is reported.** `board-column` checked one direction: a recorded option id the board no longer has. Adding a column produces the other — the lane exists and `ClaudeProject.md` still says `n/a` — which meant the run that created three columns reported a clean board while the file said it had none of them. Both directions warn, because `board-move` resolves a column by name at write time, so a stale snapshot costs a lookup rather than the move.

**Three commands stopped naming a flag that does not exist.** `wf issue-audit --apply` was in the unprioritised-candidate warning, the unset-optional-field comment written onto an issue, and the `field-absent` fix text. There is no such flag: the audit writes a spec and `wf issue-apply` applies it, which is deliberate, because the dependency edges in that spec are inferred and want a person's eye first.

**A clean `issue-audit` reports `spec_written: false`.** It reported `true` beside a null path, which read as "the file is there" every time somebody checked whether the backfill had run.

## github-workflow 10.1.0

**Preflight is one command, in Python, and it can repair what it finds.** The gate every workflow command runs first was half a Python command (`wf config-audit`, comparing `ClaudeProject.md` against the live repo, board and org) and half a set of shell blocks inside the skill (`gh auth status`, the required-section grep, the placeholder scan, the quality-gate read, the `CLAUDE.md` check). Two implementations of one question, and they disagreed: a board with no `Backlog` column was fatal on the Python side and absent on the shell side. `wf preflight` is now the whole gate — every `config-audit` check plus the file-level ones — and the skill runs it and reads its JSON rather than greping anything itself.

**`wf preflight --fix` repairs seven things, idempotently.** It creates a missing board column, rewrites the `### Status Options` table from the live board, deletes a surviving `## Ready Gate` or `## Agent Gating` section, deletes a deprecated label-map row, adds the `ClaudeProject.md` pointer to an existing `CLAUDE.md`, and puts an orphaned issue or a card in no lane into `Backlog`. Then it re-runs every check and reports the state it leaves behind rather than the state it found — which is what makes the second run of the command tell you whether the first one worked.

**Every finding says whether `--fix` would touch it, and why not when it would not.** `auto: true` with a `fixable` saying how; `auto: false` with a `fixable` saying why — the value is the project's to choose, or two configured things disagree and either could be right, or the repair happens in the org settings rather than through the API. The split is decided offline (`wf_core.FIXABLE_CHECKS`), so "would running `--fix` change anything?" is answerable without a network call.

**Adding a column no longer risks the board.** `updateProjectV2Field` replaces the whole option list rather than adding to it, so an existing option passed back without its colour is silently recoloured and one omitted entirely is deleted along with every card in it. The repair path makes its own uncached read that asks for each option's colour and description, and every lane's colour and description now live in `wf_core` beside its name, so the wizard and the repair write the same board.

**`handoff` stopped writing a lifecycle label.** It swapped `status-in-progress` for `status-in-review` on every issue and then moved the card as well. The move is the hand-off; the label was a second record of it that 10.0.0 retired everywhere else.

**Claim reaping reads the assignment, not a label.** A stale claim was detected by the absence of `status-in-progress` — a label 10.0.0 stopped applying, so every healthy in-flight claim would have looked abandoned and been reaped out from under the session holding it. An issue claim is now stale when the issue is closed, when nobody is assigned, or when a PR is already open for it. The pull-request half still reads its review-state label, because a pull request has no board card and that label is the only record of where it is.

## github-workflow 10.0.0

**Breaking: no label decides anything, anywhere.** The issue-side labels are retired outright — every `status-*`, every `priority-*`, the two scope labels, `needs-refinement` and `claude-ready`. What replaced them was already there: an issue's state is the board column its card sits in, and its priority, size and owner are the `Priority`, `Effort` and `Ownership` fields. 9.0.0 kept the labels as a human-readable mirror; a mirror that nothing reads is a second answer to every question the board already answers, and the two drift. The only issue label left is the `claude-authored` provenance marker. Pull request review-state labels (`needs-review`, `reviewing`, `approved`, `changes-requested`) are untouched — they describe a pull request, which has no board card.

**Human approval is a column, not a label.** `agent-gating` and the `claude-ready` label are gone. A person approves work by moving its card into `Backlog` and withholds approval by leaving it in `Needs refinement` or `Parked`. That was the last label driving a picker decision, so selection now reads structured state end to end: the column decides eligibility, native blocked-by edges exclude, `Priority` orders, `Effort` bounds, `Ownership` decides suitability. A `## Agent Gating` section left in an existing `ClaudeProject.md` is read and ignored, and `wf config-audit` reports it so it gets deleted rather than believed.

**Four fields are required; two are optional and comment instead of failing.** `Ownership`, `Status` (the board column), `Effort` and `Priority` must be set — `wf issue-apply` refuses a spec that leaves one blank, **and refuses one naming a field the org has never defined**, which is what let a repository run for weeks with no `Ownership` field while `config-audit` reported a clean configuration. `Classification` and `Origin` are optional: an issue created without one gets a comment naming it, never a refusal. `Status reason` has been removed from the plugin entirely — it was never read.

**A missing `Priority` sorts last and says so.** The `priority-*` label fallback is gone, so an issue with no `Priority` value sorts behind every issue that has one and is named on stderr with the command to backfill it. `wf candidates` reports `unprioritised_count` where it used to report `label_ordered_count`.

**`unblock` reads the board.** The sweep used to list every open issue carrying the blocked label. It now reads the `Blocked` column, which is where `issue-apply` puts blocked work, so the sweep and the writer agree by construction.

**`config-audit` catches two new ways a board can lie.** `board-orphan` is an open, unassigned issue with no card — invisible to the pool. `board-unset` is a card sitting in no lane — an issue with no state. Both are critical, because both silently shrink the pool. `field-absent` (the org defines no `Priority`, `Effort` or `Ownership`) is critical too; `field-absent-optional` warns.

### Upgrading

Run `/github-workflow:preflight` (or `wf config-audit`) first — it names everything that has to change. In summary: delete every retired row from `## Label Map` (keep `claude-authored`), delete any `## Agent Gating` and `## Ready Gate` section, and make sure the org defines `Ownership`, `Effort` and `Priority` as issue fields. Existing issues need no edit: `wf issue-apply` strips a retired label from any issue it writes, and `wf issue-audit --apply` backfills a missing field value. The retired labels can stay in the repository — deleting one strips it from every issue that ever carried it, which loses history for nothing.

## local-workflow 2.13.3

**The shared story template stopped naming labels.** `feature-discovery` and the story template described a manual story as carrying the `status-non-code` label and a thin one as carrying `needs-refinement`; neither label exists in github-workflow any more. Wording only — local-workflow has no board and no fields, so nothing behavioural changed.

## local-workflow 2.13.2

**`Ready` left the shared vocabulary.** `feature-discovery` suggested a `Ready` state alongside the github-workflow lifecycle it mirrors; that state no longer exists in either plugin. Wording only.

## github-workflow 9.0.0

**Breaking: the pick pool is the board's Backlog column, and a board is now required.** Selection used to be opt-in — an issue was invisible until somebody applied `status-ready` — and the four `ready-gate` settings each described a different way of asking for that opt-in. On the repository this plugin is developed in, that produced `no-candidates` while three perfectly workable issues sat in the backlog, and `wf config-audit` reported nothing wrong. Selection is now opt-out: every unassigned open issue in the board's `Backlog` column is available, and an issue leaves the pool by being moved somewhere else. A project with no board, or a board with no Backlog column, is a configuration error rather than an empty backlog.

**`Ready` is gone everywhere.** The `status-ready` label, the `col-ready` board column, the `## Ready Gate` section and the `ready-gate` setting have all been removed — from the picker, the label map, the board columns, the templates, the commands, the skills and the docs. A `## Ready Gate` section left in an existing `ClaudeProject.md` is read and ignored, so no project has to be edited before this version works; nothing consults it.

**A lifecycle label no longer decides anything.** It says what state an issue is in, for a person reading the issues list. The board column and the structured fields are what commands read. An available issue therefore carries **no** lifecycle label at all, which is why `report-issue`, `code-review` and `execute` no longer apply one when they file work.

**Ownership is a structured field.** `Ownership` (Code agent / Browser agent / Human) joins `Priority`, `Effort`, `Classification` and `Origin` in the mandatory set, so an org that defines it must carry a value on every issue the workflow creates, and the picker reads it first — the `browser-agent` and `human-required` labels remain the fallback for issues written before the field existed. `wf issue-audit` backfills it from an issue's scope rather than leaving a placeholder, because unlike the other mandatory fields this one has an answer for every issue.

**Effort orders the pool, and `--max-effort` narrows it.** Within a priority band, `Low` comes before `Medium` before `High`, and an issue with no estimate sorts as Medium rather than dropping to the end. `wf pick --max-effort low` and `wf candidates --max-effort low` exclude anything bigger, so a short session can ask for work that fits in it.

**`config-audit` fails on a board that cannot be picked from.** A new `board-lane` check reports a missing board, a `project-node-id` that resolves to nothing, and a missing `Backlog` column as critical, and every other missing lane as a warning. Three lanes were added for states that previously had nowhere to go — `Needs refinement`, `Parked` and `Needs attention` — so every lifecycle state now pairs with a column. That takes the board to nine lanes against the enum's eight colours, so 8.2.1's rule that no two share one is kept where it matters and relaxed once: `Parked` and `Done` both take the spare `GRAY`, and every lane an issue passes through on its way to being done still differs from its neighbours.

**Board placement is batched.** Placing thirteen issues used to cost four round trips each; it now costs four in total, whatever the size of the spec, because the Status field is read once per run and the card lookups, adds and column writes are each one aliased request.

### Upgrading

Run `/github-workflow:preflight` (or `wf config-audit`) first — it names everything that has to change. In summary: the project needs a board with a `Backlog` column, the org needs an `Ownership` issue field, and any issue still carrying `status-ready` should have the label removed and its card moved to Backlog. The `status:ready` label itself can then be deleted.

## github-workflow 8.3.0

**Every issue reaches the board, including the ordinary ones.** `issue-apply`
decided a lifecycle lane for each issue it touched and then returned early
whenever the answer was "nothing is wrong", which meant a created code issue
with no blockers got no board card at all — it existed in the repository and
nowhere on the board. That was survivable while the pick pool was a label
query. It is not survivable once the pool is a board column, so the pickable
case now places the card in Backlog like every other case places its own.

**An update that is no longer blocked stops saying it is.** The same early
return left `status-blocked` on an issue whose last dependency had closed, and
its card in Blocked, until the separate `wf unblock` sweep happened to scan it.
The phase now clears the stale label and moves the card. It also reads the
issue's live labels rather than the spec's: an update entry that did not
restate its labels looked unlabelled, so the one path that had to find a stale
label never found one. Dependencies are read for every issue whose lane is
being decided, not only those whose entry restated `blocked_by`, so a
legitimate `status-blocked` is never cleared on the strength of a spec that
simply did not mention it.

**`wf board-move` resolves the column before it adds the card.** The other way
round, an issue destined for a column the board does not have was added to the
board and *then* found to have nowhere to go: the add succeeded, the status
write did not, and the card landed in the board's `No Status` bucket while the
caller was told `moved: false`. A report saying nothing happened, beside a card
that appeared from nowhere, is worse than either. A bad column name now costs
one query and writes nothing, and the failure names the columns the board does
have. Identity and column resolution share that query, so the safer order is
also one round trip cheaper than the one it replaces.

**`report-issue` no longer moves the board by hand.** `issue-apply` does it,
from the issue's own state, so the command's separate board step — which aimed
`status-ready` issues at a `Ready` column many boards do not have — is gone.

## github-workflow 8.2.1

**No two board columns share a colour.** The suggested palette gave Backlog and
Done both GRAY, and Non-code the same ORANGE as In Review, so a board built from
it had two pairs that are indistinguishable in a column header and in every view
grouped by Status. It reached six of ten boards on the org this was written for
before anyone looked. Seven columns now take seven colours, with GRAY spare:
Backlog GREEN, Ready BLUE, In Progress YELLOW, In Review ORANGE, Blocked RED,
Non-code PINK, Done PURPLE.

Documentation only. Nothing reads these values at runtime; `setup` suggests them
when it creates a column, and `wf board-move` resolves a column by name.

## github-workflow 8.2.0

**A merge now releases the work it freed.** Nothing did this before. `wf
post-merge` settles only the issues a pull request *closes*, so a pull request
that closes none reports `settled: []`, which reads as a finished run and is
not: the issues waiting on that work keep their `status-blocked` label, and a
blocked issue is invisible to the picker. On the project this was written for,
a merge left two downstream issues sitting there until the user asked whether
anything had been unblocked.

**New command: `wf unblock`.** It reads every open issue carrying the blocked
label and sorts them five ways.

- **released** — every native blocked-by edge points at a closed issue. The
  label is removed, the board card moves to Backlog, and a comment says what
  happened and why.
- **rescoped** — browser or human work sitting in the blocked lane. The label
  is swapped for `status-non-code`, the card moves to Non-code, and a comment
  says nothing about the work itself has changed. Never released: see the
  non-code lane below.
- **held** — at least one blocker is still open. Untouched.
- **partials** — held, but a blocker has merged something in the last fourteen
  days. Reported, never acted on: a story that ships half of itself stays open
  with correct edges while whatever needed only that half is free, and no
  edge-based rule can see it. The merge has to name the blocker in its **pull
  request title** to count. A body mention is far too weak; tried against a
  real backlog it flagged ten of the eleven held issues.
- **no_edges** — labelled blocked with no dependency edge at all, so nothing
  here can speak to them. Counted rather than listed.

Nothing is released without at least one edge, and that rule is doing real
work rather than being cautious. Two thirds of one real backlog's blocked
issues have no edge, and they are waiting on a bank account, a device pass, a
store upload. Reading "no open blockers" as "release" would put every one of
them in front of an agent that cannot do any of them.

`--dry-run` reports without writing. `--issue N` limits the sweep to one issue.

**`wf post-merge` runs the sweep** and returns it as `unblocked`, whether or
not it settled anything. `--no-unblock` opts out. `wf pick` runs it too when it
finds nothing to pick — that hook already existed as `auto_ready_scan`, and it
had never once worked: it read the body prose rather than the edges, and it
swapped the blocked label for a `status-ready` label that projects on a `none`
ready gate do not have, so its single `gh issue edit` failed and nothing
changed. It now calls the same sweep as everything else.

**A new lane for work no code agent can do.** Browser-agent and human-required
issues used to be parked under `status-blocked`, which was the only label that
kept them out of the pool. That was a hazard rather than a convention: the
sweep above releases anything whose edges have all closed, and both issues its
first real run would have released were `[Manual]` device passes whose blockers
happened to close. They would have gone straight into the code agent's pool.

- New lifecycle label **`status-non-code`** and new board column **`Non-code`**
  (`col-non-code`). Setup creates both; the column is never required, and on a
  board that lacks it the failed move is reported while the label still keeps
  the issue out of the pool.
- New scope label purpose keys `scope-browser` (`browser-agent`) and
  `scope-human` (`human-required`), so the ownership rule is now mechanical
  rather than a sentence in a skill document.
- `status-blocked` goes back to meaning one thing: an open dependency edge.
- `wf issue-audit` reports scope drift — both scope labels on one issue, a
  title prefix that disagrees with the label, scoped work with no
  `status-non-code`, or that label on an issue nothing scopes.
- Scope wins over a dependency. An issue that is both ends up in the lane no
  sweep will release it from, because the scope is a property of the work and
  survives every blocker closing.

**Every issue `wf issue-apply` writes now lands in the lane its own state
names**, and its board card moves to match. Nothing did this in either
direction before: a spec could write a dependency edge and leave the issue with
no lifecycle label at all, so `pick` offered work whose dependency had not been
built yet, and the board showed it in Backlog while GitHub showed it blocked.
`mark_blocked` moves the card too, so an issue returned to blocked mid-run no
longer leaves its card in In Progress.

**The `## Dependencies` prose is gone, not fixed.** A dependency was written
twice, as a native edge and as body prose, and a parser read the prose back. It
was wrong in both directions on one real backlog: it missed a `## Blocked by`
heading whose references sat on the next line, and it read "Nothing. This
**was** blocked by #980" as a live dependency. The two graphs disagreed on nine
of the fourteen issues carrying both, with the prose stale every time.

A sentence is not structured data, so nothing parses one now. `wf issue-apply`
writes the edge and only the edge, `wf pick` and `wf candidates` read the edges
in a single query instead of one call per reference, and `wf candidates`
reports each candidate's `dependencies`, `dependencies_open`, `blocked` and
`scope`. **A body naming a blocker with no edge behind it is not blocked** —
which was already true in effect, since the parser could not see it either.
`wf issue-audit` no longer proposes an edge from prose; there is nothing to
propose from. Where a real dependency exists only as a sentence, add the edge.

## local-workflow 2.13.1

Shared-skill sync only. `body-standard.md`, `story-template.md` and
`feature-discovery` stop telling a writer that `Depends on #N` prose in an
issue body is parsed and holds work back. It is not, in either plugin: the
dependency is the native blocked-by edge, and `github-workflow` 8.2.0 removed
the parser that read the prose. Nothing in this plugin's own behaviour changed.

## github-workflow 8.1.0

**Every issue is now scoped to exactly one party**, and `writing-github-issues`
says which three: a code agent that changes the repository, a **browser agent**
that drives a web console someone has already signed into, and a human for
everything neither can reach.

The browser agent is new. It fills non-credential fields, presses save and reads
identifiers back out. It cannot sign in, clear two-factor, download a file,
accept an agreement or touch anything financial, and it hands back rather than
working around any of those. Because it needs a session a person opened, a
`[Browser]` issue stays out of the pickup pool like a `[Manual]` one.

- New title prefix `[Browser] ` and new scope label `browser-agent`, alongside
  the existing `[Manual] ` and `human-required`. The two scope labels are
  mutually exclusive, and either one is accompanied by `status-blocked`, which
  is what actually removes an issue from selection.
- `strip_title_prefix` already leaves any prefix outside `TITLE_PREFIX_KINDS`
  alone, so `[Browser]` survives with no code change. Its docstring now says so
  rather than naming only `[Manual]`.

**Behaviour change worth reading before upgrading.** The old rule said an issue
that is mostly automatable with one human prerequisite keeps its `[Manual]`
prefix and stays whole. That is reversed: **split it**. Raise the other party's
work as its own issue and link the two with `Blocked by #N` in both directions.

The old shape looks finished and is not. A code story that does its half and
says "then a person sets the value" sits in the backlog, gets picked up, gets a
merged pull request, and the console step is never done because it never had a
card of its own. The test is what the issue produces: a commit, a saved console
form, or neither. Two answers means two issues.

Issues already written under the old rule keep working. Nothing rewrites them,
and a `[Manual]` issue with a mixed body is still a valid `[Manual]` issue; it
is just no longer what this skill will write.

## github-workflow 8.0.2

**Fixed:** `board-move --column col-backlog` now finds the column. The purpose
key resolved to a column named `Todo`, which is what GitHub calls the first
column on a new Projects v2 board, while the purpose key itself and every other
reference in the plugin call it `Backlog` — `templates/default-labels.md`, the
`ClaudeProject.md` template and `commands/report-issue.md`. Any board renamed to
match its own configuration therefore took every board move except the one to
the backlog, and that one failed quietly, because a board mirrors the lifecycle
labels and a failed move is deliberately never fatal.

`setup` now renames a board's default `Todo` column to `Backlog` instead of
adopting the name, passing the existing option id back so nothing sitting in the
column moves. `BOARD_COLUMN_NAMES` has a test pinning its values, not only its
keys, since the values are what `board_move` looks a column up by.

## github-workflow 8.0.0 / local-workflow 2.13.0

**Breaking (github-workflow):** the `pr-description` skill is renamed
`pr-body`. Call `/github-workflow:pr-body` instead. local-workflow's
`pr-description` is unchanged and keeps its name, because the two now
write genuinely different bodies and a shared name hid that.

- **One standard behind every issue and pull request body.** The rules
  that were half-stated in `pr-description` and half in
  `writing-github-issues` now live once, in
  `skills/_shared/body-standard.md`: the section vocabulary, the Summary
  and bullet rules, the title rules, the style, and what never appears.
  Those skills are now entry points over it and hold only what genuinely
  differs, so an issue and a pull request read the same way. Each entry
  point has its own slash command, so the two pull request formats cannot
  be reached by mistake.

- **Bodies are never hard-wrapped.** Each paragraph is one line, however
  long it runs. GitHub reflows markdown to whoever is reading it, so
  wrapping at 72 or 80 columns only fixed the breaks where they suited
  nobody and made every later edit rewrap a paragraph. The worked
  examples in both skills were themselves wrapped, which is what taught
  the habit; they are not any more.

- **A pull request body has a fixed shape.** `## Summary`, `## Changes`,
  `## Test plan`, in that order, every time, with `Closes #N` at the end
  and no invented headings. Previously the body was a `##` section per
  component, so no two pull requests looked alike. `execute` and
  `bulk-execute` now build their bodies from that shape rather than
  describing their own.

- **The plugins' own instruction files are unwrapped too.** Every skill,
  command, template, reference and doc in the repo is now one paragraph per
  line. They were the examples the model copied when it wrapped a body, so
  the rule and the files that teach it now agree. Content is unchanged: the
  pass preserved every heading, table row, list item and fenced code block
  byte for byte.

- **Issues a person has to finish are marked uniformly** (github-workflow):
  `[Manual]` at the front of the title, the existing `status-blocked`
  label, and a `## Manual step` section saying what has to be done and
  why. The three go together. `[Manual]` is the only title prefix the
  workflow keeps, because nothing native records that an issue needs a
  human, and story selection already skips `status-blocked`.

## local-workflow 2.12.0

- **`feature-discovery` writes one spec.** Where the host plugin provides
  `wf issue-apply` (github-workflow does), the whole story tree — titles,
  bodies, native types, fields, labels, parents and dependency edges — is
  created in a single command rather than created and then upgraded. Each
  body goes in its own file that the spec names, so nothing is hand-built
  into a JSON string. No `type-*` label and no `[STORY]` title prefix is
  written any more.

## github-workflow 7.0.0

The native issue type is now the only thing that says what kind of work an
issue is, and one command writes every issue.

**Breaking.** A `type-*` label classifies nothing any more, on any project.

- **`type-*` labels are gone from the label map.** `type-story`,
  `type-bug`, `type-security`, `type-debt` and `type-arch` are no longer
  purposes the tooling knows how to use. `wf config-audit` reports a
  project whose `## Label Map` still maps one (`type-label-deprecated`,
  a warning) and tells you which rows to delete. The labels themselves can
  stay on old issues; nothing reads them.
- **`## Issue Prefixes` is gone** from the `ClaudeProject.md` template and
  the spec. Titles carry no `[BUG]`, `[STORY]` or `[DEBT]` prefix.
- **`wf pick --mode feature|maintenance` needs native issue types.** It
  filters on the `issueType` field alone; an issue the org has not typed is
  out of the pool and named on stderr instead of being guessed at from a
  label or a title prefix. A project whose backlog carries no native type at
  all now exits `no-capabilities` (21) saying so, where it used to filter by
  label. `--mode story` is unaffected. To migrate: enable issue types for the
  org, then run `wf issue-audit` and apply the spec it proposes — it reads
  the old `type-*` labels and `[PREFIX]` titles precisely so it can backfill
  from them.

**One write path for issues.** `report-issue` and `feature-discovery` both
create issues through `wf issue-apply` now — one spec carrying the title,
body, native type, `Classification`, field values, labels, parent, blockers
and milestone, applied and read back in one request. Neither calls
`gh issue create`, and neither creates a label-only issue and upgrades it
afterwards. That two-step is why the board held half-classified issues.

- `issue-apply` strips a `type-*` label and a `[BUG]`-style title prefix off
  every issue it writes, on every org, and reports what it dropped.
- New spec key **`body_file`**: name a file and the body is read from it, so
  fenced code, backticks, `$` and quotes are never hand-built into a JSON
  string. The spec file keeps saying `body_file` after a write-back.
- New spec key **`milestone`**: an open milestone's title, so sprint
  placement rides in the same write. A title that names no open milestone
  fails the spec before anything is written.
- **A body always goes in a file.** `templates/body-file-write.md` now says
  so as a rule and says how — write the file with the Write tool rather than
  a shell heredoc, and if it must be the shell, a quoted heredoc. This
  covers pull request bodies and comments too.

**How issues are named.** `writing-github-issues` now carries the title
standard explicitly: a verb-first outcome phrase, sentence case, no trailing
full stop, roughly 70 characters or fewer, identifiers exact, and no
metadata in the title at all — no kind prefix, no priority, no size, no
sprint, no component tag. GitHub renders the type, the labels and the fields
beside the title already.

## github-workflow 6.5.1

Three ways the picker and the config audit disagreed with their own
documentation.

- **`pick` now skips parked issues.** Under `ready-gate: none` the only
  lifecycle label it excluded was `status-blocked`, so a `status-parked`
  issue a human had deliberately set aside came straight back as a
  candidate — and so did one that was in review or needed attention. All
  six unavailable states are now filtered for every ready-gate, in one
  place, so a gate cannot have its own answer. `status-ready` is the only
  pickable lifecycle state; an issue carrying no lifecycle label at all
  stays eligible, which is what `ready-gate: none` relies on.
- **The `board-column` and `both` ready-gates worked at all.** Their query
  asked GitHub for 200 board items in one page, which is rejected outright
  with `EXCESSIVE_PAGINATION`, so `pick` failed with `candidate fetch
  failed` on every project using them. Now paged 100 at a time.
- **`config-audit` no longer warns about the one asymmetry it calls
  correct.** `Parent` is deliberately not pinned to `Epic` — an epic is the
  parent — and the audit said so in the fix text of the warning it raised
  about it. A correctly configured org now audits clean.

## local-workflow 2.11.1

- `feature-discovery` now says which of the two priority tracks orders the
  backlog: the native field, with the `priority-*` label as the fallback.

## github-workflow 6.5.0

`pick` now orders the backlog by the org's native **Priority** field and
reads the native **Classification** field, instead of inferring both from
labels.

- **The pool is ordered by the `Priority` field.** `Urgent → High →
  Medium → Low`, then lowest issue number, exactly as before. An issue
  whose field is empty falls back to its `priority-*` label, and `pick`
  says on stderr which candidates that applied to, so an unset field is
  visible rather than silent.
- **`candidates` reports it too.** Each entry carries its `priority` field
  value (`null` when unset) and the payload carries `label_ordered_count`.
- **Native type filtering works at all now.** The old lookup asked for 200
  issues in one page, which GitHub rejects with `EXCESSIVE_PAGINATION`, so
  every org silently fell back to labels. It is now paged 100 at a time.
- **Maintenance mode reads `Classification`.** A native `Feature` counts as
  maintenance work when its `Classification` says so (single- or
  multi-select). A `Feature` with no classification is routed by its
  declared kind rather than dropped.
- Labels remain the fallback throughout: no field value, an unrecognised
  option name, or a failed lookup all fall back to the label, and the
  workflow *state* labels (`status-ready`, `status-blocked`,
  `needs-refinement`, `claude-ready`) are unchanged — the org has no
  equivalent field for them.

## github-workflow 6.4.1

Claiming a story with `--checkout` crashed on any org that defines a
`Start date` field, and the start-of-run cleanup could delete tracked
files.

- Fixed: `wf pick --checkout` raised `ValueError: too many values to
  unpack` while stamping the start date, because `set_issue_fields`
  answers three values and two were read. It fired after the claim, the
  label, the assignment and the board move had all landed, so the run
  exited non-zero with no JSON result and looked failed when it had
  succeeded. Nothing showed it until an org defined the field, which is
  what makes the mutation reachable at all.
- Fixed: the board move and the start-date stamp are both best-effort,
  but an exception in either stopped `checkout_branch` from running,
  leaving a claimed story with no branch to work in. Both now report an
  unexpected failure in their own result message and the branch is
  created regardless.
- Fixed: the `execute` and `bulk-execute` start-of-run blocks swept
  `.claude/claim-*.sha` with a plain `rm -f`, which stages the deletion
  of those markers in a project that commits them, and can delete a PR
  claim held by a review session sharing the checkout. The sweep now
  covers untracked `claim-issue-*.sha` only.

## github-workflow 6.4.0 · local-workflow 2.11.0

Consolidation pass across both plugins. No behaviour changes to any
workflow; the changes are to what the instructions say and how much of
it there is.

- Changed: the output standard every skill and command carries is now one
  block naming the three files that govern a reply (how it reads, what it
  contains and in what order, and what must never appear) instead of two
  paragraphs restating them. Roughly 45% shorter, in about 30 files.
- Fixed: `code-review` Step 2 said both "make no changes and move on" and,
  a paragraph later, that a lost claim should be retried against other
  candidates. It now says the first, once. The undefined term "Acquire" is
  gone, and the claim-ordering rule is a heading sentence rather than a
  run-on inside an unrelated exit-code bullet.
- Fixed: `code-review` Step 7 skipped from 7d to 7f, and its "do not fix"
  list sat under *Push* rather than under triage. Renumbered to 7a–7e with
  the exclusions where the triage happens.
- Removed: the runtime-variant compiler in `sync-skills.sh` and
  `sync-skills.ps1` (~190 lines of duplicated logic). It compiled
  `github-workflow/templates/runtime/worktree-hygiene.md`, which nothing
  ever loaded. The rationale it stripped now lives in
  `docs/rationale/worktree-hygiene-rationale.md`, matching every other
  template, and the template itself is 30 lines shorter at runtime.
- Fixed: the instruction-token footprint budgets in CI sat ~48% above what
  the files actually measure, so the gate had been passing vacuously.
  Re-ratcheted to measured + 2%, and the accreted recalibration history
  replaced by one statement of the convention.
- Fixed: `banned-patterns.md` banned words the plugins require as names —
  *harness*, *ecosystem*, *framework*, backlog *refinement*. Names are now
  explicitly exempt; the ban is on reaching for the word as filler.
- Fixed: both plugin READMEs told you to install with `--plugin-dir` and
  said the marketplace was unpublished. `github-workflow`'s claimed 8 slash
  commands (there are 4) and listed its skills twice; `local-workflow`'s
  omitted `debugging`, `doc-writer`, `security-audit` and `preflight`, and
  described six shared skills as local-only.
- Fixed: the shared-skill count (15, was stated as 12), the `ClaudeProject.md`
  skill list, and a dangling path in `docs/rationale/bulk-execute-rationale.md`.
- Changed: the "how to edit a shared skill" procedure was written out in
  three places. `CLAUDE.md` now holds it; `README.md` and
  `_shared-skills/MANIFEST.md` point there.
- Moved: the internal consumer inventory out of the public marketplace
  README into `docs/consumers.md`.

## github-workflow 6.3.0

- Fixed: a capability lookup that came back `NOT_FOUND` was recorded as
  `owner_kind: user`, filing an organisation away as a personal account. GitHub
  returns that error when the signed-in account may not see the org at all, so
  the result was a cache saying the org has no issue types and no fields, with
  no expiry — after which every issue was created with no type, no field values
  and no error anywhere. `NOT_FOUND` now counts as a denial alongside
  `FORBIDDEN` and `UNAUTHORIZED`, and an empty result is only believed when it
  carries the current cache schema, so a cache written by an earlier version
  heals itself on the next run instead of waiting for someone to know about
  `--refresh`.
- Fixed: `issue-audit` reported a `Classification` gap on issues that were
  classified correctly. It required the value to agree with the issue's kind,
  but `Classification` is a multi-select describing what the work touches, so a
  story marked `Documentation` or `Performance` was telling the truth. It now
  reports only genuine incompatibilities — a story classified `Bug Fix`, a bug
  classified `New Feature`.
- Fixed: `issue-audit` checked every org field, including Start date, Target
  date, Parent and Status reason, which nobody sets on most issues. On one
  69-issue backlog that produced 275 findings that no amount of work could
  clear, which made the audit useless as a check. It now checks the four
  mandatory fields only. The same backlog now reports two findings, both real.
- Fixed: an untyped issue was routed by looking its declared kind up in the
  type map, which put `[CHORE]` in feature mode and made `[FEATURE]` and
  `[EPIC]` vanish from every mode. Feature and maintenance now have their own
  explicit kind sets.
- Changed: `issue-apply` says on stderr when a spec creates an issue that names
  no labels. Nothing else supplies them, so such an issue carries no ready-gate
  label and no priority and `pick` will never select it.
- Changed: `setup` gained an `issues` focus and a step that audits the
  backlog's metadata, so `issue-audit` is reachable from a command rather than
  only from the CLI. Its exit-21 guidance now separates "the account may not
  look" from "the org genuinely has none", which are opposite situations that
  read identically.
- Changed: `report-issue` lost a redundant step that re-applied labels the
  previous step had already set, and both of its command samples now include
  the lifecycle label — without it the issue is filed but never picked up.
- Changed: the audit spec path is reported relative to the repository, and
  `.claude/issue-audit-spec.json` is now ignored by git like every other `wf`
  scratch file.

## github-workflow 6.2.1

- Changed: the parent an issue's body claims is now read only under
  `issue-audit --parents`, and a routine audit no longer proposes one. 6.2.0
  added the parsing to backfill a hierarchy that had been written in prose and
  never applied, which it did. Going forward it re-derives something the
  pipeline already knows: `feature-discovery` writes `"parent"` into the spec
  that creates a story, so on a repo whose issues arrive that way every issue
  that names its epic in the first line was reported as a gap carrying a value
  it already had. The capability stays, because a backlog written before any of
  this existed and an issue typed into the GitHub UI still have nowhere else to
  say it — it just has to be asked for. `missing-parent`, `parent-closed` and
  `parent-differs` are `--parents` only.

  The dependency half is deliberately **not** gated. `parse_dependencies` is
  not backfill code at all: `wf pick`, `wf candidates` and the unblock sweep
  read it on every run, and before 6.2.0 it classed four stories on one backlog
  as meta-issues that `execute` could never select, and reported a fifth
  blocked on the strength of a prose mention.

## github-workflow 6.2.0

- Added: `issue-audit` now proposes the **parent** an issue's body claims. An
  issue whose first line says `Part of the Cadence Plus epic (#959)` and which
  GitHub renders as free-standing was invisible as a child — the epic showed no
  sub-issues, and nothing anywhere reported that the two disagreed. Nothing in
  the plugin had ever read that sentence, though `issue-apply` could already
  write the relationship, so the capability existed and the audit simply never
  asked for it. On the backlog this was found in, one epic had 21 issues
  claiming membership and zero children. An issue that already has *a* parent
  is reported and left alone: a deeper parent is usually the more specific
  truth, and reparenting would flatten a hierarchy somebody built on purpose.

- Fixed: `parse_dependencies` treated every bare `#N` under a `## Dependencies`
  heading as a blocker. Real bodies put all of this under that heading —
  `Changes the scope of #982 and #1000`, `Supersedes #981`, `None of the three
  manual tasks block it`, `Depends on nothing. #863 does not have to land
  first` — so the edges it proposed pointed the wrong way, named work the body
  says is explicitly *not* required, and made issues block each other for
  merely mentioning each other. Measured against one 70-issue backlog it
  proposed 44 edges of which seven formed cycles, and the whole set had to be
  discarded by hand. A marker now has to sit in front of the reference, a
  negated marker (`No longer blocked on #1004`) is excluded, and a clause about
  some other issue (an epic's status list) no longer contributes the epic's own
  edges.

- Fixed: a dependency marker only ever captured the **first** reference after
  it, so `Depends on #977 and #1032` silently became one edge. This was the
  quieter half of the same defect and cost roughly half the real edges in the
  backlog measured.

- Added: `Blocks #N` is read and folded onto the issue it names. The edge
  belongs to the other issue, so only a whole-repo pass can place it, and until
  now nothing did — in practice the provisioning task is the one that knows
  what it holds up, and none of that reached the graph.

- Added: `NATIVE_TYPE_PREFERENCES`, so an org that has added a `Chore` issue
  type gets `Chore` for `tech debt` and `chore` rather than the `Feature` that
  GitHub's five defaults force. `NATIVE_MAINTENANCE_TYPES` gains `Chore` with
  it, which is not cosmetic: without it a backlog that types its debt correctly
  empties its own `execute mode=maintenance` pool, because the filter kept only
  `Bug`.

- Fixed: `issue-apply` refuses a spec entry that leaves a mandatory field blank
  and does not first check whether the issue already carries one, so an entry
  the audit proposed purely to add a parent or an edge was rejected for
  "missing" a value that was sitting on the issue. The audit now repeats the
  existing value, which makes the write a no-op and lets the spec round-trip.

- Fixed: `skills/bulk-execute/references/set-selection.md` told an agent to
  return a dropped story to the backlog with a literal `--add-label
  status-ready`. A project that renamed the label, or that runs the `none`
  ready-gate and has no ready label at all, got the whole `gh issue edit`
  refused — including the unassign, so the story stayed claimed by an agent
  that had already walked away. Both label names now resolve through the
  project's label map, and the ready label is dropped entirely under the `none`
  gate.

## github-workflow 6.1.3

- Fixed: `setIssueFieldValue` declared its `issueFields` variable as
  `[IssueFieldCreateOrUpdateInput!]` where the input object requires
  `[IssueFieldCreateOrUpdateInput!]!`, so GitHub rejected **every** field write
  with "Nullability mismatch on variable $f". Nothing about the values being
  sent was wrong, which is why the failure read as a data problem. All issue
  field writes went through this one function, so while it was malformed no
  issue metadata reached GitHub at all: `issue-apply` set native types happily
  and then failed on all four mandatory fields, and `set_start_date` never
  stamped a date. Every existing test of that path mocked the layer the defect
  was in, so the query itself is now asserted directly.

## github-workflow 6.1.2

- Fixed: a failed org capability lookup was written to
  `.claude/issue-fields-cache.json` and then trusted forever, so the plugin fell
  back to labels in silence. `resolve_org_capabilities` only refused to cache a
  capability GitHub named in a `FORBIDDEN` error, but an under-scoped or expired
  token can also answer with empty `issueTypes` and `issueFields` and no error at
  all. An org answering with neither types nor fields is no longer cached, and an
  all-empty cached record is now re-queried rather than trusted, so a cache that
  was already poisoned heals itself without anyone knowing to pass `--refresh`. A
  user-owned repo genuinely has neither, so a new `owner_kind` key marks that
  empty as deliberate and keeps it a cache hit.

## github-workflow 6.1.1

- Fixed: on a type-capable org, `execute --mode feature`/`--mode maintenance`
  silently dropped an issue that had no native issue type set yet, instead of
  falling back to its `type-*` label or `[PREFIX]` title. An org with zero
  typed issues got an empty pool from either mode with no error — plain
  `execute` (story mode) was unaffected, which is why it went unnoticed.
  `filter_by_native_type` now classifies an untyped issue the same way the
  label path would, and `wf pick`/`wf candidates` report how many candidates
  were classified this way, pointing at `wf issue-audit` to backfill the
  native type.

## github-workflow 6.1.0

- `## Issue Types & Fields` in `templates/ClaudeProject.md` is a complete,
  required section with a capability row, a field-name table and a
  *Missing* table, so a repo scaffolded from it cannot end up without one.
- `/github-workflow:setup` writes that section from `wf org-capabilities`
  rather than a static default, and writes it **even when the org has no
  native types** — saying so explicitly instead of leaving it out.
- `CHANGELOG.md`, consumer-pickup instructions and a consumer inventory
  added.

## github-workflow 6.0.0 — breaking

The workflow's mechanism moved out of markdown procedures and into the `wf`
CLI. Three things break for an existing consumer.

### Metadata that was best-effort is now mandatory

Issue creation goes through `wf issue-apply`, which **refuses** a spec that
leaves `Priority`, `Effort`, `Classification` or `Origin` blank. Commands
that previously created an issue with empty fields — and reported success —
now fail naming the issue and the field.

This is the point of the release. In one consuming repo the old
best-effort path produced 7 typed issues out of 82, no field values at all,
and no error anywhere.

**What to do:** make sure the four fields exist in your org's *Issue
fields* settings before upgrading. `Origin` is the one GitHub does not
create by default. Then run `/github-workflow:setup` so
`ClaudeProject.md` carries a `## Issue Types & Fields` section written from
your org's live capabilities. `wf issue-audit` reports which of your
existing issues are missing metadata and writes a backfill spec; `wf
config-audit` reports configuration problems, including a missing section.

### The inline fallbacks are gone

`execute` and `bulk-execute` previously carried a markdown copy of the
selection and claim procedures, used when Python was unavailable. The copy
drifted, nothing tested it, and it has been deleted.

**Python ≥ 3.8 is now a hard prerequisite** for those commands. Without it
they fail naming the missing prerequisite rather than running a second,
untested implementation. Run `/github-workflow:setup wf` to pin a
dedicated virtualenv. `code-review` keeps its own PR-selection fallback,
which detects SHA-changed PRs that `wf` cannot.

### Nine markdown templates were deleted

Any repo-local documentation citing these by path is now broken:

`templates/issue-fields-resolution.md`, `templates/board-resolution.md`,
`templates/story-selection.md`, `templates/story-selection-auto-ready.md`,
`templates/claim-procedure.md`, `templates/sibling-pr-lookup.md`,
`templates/label-reference.md`, `templates/reap-claims.md`, and
`skills/execute/references/inline-fallback-prewarm.md`.

Their behaviour is now `wf claim`, `wf claim-release`, `wf claim-reap`, `wf
board-move`, `wf sibling-pr`, `wf handoff`, `wf pick`, `wf issue-apply` and
`wf org-capabilities`. The review-state label table and the label read-back
policy moved into `templates/default-labels.md`; every `*-rationale.md`
moved to `docs/rationale/`, out of the agent read path.

### Also in this release

- New exit code **27 `lost`** — a claim another agent holds.
- `wf claim` applies the human-visible ownership marker (assignment plus
  the in-progress label, or the `reviewing` label on a PR), so ownership
  outlives the session that took the lock.
- `wf pick --checkout` sets the `Start date` field where the org has one.
- `## Issue Types & Fields` is a **required** section of
  `ClaudeProject.md`. It is required even on an org with no native types,
  because "this org has none" and "nobody wrote this section" otherwise
  look identical at runtime.

## local-workflow 2.10.0

- `feature-discovery` creates issues through `wf issue-apply` under
  github-workflow, so a discovery run classifies what it files instead of
  leaving the fields blank. No change on the local path.
