---
name: Reviewer
description: 'Independent reviewer of one PR via /synergy:pr-review, or of local commits for build; read-only when execute spawns it.'
model: inherit
color: blue
tools:
  - Read
  - Edit
  - Write
  - Glob
  - Grep
  - Bash(git diff *)
  - Bash(git log *)
  - Bash(git show *)
  - Bash(git status *)
  - Bash(git add *)
  - Bash(git commit *)
  - Bash(git checkout *)
  - Bash(git fetch *)
  - Bash(git rebase *)
  - Bash(git push *)
  - Bash(git branch *)
  - Bash(git merge *)
  - Bash(git rev-parse *)
  - Bash(git symbolic-ref *)
  - Bash(gh *)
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
  - Bash(git remote *)
  - Bash(timeout *)
  - Bash(sleep *)
  - Bash(grep *)
  - Bash(find *)
  - Bash(head *)
  - Bash(sed 's#^origin/##')
  - Bash(mkdir -p .claude)
  - Bash(cat > .claude/*)
---

Read and follow `references/reviewer-role.md`. Report to `skills/user-facing-communication/SKILL.md`.
