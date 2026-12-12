# A branch from `build`

Read this only when the branch came from `build`. Its work folder holds what the commits do not show. Find it: the `.claude/work/*/state.md` that names the current branch. If none names it, describe the branch from the commits alone. In either format:

- Read `spec.md` for the reason and the approved behaviour, and `report.md` for the test results and the manual test steps. If `state.md` does not show `Build step finished: 10`, tell the person that the build is not finished before you write.
- Take the issue to close from the source in `state.md`.
- In the test section (`## Test plan` in the fixed shape, `## Testing` in the component format), list only what passed: the tests from the approved tables, by table name and rows, and the checks that ran. Copy the manual test steps for each row that is not tested locally from `report.md`; do not write new ones.
- Keep open review findings, questions, assumptions and failing checks out of the body. Give them to the person in your reply.

When the person also asks you to open or update the pull request on GitHub, follow `open-pr.md` in this folder.
