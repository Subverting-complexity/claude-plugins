"""
Bulk sets: `plan-set` takes every story a person named, or chooses a set that
fills an effort budget, split into at most two pull requests, and with
`--claim` claims it;
`drop-story` returns a story, and whatever waits on it, to the pool;
`drop-group` returns a whole unbuilt group; `bulk-mark` records each group's
branch and each story as it is built.

The choice is `wf_core.plan_set`. Which stories fit together, which depends on
which, which pull request each goes in and what order to build them in are
decided there from the fields, the blocked-by edges and the issue tree, so the
skill reads the result rather than judging it. `scripts/README.md` has the
module map.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor

import wf_core
import wf_rest
from wf_claim import acquire_claim, release_claims
from wf_config import prepare_cfg, repo_root
from wf_deps import close_failed, close_resolved, validate_issue_edges
from wf_io import (
    EXIT_ALL_BLOCKED, EXIT_ENV, EXIT_NO_CANDIDATES, EXIT_OK, EXIT_USAGE, emit,
    gh_graphql, graphql_blocked,
)
from wf_issue_io import (
    _batch_result, _graphql_json, post_comments, resolve_issue_ids,
)
from wf_pick_select import read_plan_pool
from wf_pick_tree import PICKABLE_BY_NAME, _tree_unread, fetch_container_tree
from wf_stage import set_stages
from wf_unblock import UNBLOCK_COMMENT


BULK_SET = os.path.join('.claude', 'bulk-set.json')

# Claim refs written at once. A set of named stories has no size limit, and
# each claim is a push of its own.
CLAIM_WORKERS = 8


def _admit_named(pool, seeds):
    """Put each named story the pool left out into the universe when naming it
    overrules why it was left out, as `pick --issue` does: a `Stage` of
    Needs refinement, Parked or Blocked, a mode or effort filter. Somebody
    else's issue, a claimed one, one an open pull request already closes and
    work a code agent may not do stay out, with the reason. Then every
    prerequisite a code agent may build joins too, whatever the filters say,
    so a named story is never left out for waiting on one of them."""
    universe, reasons, by_num = pool['universe'], pool['reasons'], pool['by_num']
    facets = pool['facets']
    epic = pool['verdict'].get('epic') or {}
    for number in seeds:
        issue = by_num.get(number)
        if number in universe or issue is None:
            continue
        stage = wf_core.stage_name(issue.get('stage'))
        scope = wf_core.effective_scope((facets.get('ownership') or {}).get(number),
                                        (facets.get('types') or {}).get(number)
                                        or issue.get('type'))
        if issue.get('assigned'):
            reasons[number] = 'assigned to %s' % (', '.join(issue.get('assignees') or ())
                                                  or 'somebody')
        elif number in pool['claimed']:
            reasons[number] = 'claimed by another run'
        elif issue.get('open_prs'):
            reasons[number] = 'open pull request %s already closes it' % ', '.join(
                '#%d' % p for p in issue['open_prs'])
        elif issue.get('type') in wf_core.HIERARCHY_CONTAINER_TYPES:
            reasons[number] = ('it is %s %s; name its stories, or pass --parent %d'
                               % ('an' if issue['type'] == 'Epic' else 'a',
                                  issue['type'], number))
        elif scope != wf_core.SCOPE_CODE:
            reasons[number] = 'owned by %s, not the code agent' % (
                (facets.get('ownership') or {}).get(number) or 'nobody')
        elif stage and stage not in PICKABLE_BY_NAME:
            reasons[number] = 'its Stage is %s' % stage
        else:
            universe[number] = {'blockers': wf_core._open_blockers(issue),
                                'parent': issue.get('parent'),
                                'epic': epic.get(number)}
            reasons.pop(number, None)
    wf_core.admit_prerequisites(universe, pool['verdict'], by_num, reasons, named=True)


def _story_entry(story, issue, facets, body_chars):
    body = issue.get('body') or ''
    truncated = bool(body_chars and body_chars > 0 and len(body) > body_chars)
    number = story['number']
    return {'number': number, 'title': issue.get('title', ''),
            'url': issue.get('url', ''), 'stage': issue.get('stage'),
            'type': issue.get('type'),
            'priority': (facets.get('priority') or {}).get(number),
            'effort': (facets.get('effort') or {}).get(number),
            'weight': story['weight'], 'mode': story['mode'],
            'group': story['group'], 'wave': story['wave'],
            'blocked_by': story['blocked_by'],
            'unblocks': story['unblocks'], 'why': story['why'],
            'body': body[:body_chars] if truncated else body,
            'body_truncated': truncated}


def cmd_plan_set(args):
    """`wf plan-set`: the set, its build order and its waves, and with
    `--claim` every story in it claimed, assigned and In Progress.

    The effort budget holds for a set this command chooses: the open pool, or
    the stories under `--parent`. Stories named with `--issue` have no budget,
    unless `--within-budget` asks for one."""
    cfg = prepare_cfg()
    seeds = [int(n) for n in (args.issue or ())]
    if seeds and args.parent:
        emit('usage', EXIT_USAGE,
             reason='name stories or pass --parent, not both')
    pool = read_plan_pool(cfg, args, extra=seeds)
    within, parent, unread = None, None, []
    if args.parent:
        ok, tree, err = fetch_container_tree(cfg, args.parent)
        if not ok:
            emit('error', EXIT_ENV, reason='could not read the sub-issues of #%d (%s)'
                                           % (args.parent, err))
        parent = {'number': tree['number'], 'title': tree['title'],
                  'type': tree['type']}
        if tree['type'] not in wf_core.HIERARCHY_CONTAINER_TYPES:
            emit('usage', EXIT_USAGE, parent=parent,
                 reason='#%d is not an Epic or Feature, so it has no stories to '
                        'choose from. Name the stories instead.' % args.parent)
        groups, _, _ = wf_core.parent_leaf_groups(
            tree, '%s/%s' % (cfg['org'], cfg['repo']))
        within = {n for members in groups.values() for n in members}
        unread = _tree_unread(tree)
    if seeds:
        _admit_named(pool, seeds)

    wf_core.story_facts(pool['universe'], pool['verdict'], pool['facets'].get('effort'))
    budget = None if seeds and not args.within_budget else wf_core.BULK_BUDGET
    plan = wf_core.plan_set(pool['universe'], pool['rank'], seeds=seeds or None,
                            budget=budget, reasons=pool['reasons'], within=within,
                            max_groups=args.max_groups)
    by_num = pool['by_num']
    excluded = list(plan['excluded'])
    if within is not None:
        known = {e['number'] for e in excluded} | {s['number'] for s in plan['selected']}
        excluded += [{'number': n, 'reason': pool['reasons'].get(n)
                      or 'not an issue a code agent may take'}
                     for n in sorted(within)
                     if n not in known and n not in pool['universe']]
    for entry in excluded:
        entry['title'] = (by_num.get(entry['number']) or {}).get('title', '')
    # `Blocked` issues whose every edge has closed. They are judged as ready
    # from this read, not left for a sweep to find; `--claim` writes them back
    # to Backlog, or In Progress when they are in the set.
    released = []
    for n in pool['verdict'].get('releasable') or ():
        issue = by_num.get(n) or {}
        released.append({'number': n, 'title': issue.get('title', ''),
                         'closed_blockers': wf_core.edge_states(
                             ((issue.get('blockedBy') or {}).get('nodes')) or [],
                             issue.get('repo'))[1]})
    common = {'mode': args.mode, 'budget': plan['budget'],
              'max_groups': args.max_groups, 'parent': parent, 'unread': unread,
              'excluded': excluded, 'released': released}

    if not plan['selected']:
        emit('no-candidates', EXIT_NO_CANDIDATES, **common,
             reason=('none of the named stories can be built by this run'
                     if seeds else 'no story a code agent may take is available'))
    stories = [_story_entry(s, by_num.get(s['number']) or {}, pool['facets'],
                            args.body_chars) for s in plan['selected']]
    if not args.claim:
        emit('ok', EXIT_OK, claimed=False, lead=plan['lead'], stories=stories,
             groups=plan['groups'], weight=plan['weight'], **common,
             reason=_summary(stories, plan['groups'], plan['weight'], plan['budget']))
    claim_plan(cfg, args, pool, plan, stories, common)


def claim_plan(cfg, args, pool, plan, stories, common):
    """Claim a plan: every claim ref at once, then one assignment mutation and
    one Stage mutation for the whole set. Emits and exits.

    The build order is rebuilt from the edges each claim reads, not the ones
    the plan read: an edge added or closed in between changes which story waits
    on which, and a story whose edges cannot be read is dropped, never taken as
    waiting on nothing. The same `Stage` mutation returns every releasable
    `Blocked` issue outside the set to Backlog.

    A story the run cannot assign, through GraphQL or then REST, is dropped
    with the reason and its claim released, and so is every story that waits
    on it. Only an assigned story is returned as claimed."""
    by_num = pool['by_num']
    numbers = [s['number'] for s in stories]
    targets = {n: 'issue-%d' % n for n in numbers}
    with ThreadPoolExecutor(max_workers=min(len(numbers), CLAIM_WORKERS)) as workers:
        outcomes = dict(zip(numbers, workers.map(acquire_claim,
                                                 [targets[n] for n in numbers])))
    won = [n for n in numbers if outcomes[n] == 'won']
    if any(o == 'error' for o in outcomes.values()):
        released = release_claims([targets[n] for n in won])
        emit('error', EXIT_ENV, outcomes=outcomes, released=released,
             reason='could not write a claim ref under refs/claims/: no push '
                    'access or a remote failure, not a lost claim. Every claim '
                    'this run took was released.')

    dropped = {n: 'claimed by another run first'
               for n in numbers if outcomes[n] == 'lost'}
    resolved, fresh = {}, {}
    for n in won:
        verdict, detail, open_refs = validate_issue_edges(cfg, by_num[n], set(numbers))
        if open_refs is not None:
            fresh[n] = [b for b in open_refs if b in outcomes]
        if verdict == 'resolved':
            result = close_resolved(cfg, by_num[n], detail)
            if close_failed(result):
                dropped[n] = 'already resolved by #%s, %s' % (detail, result[1])
            else:
                resolved[n] = detail
        elif verdict == 'blocked':
            dropped[n] = 'blocked by %s, outside the set' % detail
        elif verdict != 'valid':
            dropped[n] = detail
    blockers_of = {s['number']: fresh.get(s['number'], s['blocked_by']) for s in stories}

    def drop_dependents():
        """Drop every story that waits on a dropped one. Returns the numbers
        it dropped."""
        added, changed = [], True
        while changed:
            changed = False
            for story in stories:
                n = story['number']
                gone = [b for b in blockers_of[n] if b in dropped]
                if n not in dropped and n not in resolved and gone:
                    dropped[n] = 'waits on #%d, which left the set' % gone[0]
                    added.append(n)
                    changed = True
        return added

    drop_dependents()
    # The assignment is part of the claim. Another session takes a label-only
    # claim with nobody assigned for abandoned once it is old enough, so a
    # story this run cannot assign is given back now, not built twice later.
    held = [n for n in numbers if n not in dropped and n not in resolved]
    ids = {n: by_num[n].get('id') for n in held}
    assigned = assign_many(cfg, ids) if held else {}
    for n in held:
        if not assigned[n][0]:
            dropped[n] = 'could not be assigned to the signed-in account (%s)' % assigned[n][1]
    for n in drop_dependents():
        # Assigned a moment ago, and now waiting on a story that left.
        done, why = wf_rest.rest_unassign(cfg, n)
        if not done:
            dropped[n] += '; could not unassign it again (%s)' % (why or 'no detail')
    release_claims([targets[n] for n in list(dropped) + list(resolved)
                    if outcomes[n] == 'won'])
    kept = [dict(s, blocked_by=[b for b in blockers_of[s['number']] if b not in resolved])
            for s in stories if s['number'] not in dropped and s['number'] not in resolved]
    kept = wf_core.plan_bulk_order(kept, max_size=None)[0]
    # Stories claimed away can empty a group, so the groups left are numbered
    # again from 1 before anything is built.
    renumber = {g: i for i, g in enumerate(
        sorted({s['group'] for s in kept}), start=1)}
    kept = [dict(s, group=renumber[s['group']]) for s in kept]
    dropped_list = ([{'number': n, 'reason': r} for n, r in dropped.items()]
                    + [{'number': n, 'reason': 'already resolved by #%s, closed' % pr}
                       for n, pr in resolved.items()])
    if not kept:
        emit('all-blocked', EXIT_ALL_BLOCKED, dropped=dropped_list, **common,
             reason='every story in the plan was claimed away, blocked, '
                    'already resolved or could not be assigned')

    groups = _group_records(kept)
    wave_of = {n: i for g in groups for i, wave in enumerate(g['waves']) for n in wave}
    kept_numbers = [s['number'] for s in kept]
    ids = {n: by_num[n].get('id') for n in kept_numbers}
    stage = wf_core.STAGE_NAMES['stage-in-progress']
    wanted = {n: stage for n in kept_numbers}
    releasing = [e for e in common.get('released') or () if e['number'] not in wanted]
    wanted.update({e['number']: wf_core.STAGE_NAMES['stage-backlog'] for e in releasing})
    stage_ids = dict(ids)
    stage_ids.update({e['number']: (by_num.get(e['number']) or {}).get('id')
                      for e in releasing})
    results = set_stages(cfg, wanted, stage_ids)
    comments = {e['number']: (stage_ids.get(e['number']), UNBLOCK_COMMENT % ', '.join(
                    wf_core.ref_label(b) for b in e['closed_blockers']))
                for e in releasing if results[e['number']][0]}
    posted = post_comments(cfg, comments) if comments else {}
    for entry in common.get('released') or ():
        entry['stage_set'] = results.get(entry['number'], (False, ''))[0]
        if entry['number'] in posted:
            entry['commented'] = posted[entry['number']][0]
    for story in kept:
        n = story['number']
        story['wave'] = wave_of[n]
        story['unblocks'] = [m['number'] for m in kept if n in m['blocked_by']]
        story['stage_set'], story['stage_message'] = results[n]
        story['assigned'] = assigned[n][0]

    kept = [s for g in groups for n in (m for wave in g['waves'] for m in wave)
            for s in kept if s['number'] == n]
    record = {'lead': kept[0]['number'], 'mode': args.mode, 'parent': args.parent,
              'budget': common['budget'], 'groups': groups,
              'stories': [{'number': s['number'], 'title': s['title'],
                           'id': ids.get(s['number']), 'group': s['group'],
                           'wave': s['wave'], 'blocked_by': s['blocked_by'],
                           'built': False} for s in kept],
              'dropped': dropped_list}
    _write_set(record)
    weight = sum(s['weight'] for s in kept)
    emit('ok', EXIT_OK, claimed=True, lead=record['lead'], stories=kept,
         groups=groups, weight=weight, dropped=dropped_list,
         bulk_set=BULK_SET.replace(os.sep, '/'),
         **common,
         reason='claimed ' + _summary(kept, groups, weight, common['budget']))


def _summary(stories, groups, weight, budget):
    waves = sum(len(g['waves']) for g in groups)
    limit = 'with no budget' if budget is None else 'of %d' % budget
    return '%d stor%s, effort %d %s, in %d pull request%s and %d wave%s' % (
        len(stories), 'y' if len(stories) == 1 else 'ies', weight, limit,
        len(groups), '' if len(groups) == 1 else 's', waves, '' if waves == 1 else 's')


def _group_records(stories, previous=()):
    """The `groups` a bulk set records, from its stories: each group's mode,
    lead and waves, in group order, keeping any branch `previous` recorded.
    A group every story has left stays listed, empty, so the numbers a run
    has already used keep meaning the same group."""
    before = {g['group']: g for g in previous or ()}
    numbers = sorted({s['group'] for s in stories} | set(before))
    out = []
    for g in numbers:
        mine = [s for s in stories if s['group'] == g]
        waves = wf_core.dependency_waves(mine)
        order = [n for wave in waves for n in wave]
        out.append({'group': g,
                    'mode': ((before.get(g) or {}).get('mode')
                             or (mine[0].get('mode') if mine else None)),
                    'lead': order[0] if order else None,
                    'branch': (before.get(g) or {}).get('branch'),
                    'waves': waves})
    return out


def assign_many(cfg, ids):
    """Assign the signed-in account to many issues.

    `ids` is {number: node id}. Returns {number: (assigned, message)}.
    GraphQL first: two requests whatever the size of the set. Every issue it
    did not assign is tried again through the REST assignees route, one
    request each, which is the whole path where GraphQL is blocked. A claim
    the run cannot assign looks abandoned to every other session once it is
    `REAP_THRESHOLD_HOURS` old, so the second try is worth its requests.
    """
    out = {} if graphql_blocked() else _assign_graphql(ids)
    for n in sorted(ids):
        if (out.get(n) or (False,))[0]:
            continue
        done, why = wf_rest.rest_assign(cfg, n)
        out[n] = (True, 'assigned') if done else (False, why or 'no detail')
    return out


def _assign_graphql(ids):
    """The aliased GraphQL assignment. {number: (assigned, message)}."""
    ok, data, err = gh_graphql('query{ viewer { id } }')
    viewer = ((data or {}).get('viewer') or {}).get('id') if ok else None
    if not viewer:
        return {n: (False, 'could not read the signed-in account (%s)'
                    % (err or 'no detail')) for n in ids}
    out = {n: (False, 'could not read the issue node id') for n, i in ids.items() if not i}
    live = sorted(n for n, i in ids.items() if i)
    if not live:
        return out
    decls, body, variables = ['$u:ID!'], [], {'u': viewer}
    for n in live:
        decls.append('$a%d:ID!' % n)
        body.append('a%d: addAssigneesToAssignable(input:{assignableId:$a%d,'
                    'assigneeIds:[$u]}){ assignable { ... on Issue { id } } }' % (n, n))
        variables['a%d' % n] = ids[n]
    code, raw, merr = _graphql_json('mutation(%s){ %s }' % (','.join(decls),
                                                             ' '.join(body)),
                                    variables)
    results = _batch_result(code, raw, merr, ['a%d' % n for n in live],
                            field='assignable')
    for n in live:
        done, _node, why = results['a%d' % n]
        out[n] = (True, 'assigned') if done else (False, why)
    return out


def _set_path():
    return os.path.join(repo_root(), BULK_SET)


def _write_set(record):
    path = _set_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(record, fh, indent=2)
        fh.write('\n')


def _load_set():
    """The recorded bulk set, in the grouped form whatever wrote it: a record
    from before groups existed is one group holding every story."""
    try:
        with open(_set_path(), encoding='utf-8') as fh:
            record = json.load(fh)
    except (OSError, ValueError) as exc:
        emit('usage', EXIT_USAGE,
             reason='no bulk set is recorded at %s (%s); run plan-set --claim first'
                    % (BULK_SET.replace(os.sep, '/'), exc))
    return wf_core.grouped_record(record)


def _group(record, number):
    """The group `number` of a record, or a usage exit naming what there is."""
    for group in record['groups']:
        if group['group'] == number:
            return group
    emit('usage', EXIT_USAGE, reason='the bulk set has no group %d (it has %s)' % (
        number, ', '.join(str(g['group']) for g in record['groups']) or 'none'))


def cmd_drop_story(args):
    """`wf drop-story`: return an unbuilt story to the pool, and every unbuilt
    story that waits on it, since its blocker is no longer being built."""
    cfg = prepare_cfg()
    record = _load_set()
    stories = {s['number']: s for s in record.get('stories') or ()}
    number = args.issue
    if number not in stories:
        emit('usage', EXIT_USAGE, reason='#%d is not in the bulk set' % number)
    if stories[number].get('built'):
        emit('usage', EXIT_USAGE,
             reason='#%d is already built on the branch. Finish it, or reset its '
                    'commits off the branch, before dropping it.' % number)
    _drop(cfg, record, {number: args.reason})


def cmd_drop_group(args):
    """`wf drop-group`: return every story in one unbuilt group to the pool,
    with every unbuilt story in another group that waits on one of them.
    Refused once any story in the group is built: nothing is dropped after it
    is built."""
    record = _load_set()
    _group(record, args.group)
    mine = [s for s in record.get('stories') or () if s['group'] == args.group]
    built = [s['number'] for s in mine if s.get('built')]
    if built:
        emit('usage', EXIT_USAGE,
             reason='group %d already has %s built, so it cannot be dropped. '
                    'Finish its pull request instead.'
                    % (args.group, ', '.join('#%d' % n for n in built)))
    if not mine:
        emit('ok', EXIT_OK, remaining=[s['number'] for s in record.get('stories') or ()],
             groups=record['groups'], dropped=[],
             reason='group %d holds no story' % args.group)
    _drop(prepare_cfg(), record, {s['number']: args.reason for s in mine})


def _drop(cfg, record, drop):
    """Drop the stories in `drop` ({number: reason}) and every unbuilt story
    waiting on one of them, return them all to the pool, and record it.
    Emits and exits."""
    stories = {s['number']: s for s in record.get('stories') or ()}
    first = next(iter(drop))
    changed = True
    while changed:
        changed = False
        for n, story in stories.items():
            waits = [b for b in story.get('blocked_by') or () if b in drop]
            if n not in drop and waits:
                if story.get('built'):
                    emit('usage', EXIT_USAGE,
                         reason='#%d is built and waits on #%d, so #%d cannot be '
                                'dropped without resetting #%d too' % (n, waits[0],
                                                                        first, n))
                drop[n] = 'waits on #%d, which was dropped' % waits[0]
                changed = True

    released = release_claims(['issue-%d' % n for n in drop])
    ids = {n: stories[n].get('id') for n in drop}
    missing = sorted(n for n, node_id in ids.items() if not node_id)
    if missing:
        ids.update(resolve_issue_ids(cfg, missing))
    returned = return_unbuilt(cfg, ids, drop)
    # A story still waiting on an open issue goes back as Blocked, so the
    # sweep releases it; one waiting on nothing goes back to the pool.
    stages = set_stages(cfg, {
        n: wf_core.STAGE_NAMES['stage-blocked' if stories[n].get('blocked_by')
                               else 'stage-backlog'] for n in drop}, ids)

    remaining = [s for s in record.get('stories') or () if s['number'] not in drop]
    groups = _group_records(remaining, record['groups'])
    for group in groups:
        for i, wave in enumerate(group['waves']):
            for n in wave:
                next(s for s in remaining if s['number'] == n)['wave'] = i
    record.update(stories=remaining, groups=groups,
                  lead=remaining[0]['number'] if remaining else None,
                  dropped=(record.get('dropped') or [])
                  + [{'number': n, 'reason': r} for n, r in drop.items()])
    _write_set(record)
    emit('ok', EXIT_OK, remaining=[s['number'] for s in remaining], groups=groups,
         dropped=[dict({'number': n, 'reason': r,
                        'claim_released': released.get('issue-%d' % n, False),
                        'stage_set': stages[n][0],
                        'stage_message': None if stages[n][0] else stages[n][1]},
                       **returned[n])
                  for n, r in drop.items()],
         reason='dropped %s' % ', '.join('#%d' % n for n in drop))


DROP_COMMENT = 'Claimed for a bulk run and returned unbuilt: %s.'


def return_unbuilt(cfg, ids, reasons):
    """Take the signed-in account off many issues and say why on each.
    {number: {'unassigned', 'commented', 'return_error'}}.

    `ids` is {number: node id} and `reasons` {number: why it was returned}.
    GraphQL first: the account read and one aliased mutation carrying a
    `removeAssigneesFromAssignable` and an `addComment` per issue. Every
    unassignment or comment it did not make is made again through REST, one
    request each, which is the whole path where GraphQL is blocked. A story
    left assigned drops out of every later plan, because the pool leaves out
    assigned issues.
    """
    out = {n: {'unassigned': False, 'commented': False, 'return_error': None}
           for n in reasons}
    if not graphql_blocked():
        out.update(_return_graphql(ids, reasons))
    for n in sorted(reasons):
        entry, errors = out[n], []
        if not entry['unassigned']:
            done, why = wf_rest.rest_unassign(cfg, n)
            entry['unassigned'] = done
            if not done:
                errors.append(why or 'could not unassign')
        if not entry['commented']:
            posted, why = wf_rest.rest_comment(cfg, n, DROP_COMMENT % reasons[n])
            entry['commented'] = posted
            if not posted:
                errors.append(why or 'could not comment')
        entry['return_error'] = '; '.join(errors) or None
    return out


def _return_graphql(ids, reasons):
    """The aliased GraphQL return. {number: {'unassigned', 'commented'}} for
    each issue with a node id."""
    live = sorted(n for n in reasons if ids.get(n))
    if not live:
        return {}
    ok, data, _err = gh_graphql('query{ viewer { id } }')
    viewer = ((data or {}).get('viewer') or {}).get('id') if ok else None
    decls, body, variables = [], [], {}
    if viewer:
        decls.append('$u:ID!')
        variables['u'] = viewer
    for n in live:
        decls.append('$i%d:ID!,$b%d:String!' % (n, n))
        variables['i%d' % n] = ids[n]
        variables['b%d' % n] = DROP_COMMENT % reasons[n]
        if viewer:
            body.append('u%d: removeAssigneesFromAssignable(input:{assignableId:$i%d,'
                        'assigneeIds:[$u]}){ assignable { ... on Issue { id } } }'
                        % (n, n))
        body.append('c%d: addComment(input:{subjectId:$i%d,body:$b%d})'
                    '{ subject { id } }' % (n, n, n))
    code, raw, merr = _graphql_json('mutation(%s){ %s }' % (','.join(decls),
                                                             ' '.join(body)),
                                    variables)
    unassigned = (_batch_result(code, raw, merr, ['u%d' % n for n in live],
                                field='assignable') if viewer else {})
    commented = _batch_result(code, raw, merr, ['c%d' % n for n in live],
                              field='subject')
    return {n: {'unassigned': (unassigned.get('u%d' % n) or (False,))[0],
                'commented': commented['c%d' % n][0]} for n in live}


def cmd_bulk_mark(args):
    """`wf bulk-mark`: record a group's branch, and each story once built."""
    record = _load_set()
    group = _group(record, args.group)
    if args.branch:
        group['branch'] = args.branch
    by_number = {s['number']: s for s in record.get('stories') or ()}
    for n in args.built or ():
        if n not in by_number:
            emit('usage', EXIT_USAGE, reason='#%d is not in the bulk set' % n)
        by_number[n]['built'] = True
    _write_set(record)
    mine = [s for s in record.get('stories') or () if s['group'] == args.group]
    emit('ok', EXIT_OK, group=args.group, branch=group.get('branch'),
         built=[s['number'] for s in mine if s.get('built')],
         unbuilt=[s['number'] for s in mine if not s.get('built')],
         waves=group.get('waves'),
         groups=[{'group': g['group'], 'branch': g.get('branch'),
                  'stories': [s['number'] for s in record.get('stories') or ()
                              if s['group'] == g['group']]}
                 for g in record['groups']])
