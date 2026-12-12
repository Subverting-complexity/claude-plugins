# Build: when things go wrong

Read this only when a step is blocked or fails, or when the run meets one of the cases below. **Start clean** is in `templates/worktree-hygiene-local.md`, and the **Exit cleanup** is in `skills/build/SKILL.md`.

- **Blocked.** If a step cannot continue, such as a missing tool, a broken environment or an answer that only the person can give, tell the person what blocks the run and what you need. Then do the Exit cleanup: commit any real partial work, and discard the noise. Never `git stash` it. Record the last step finished in `state.md`, so a new session can resume.
- **An approved row cannot be met.** Stop work on that row. Report which row, what it expects and what the code does. Do not change the row or its test. Build the other rows if they do not depend on it.
- **The approach is wrong.** If the plan turns out to be wrong, and more work would make the code worse, stop. Discard only this run's changes: `git restore -- {path}` for a changed file, and `git clean -fd -- {path}` for a new file. Never touch the files in the list in `state.md`. Report what you tried and why you stopped, so the next attempt starts from that.
- **Only part of the work passes.** Commit the part whose tests pass, as its own commit. Leave out the part that fails, and say exactly what remains, with enough detail that a new session can finish it.
- **An unrelated bug.** Report it. Do not fix it in this run, unless it is very small and in the same code.
- **The run gets too long.** Finish the current step, commit, record the last step in `state.md`, and tell the person to resume in a new session in the same checkout. A split of the work is decided in the interview of the `spec` skill, not here.
