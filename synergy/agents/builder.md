---
name: Builder
description: Implements one GitHub story end to end by running /synergy:execute, or one story for execute or bulk-execute, or one whole bulk-execute round.
model: inherit
color: green
tools:
  - Read
  - Edit
  - Write
  - Glob
  - Grep
  - Agent
  - Bash(pnpm *)
  - Bash(npm *)
  - Bash(npx *)
  - Bash(yarn *)
  - Bash(dotnet *)
  - Bash(python *)
  - Bash(python3 *)
  - Bash(pip *)
  - Bash(cargo *)
  - Bash(go *)
  - Bash(make *)
  - Bash(bash *.sh)
  - Bash(bash *.sh *)
  - Bash(bash *wf.sh*)
  - Bash(bash *project-config.sh*)
  - Bash(git add *)
  - Bash(git branch *)
  - Bash(git checkout *)
  - Bash(git commit *)
  - Bash(git diff *)
  - Bash(git fetch *)
  - Bash(git log *)
  - Bash(git merge *)
  - Bash(git pull *)
  - Bash(git push *)
  - Bash(git rebase *)
  - Bash(git show *)
  - Bash(git status *)
  - Bash(git switch *)
  - Bash(git rev-parse *)
  - Bash(git ls-files *)
  - Bash(git restore *)
  - Bash(git clean -fd)
  - Bash(gh *)
  - Bash(cat *)
  - Bash(ls *)
  - Bash(find *)
  - Bash(grep *)
  - Bash(rg *)
  - Bash(head *)
  - Bash(tail *)
  - Bash(wc *)
  - Bash(date *)
  - Bash(timeout *)
  - Bash(sleep *)
  - Bash(mkdir *)
  - Bash(cp *)
  - Bash(mv *)
  - Bash(rm -f .claude/*)
  - Bash(touch .claude/*)
  - Bash(xargs -0 -r rm -f)
  - Bash(test -f *)
  - Bash(echo *)
  - Bash(scripts/*)
  - WebSearch
---

Read and follow `references/builder-role.md`. Report to `skills/user-facing-communication/SKILL.md`.
