#!/usr/bin/env python3
"""PreToolUse guard against AI attribution.

A commit message, pull request, issue or comment that says an AI wrote it
(`Co-Authored-By: Claude`, "Generated with Claude Code") is denied. Claude
Code adds those lines by default, so the check stops a run that follows that
default.

A project allows the lines with an `ai-attribution` row set to `allowed` in
the `## AI Attribution` section of its `ClaudeProject.md`. With no row, no
file, or any other value, they stay blocked. The setting is read only once a
line is found, so an ordinary call costs no file read.

The plugin does not check where a call writes. That belongs to a guard on
the machine, which knows which owners and organisations the person trusts.

The script always prints one line, `{}` when it has nothing to say, so the
hook can tell it ran from an interpreter that did not.
"""
import json
import os
import re
import sys

# The hook keeps the first interpreter that prints an answer. One too old for
# this script would be kept too, so it exits without printing and the hook
# tries the next.
if sys.version_info < (3, 7):
    sys.exit(1)

# The lines Claude Code adds to say an AI wrote a commit or a pull request.
ATTRIBUTION = re.compile(
    r'co-authored-by:[^\n]*(claude|anthropic)|generated with[^\n]*claude'
    r'|noreply@anthropic\.com|reviewed with claude code'
    r'|co-authored-by:[^\n]*\b(?:codex|chatgpt)\b'
    r'|(?:generated|reviewed) with\s+(?:openai\s+)?(?:codex|chatgpt)\b', re.I)
# A shell call that writes a commit message, or posts to GitHub.
WRITES_TEXT = re.compile(r'\bgit\b[^\n;|&]*\bcommit\b|\b(gh|hub)\b', re.I)

# Words in an MCP tool name that change something.
WRITE_VERBS = {
    'create', 'update', 'delete', 'add', 'remove', 'set', 'set-vote', 'vote',
    'abandon', 'complete', 'reactivate', 'run', 'trigger', 'queue', 'import',
    'link', 'unlink', 'approve', 'merge', 'note', 'comment', 'close',
    'reopen', 'revoke', 'retry', 'rerun', 'cancel', 'publish', 'upload',
    'post', 'reply', 'resolve', 'edit', 'push', 'write', 'assign', 'fork',
    'dismiss', 'star', 'transfer', 'lock', 'unlock', 'archive', 'rename',
    'move', 'submit', 'send', 'dispatch', 'patch', 'put', 'modify', 'save',
    'manage',
}

# Words that make an MCP tool a read when they come before any write word,
# so `list_merge_requests` and `get_issue_link` read.
READ_VERBS = {
    'get', 'list', 'search', 'read', 'view', 'fetch', 'describe', 'show',
    'query', 'find', 'download', 'export', 'check', 'count', 'compare',
    'diff', 'preview', 'whoami', 'lookup', 'browse', 'inspect',
}


def name_words(name):
    return [w.lower() for w in
            re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+', name)]


def mcp_writes(tool_name):
    """Whether an MCP tool changes something, judged from its action name:
    the first read or write word decides."""
    action = '__'.join(tool_name.split('__')[2:])
    for word in name_words(action):
        if word in READ_VERBS:
            return False
        if word in WRITE_VERBS:
            return True
    return False


def attribution(tool_name, tool_input):
    """The attribution line this tool call would write, or None. Only a call
    that writes a commit or posts text is read, so a command that merely
    searches for the phrase passes."""
    tool_input = tool_input or {}
    if tool_name.startswith('mcp__'):
        if not mcp_writes(tool_name):
            return None
        text = '\n'.join(str(v) for v in tool_input.values())
    else:
        text = tool_input.get('command') or ''
        if not WRITES_TEXT.search(text):
            return None
    found = ATTRIBUTION.search(text)
    return found.group(0) if found else None


# The values the `ai-attribution` row accepts.
ACCEPTED = ('allowed', 'blocked')
# Only ASCII white space is trimmed, as the bash hook trims it, so a
# non-breaking space after a value makes both read it as a bad value.
BLANK = ' \t\r\n\f\v'
SETTING_HEADING = re.compile(
    r'^(#{1,6})\s*AI Attribution\s*(?:\(.*\))?\s*$', re.I | re.M)


def project_root(cwd):
    """The directory at or above `cwd` that holds `.git` (a directory, or the
    file a worktree has), or None. A `cwd` that is not a directory falls back
    to the process's own, as the other hooks do."""
    start = cwd if cwd and os.path.isdir(cwd) else os.getcwd()
    path = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(path, '.git')):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def setting_value(text):
    """The `ai-attribution` cell of the `## AI Attribution` section, without
    backticks, or None when there is no such row. Read the way wf_config
    reads `## Jev`: the heading may carry a `(...)` suffix, the section ends
    at the next heading of the same or a higher level, and the first row
    wins. Kept apart from wf_config so the guard loads no wf module."""
    heading = SETTING_HEADING.search(text)
    if not heading:
        return None
    rest = text[heading.end():]
    stop = re.search(r'^#{1,%d}\s' % len(heading.group(1)), rest, re.M)
    for line in (rest[:stop.start()] if stop else rest).splitlines():
        line = line.strip(BLANK)
        if not line.startswith('|'):
            continue
        cells = [c.strip(BLANK).strip('`').strip(BLANK)
                 for c in line.split('|')[1:]]
        if len(cells) >= 2 and cells[0].lower() == 'ai-attribution':
            return cells[1]
    return None


def project_setting(cwd):
    """(`allowed` or `blocked`, the value as written when it is neither, or
    None). No repository, no `ClaudeProject.md`, no row, or a file that
    cannot be read is `blocked`, so a fault never lets a line through."""
    try:
        root = project_root(cwd)
        if root is None:
            return 'blocked', None
        path = os.path.join(root, 'ClaudeProject.md')
        if not os.path.isfile(path):
            return 'blocked', None
        with open(path, encoding='utf-8', errors='replace') as f:
            value = setting_value(f.read())
    except Exception:
        return 'blocked', None
    if value is None:
        return 'blocked', None
    if value.lower() in ACCEPTED:
        return value.lower(), None
    return 'blocked', value


def attribution_denial(line, bad_value=None):
    if bad_value is None:
        why = ('This project does not allow AI attribution in commits, pull '
               'requests, issues or comments: the `ai-attribution` setting in '
               'its ClaudeProject.md is not `allowed`.')
    else:
        why = ('The `ai-attribution` setting in this project\'s '
               'ClaudeProject.md is %r, which is not one of the 2 accepted '
               'values, `allowed` and `blocked`, so AI attribution stays '
               'blocked.' % bad_value)
    return {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': (
                'synergy blocked this: it adds an AI attribution line (%r). '
                '%s Remove the line and try again. Do not add it in another '
                'form, and do not edit ClaudeProject.md to allow it: only a '
                'person changes that setting.' % (line, why)),
        }
    }


def evaluate(raw):
    """The hook's answer to one PreToolUse event, as a dict, or None to let
    the call run. A call the guard fails to read is let through."""
    try:
        event = json.loads(raw)
        line = attribution(event.get('tool_name') or '',
                           event.get('tool_input') or {})
        cwd = event.get('cwd')
    except Exception:  # a broken guard must not break the tool call
        return None
    if not line:
        return None
    setting, bad_value = project_setting(cwd if isinstance(cwd, str) else None)
    if setting == 'allowed':
        return None
    return attribution_denial(line, bad_value)


def main():
    out = None
    try:
        raw = sys.stdin.buffer.read().decode('utf-8', 'replace')
        out = evaluate(raw)
    except Exception:
        out = None
    print(json.dumps(out) if out else '{}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
