"""
Dependency validation: blocked-by edges, merged pull requests that already
resolve an issue, and marking blocked.

Moved verbatim out of wf.py; `scripts/README.md` has the module map.
"""

import wf_core
import wf_rest
from wf_io import eprint, gh_graphql, graphql_blocked, run
from wf_issue_io import EDGE_BATCH, EDGE_PAGE
from wf_stage import set_stage


# ── dependency validation ────────────────────────────────────────────────────


def issue_edges(cfg, number):
    """The issue's native blocked-by edges, with each blocker's state.

    Returns the edge list, or None when the answer is unknown -- a failed
    query, or more edges than one page holds. None is not "no edges": every
    caller has to tell the two apart, because acting on "no edges" means
    treating the issue as unblocked.

    Built on `issue_dependency_facts`, which answers the wider question this
    is a slice of: which issues this one waits on, which of those are still
    open, and the pull requests that close it. One query shape for the
    `blockedBy` field set, read from either call site, rather than two
    hand-kept copies of it.
    """
    facts = issue_dependency_facts(cfg, number)
    nodes = (facts.get('blockedBy') or {}).get('nodes')
    if nodes is None:
        return None
    return None if len(nodes) >= EDGE_PAGE else nodes


def issue_edges_map(cfg, numbers):
    """The native blocked-by edges of many issues at once. (found, unknown).

    `found` is {number: [edge]}; `unknown` is every number whose edges this
    could not read — a failed request, an alias GitHub did not answer, or more
    edges than one page holds.

    One aliased query per twenty issues rather than one query per issue. The
    split return is what stops a network failure reading as an unblocked issue:
    an absent number used to come back the same as one with no edges, so a
    transient error on this query moved a genuinely blocked card into Backlog
    and handed the issue to an agent whose dependency was still open.
    """
    found, unknown = {}, []
    ordered = sorted({int(n) for n in (numbers or ())})
    if graphql_blocked():
        return _issue_edges_map_rest(cfg, ordered)
    for start in range(0, len(ordered), EDGE_BATCH):
        batch = ordered[start:start + EDGE_BATCH]
        parts = ['e%d: issue(number:%d){ blockedBy(first:%d){'
                 ' nodes { number state title repository { nameWithOwner } } } }'
                 % (n, n, EDGE_PAGE)
                 for n in batch]
        ok, data, _ = gh_graphql(
            'query($o:String!,$r:String!){ repository(owner:$o,name:$r){ %s } }'
            % ' '.join(parts), o=cfg['org'], r=cfg['repo'])
        if not ok and graphql_blocked():
            more, missing = _issue_edges_map_rest(cfg, ordered[start:])
            found.update(more)
            return found, sorted(set(unknown) | set(missing))
        if not ok or not data:
            unknown.extend(batch)
            continue
        repo = data.get('repository') or {}
        for number in batch:
            node = repo.get('e%d' % number)
            if node is None:
                unknown.append(number)
                continue
            nodes = (node.get('blockedBy') or {}).get('nodes') or []
            if len(nodes) >= EDGE_PAGE:
                unknown.append(number)
                continue
            found[number] = nodes
    return found, sorted(set(unknown))


def _issue_edges_map_rest(cfg, numbers):
    """`issue_edges_map` through REST, one read per issue. (found, unknown)."""
    found, unknown = {}, []
    for number in numbers:
        conn = wf_rest.rest_blocked_by(cfg, number)
        if wf_core.edges_incomplete(conn):
            unknown.append(number)
        else:
            found[number] = conn['nodes']
    return found, unknown


def validate_issue(cfg, issue, siblings=()):
    """Validate a claimed issue. Returns (verdict, detail).

    `validate_issue_edges` without the open blockers it read; see there.
    """
    verdict, detail, _open = validate_issue_edges(cfg, issue, siblings)
    return verdict, detail


