#!/usr/bin/env bash
# SessionStart hook: tells Claude not to add AI attribution, unless the
# project allows it. A project allows it with an `ai-attribution` row set to
# `allowed` in the `## AI Attribution` section of its ClaudeProject.md; with
# no row, no file, or any other value, the sentence is printed.
# scripts/attribution_guard.py reads the same row the same way, so the
# sentence and the guard agree.
#
# It runs at every session start, and a process start costs tens of
# milliseconds on Windows, so everything below is a bash built-in: no cat,
# sed, grep or dirname. It also has to run under the bash 3.2 macOS ships, so
# there is no ${var,,}; nocasematch does the case folding.
# count-tokens.sh counts the longest `say` line as this hook's every-chat load,
# so the message is one literal `say '...'` line.

say() {
    printf '%s\n' "$1"
    exit 0
}

shopt -s nocasematch

# The event names the working directory; fall back to the shell's own. JSON
# escapes a Windows path's backslashes, and a forward slash works in its place.
input=
[ -t 0 ] || IFS= read -r -d '' input
dir=
cwd_re='"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
if [[ $input =~ $cwd_re ]]; then
    dir=${BASH_REMATCH[1]}
    dir=${dir//\\\\//}
fi
[ -n "$dir" ] && [ -d "$dir" ] || dir=$PWD

# Walk up to the directory holding .git, a directory or a worktree's file. The
# root is the empty string, so "$dir/.git" is /.git there; a drive root such as
# C: has no slash left to strip, so its parent is itself and the walk ends.
dir=${dir%/}
root=
while :; do
    if [ -e "$dir/.git" ]; then
        root=$dir
        break
    fi
    parent=${dir%/*}
    [ "$parent" = "$dir" ] && break
    dir=$parent
done

# The first `ai-attribution` row of the `## AI Attribution` section. The
# heading may carry a `(...)` suffix, and the section ends at the next heading
# of the same or a higher level, as wf_config reads every section.
value=
file=$root/ClaudeProject.md
if [ -n "$root" ] && [ -f "$file" ]; then
    heading_re='^(#{1,6})[[:space:]]*AI Attribution[[:space:]]*(\(.*\))?[[:space:]]*$'
    any_heading_re='^(#{1,6})[[:space:]]'
    row_re='^\|[[:space:]]*`*ai-attribution`*[[:space:]]*\|([^|]*)'
    level=
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        # A row may be indented, as the guard reads it.
        line=${line#"${line%%[!$' \t']*}"}
        if [ -n "$level" ]; then
            if [[ $line =~ $any_heading_re ]] && [ "${#BASH_REMATCH[1]}" -le "$level" ]; then
                break
            fi
            if [[ $line =~ $row_re ]]; then
                value=${BASH_REMATCH[1]}
                # Match the guard's ASCII trimming on every Bash locale.
                value_space=$' \t\r\n\f\v'
                value=${value#"${value%%[!$value_space\`]*}"}
                value=${value%"${value##*[!$value_space\`]}"}
                break
            fi
        elif [[ $line =~ $heading_re ]]; then
            level=${#BASH_REMATCH[1]}
        fi
    done < "$file"
fi

[[ $value == allowed ]] && exit 0
say 'Never add AI attribution to a commit, PR or comment.'
