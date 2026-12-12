# Open or update the pull request

Read this only when the person asks you to open or update the pull request on GitHub, such as after `build`. `execute` and `bulk-execute` open their own pull requests and never read this file.

1. **Check the branch.** Run `git branch -vv`. The branch must track `origin/{branch}` or nothing. If it tracks the default branch, run `git branch --unset-upstream` first, because a push would then go straight to the default branch.
2. **Check the branch on the remote.** Get the owner and the repository from the remote URL in `git branch -vv` output or from the person. Run `gh api repos/{owner}/{repo}/branches/{branch}`. If the branch is not there, tell the person, and push it only when they ask, always with the remote and the branch named: `git push -u origin {branch}`. If the local branch has commits that the remote does not have, say so: the pull request shows only what is pushed.
3. **Look for an open pull request:** `gh pr list --repo {owner}/{repo} --head {branch} --state open --json number,title,url`. If one exists, offer to update it, not to open a second one.
4. **Write the body to a file** by `templates/body-file-write.md`.
5. **Show what you will do:** the title, the body and the command. Do nothing on GitHub before 1 confirmation.
6. **Run 1 command.** Add no reviewers, labels, auto-merge or draft mode unless the person asks.

   ```bash
   gh pr create --repo {owner}/{repo} --base {default branch} --head {branch} --title "{title}" --body-file {file}
   gh pr edit {number} --repo {owner}/{repo} --title "{title}" --body-file {file}
   ```

7. **Give the person the link,** with the pull request number and title.

If a hook blocks a command, tell the person what it blocked. Do not look for another way to make the write.