def validate_issue_edges(cfg, issue, siblings=()):
    """Validate a claimed issue. Returns (verdict, detail, open_refs).

    `open_refs` is every open blocker the check read, in the issue's order, or
    None when the edges could not be read. A bulk claim rebuilds its build
    order from it, because the edges read when the set was planned may have
    changed by the time each story is claimed.

    verdict ∈ {'valid', 'blocked', 'resolved', 'unknown'}:
      blocked  → open dependencies (detail = list of open #s, or 'meta' on overflow)
      resolved → already closed by a merged PR (detail = pr number)
      unknown  → the edges could not be read, so nothing here is decidable
      valid    → nothing stops the work starting

    The dependencies come from the native `blockedBy` edges and from nowhere
    else. No body prose is parsed here: a dependency is the edge, and a
    sentence naming one is not a second record of it.

    `unknown` exists because the alternative was worse in a specific way. A
    failed edge query used to return `blocked`, and the caller then moved the
    card to Blocked -- an issue with no edge behind it, which `wf unblock` will
    never release, parked indefinitely by one bad request.

    The dependency ceiling counts **open** blockers only. Counting closed ones
    too made an issue with six delivered dependencies permanently
    unworkable: `pick` marked it blocked, the next sweep found every edge
    closed and released it, and the two took turns.

    `siblings` are the other issues in a bulk set — stories being built in the
    same commit series on the same branch. A dependency on one of those does
    not block, because it is not unmerged work you cannot see; it is work this
    same run is about to write. Everything else is unchanged, so a single-story
    pick (no siblings) behaves exactly as before.

    A blocker in another repository is named `owner/name#N` and is never a
    sibling, so it blocks while it is open.
    """
    edges = known_edges(issue)
    if edges is None:
        edges = issue_edges(cfg, issue['number'])
    if edges is None:
        return 'unknown', 'could not read the blocked-by edges', None
    open_numbers, closed_numbers = wf_core.edge_states(
        edges, '%s/%s' % (cfg['org'], cfg['repo']))
    deps = open_numbers + closed_numbers
    if len(open_numbers) > wf_core.DEP_LIMIT:
        return 'blocked', ('meta-issue (> %d open dependencies)'
                           % wf_core.DEP_LIMIT), open_numbers
    open_deps = wf_core.blocking_dependencies(deps, open_numbers, siblings)
    if open_deps:
        return 'blocked', ', '.join(wf_core.ref_label(d) for d in open_deps), open_numbers
    if issue.get('prs_complete') and 'merged_prs' in issue:
        # The read that produced this issue saw every pull request that
        # closes it, so the repository-wide scan would only repeat it.
        merged = issue['merged_prs']
        pr_number = min(merged) if merged else None
    else:
        pr_number = merged_pr_closing(cfg, issue['number'])
    if pr_number is not None:
        return 'resolved', pr_number, open_numbers
    return 'valid', None, open_numbers


def known_edges(issue):
    """The blocked-by edges an earlier read already returned with the issue,
    or None when it returned none or not all of them."""
    connection = issue.get('blockedBy')
    if not isinstance(connection, dict) or 'nodes' not in connection:
        return None
    nodes = connection.get('nodes') or []
    total = connection.get('totalCount')
    if total is None or total > len(nodes):
        return None
    return nodes


def issue_dependency_facts(cfg, number):
    """One issue's blocked-by edges and the pull requests that close it, in
    one query. Returns the facts to merge into a candidate, or {} when the
    read failed, so the claim falls back to reading each on its own."""
    if graphql_blocked():
        return wf_rest.rest_dependency_facts(cfg, number)
    ok, data, _ = gh_graphql(
        'query($o:String!,$r:String!,$n:Int!){ repository(owner:$o,name:$r){'
        ' issue(number:$n){ blockedBy(first:%d){ totalCount nodes { number state title'
        ' repository { nameWithOwner } } }'
        ' closedByPullRequestsReferences(first:5){ totalCount nodes { number state } } } } }'
        % EDGE_PAGE, o=cfg['org'], r=cfg['repo'], n=int(number))
    if not ok and graphql_blocked():
        return wf_rest.rest_dependency_facts(cfg, number)
    node = (((data or {}).get('repository') or {}).get('issue')) if ok else None
    if not node:
        return {}
    conn = node.get('closedByPullRequestsReferences') or {}
    refs = [p for p in conn.get('nodes') or [] if p]
    total = conn.get('totalCount')
    return {'blockedBy': node.get('blockedBy') or {},
            'open_prs': [p['number'] for p in refs
                         if (p.get('state') or '').upper() == 'OPEN'],
            'merged_prs': sorted(p['number'] for p in refs
                                 if (p.get('state') or '').upper() == 'MERGED'),
            'prs_complete': total is not None and total <= len(refs)}


def merged_pr_closing(cfg, number):
    """Return the number of a *merged* PR that closes issue `number`, or None.

    Uses GitHub's own parse of closing references (`closingIssuesReferences`) —
    the same authoritative signal `sibling-pr` uses
    everywhere — rather than a free-text body search. That catches the real
    "merged but the issue is still open" case (a PR merged into a non-default
    base, e.g. a chained story, where GitHub recognises the reference but does
    not auto-close), and never misfires on a stray "closes"/"#N" in prose.

    The **newest** hundred merged pull requests, and the lowest matching number
    among them so the answer is deterministic when more than one references the
    issue. It read the oldest hundred until 10.1.2, which on any repository
    past its first hundred merges could only ever see the beginning of history
    — so the case this exists to catch, a pull request that merged in the last
    few days, was the one case it could not see.
    """
    query = (
        'query($owner:String!,$repo:String!){'
        ' repository(owner:$owner,name:$repo){'
        ' pullRequests(states:MERGED, first:100,'
        ' orderBy:{field:CREATED_AT, direction:DESC}){'
        ' nodes { number closingIssuesReferences(first:100){ nodes { number } } } } } }'
    )
    if graphql_blocked():
        return wf_rest.rest_merged_pr_closing(cfg, number)
    ok, data, _ = gh_graphql(query, owner=cfg['org'], repo=cfg['repo'])
    if not ok and graphql_blocked():
        return wf_rest.rest_merged_pr_closing(cfg, number)
    if not ok or not data:
        return None
    try:
        nodes = data['repository']['pullRequests']['nodes']
    except (KeyError, TypeError):
        return None
    matches = [pr['number'] for pr in nodes
               if number in wf_core.closing_issue_numbers(
                   pr.get('closingIssuesReferences'))]
    return min(matches) if matches else None


