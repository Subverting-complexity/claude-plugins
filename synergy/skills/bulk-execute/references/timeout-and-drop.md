# Bulk-execute — resizing, dropping and the 6-hour timeout

Read this only when a group held to a budget does not fit the session budget, a story has to be dropped, a run that cannot start an agent has nearly filled its context, or the 6-hour timeout is reached.

- **A set with no budget is never cut for its size.** `budget` is `null` in `.claude/bulk-set.json` when a person named the stories. Build all of them, unless the timeout, the API quota or a red gate stops the run.
- **No agent can be started.** Every story is then built in this context. When it is nearly full, treat it as the timeout below, whatever the set.
- **Re-size a group held to a budget at Phase 3.** If the plan does not fit, drop stories before writing any code (`references/set-selection.md`, **Dropping a story**).
- **A pull request only ever closes stories it built.** If the run has to stop with stories unbuilt, drop them and open the PR for what was built.
- **6-hour timeout.** Before each wave and each phase, check the elapsed time. Past 6 hours: commit and push, drop the unbuilt stories, then run Phase 7 for a real pull request covering the built ones and carry on into Phases 8 to 10. A group not yet started is dropped whole (`wf drop-group`). If nothing is shippable, leave the branch pushed, hand every claimed issue to a person with `wf block --issue {number} --body-file {file} --non-code human`, the comment listing what remains, file follow-ups, and run **Exit cleanup**.