def mark_blocked(cfg, issue, detail, assigned=True):
    """Return an issue to blocked: unassign, comment, set `Stage` to Blocked.

    Returns (written, message) for the `Stage` half, which the caller reports.
    The write is not decoration. It is the whole record of the state: `Stage`
    says the issue is blocked, and it is what keeps the issue out of the pool.
    A failed write therefore leaves the issue in the pool, unassigned, and the
    next run picks it up again — so it has to be said rather than swallowed.

    `assigned=False` skips the unassign, for an issue the claim walk found
    blocked before it assigned anybody.
    """
    repo = '%s/%s' % (cfg['org'], cfg['repo'])
    note = ('Blocked — open dependency(ies): %s. Returned to blocked until '
            'they close.' % detail)
    if graphql_blocked():
        if assigned:
            wf_rest.rest_unassign(cfg, issue['number'])
        wf_rest.rest_comment(cfg, issue['number'], note)
    else:
        if assigned:
            run(['gh', 'issue', 'edit', str(issue['number']), '--repo', repo,
                 '--remove-assignee', '@me'])
        run(['gh', 'issue', 'comment', str(issue['number']), '--repo', repo,
             '--body', note])
    written, message = set_stage(cfg, issue['number'],
                                 wf_core.STAGE_NAMES['stage-blocked'],
                                 issue.get('id'))
    if not written:
        eprint('wf: warning — #%s is unassigned but its Stage was not set to '
               'Blocked (%s), so it is still in the pool'
               % (issue['number'], message))
    return written, message


def clear_lifecycle_label(cfg, number, labels):
    """Strip whatever retired workflow label a now-closed issue still carries.

    A closed issue is closed and its `Stage` is Done; that is the whole "done"
    signal. What this removes is the leftovers of the label workflow -- a
    `status-in-progress` from before the upgrade, a `priority-high` somebody
    set by hand -- so a closed issue does not go on advertising a state nothing
    maintains. Best-effort. Returns the removed label names, or None when there
    was nothing to clear.
    """
    stale = wf_core.retired_labels_on(labels, cfg.get('labels') or {})
    if not stale:
        return None
    if graphql_blocked():
        wf_rest.rest_remove_labels(cfg, number, stale)
        return ', '.join(stale)
    repo = '%s/%s' % (cfg['org'], cfg['repo'])
    args = ['gh', 'issue', 'edit', str(number), '--repo', repo]
    for name in stale:
        args.extend(['--remove-label', name])
    run(args)
    return ', '.join(stale)


NOT_CLOSED = 'not closed: '


def close_failed(result):
    """True when `close_resolved` returned a failed `gh issue close`."""
    return not result[0] and str(result[1] or '').startswith(NOT_CLOSED)


def close_resolved(cfg, issue, pr_number):
    """Close an already-resolved issue, clear its lifecycle label, set it to Done.

    Returns (stage_set, stage_message) so the caller can report whether
    `Stage` was written. When `gh issue close` fails, nothing else is written:
    the issue stays open and keeps its `Stage`, so it stays in the pool, and
    the message starts with `NOT_CLOSED`, which `close_failed` tests for.
    """
    repo = '%s/%s' % (cfg['org'], cfg['repo'])
    note = 'Closing — already resolved by #%s.' % pr_number
    if graphql_blocked():
        closed, err = wf_rest.rest_close_issue(cfg, issue['number'], note)
        code = 0 if closed else 1
    else:
        code, _, err = run(['gh', 'issue', 'close', str(issue['number']),
                            '--repo', repo, '--comment', note])
    if code != 0:
        return False, NOT_CLOSED + ((err or '').strip() or 'gh exited %d' % code)
    clear_lifecycle_label(cfg, issue['number'], issue.get('labels', []))
    return set_stage(cfg, issue['number'], wf_core.STAGE_NAMES['stage-done'],
                     issue.get('id'))
