"""
The REST path for `issue-apply`, for a session that blocks GraphQL and every
`orgs/...` address.

A Claude Code cloud session answers GraphQL with HTTP 403 and refuses the org
endpoints too ("sessions are bound to their configured repositories"), so the
org's issue types and fields cannot be read the way `wf_capabilities` reads
them. The repository's own issues carry both: each REST issue names its type
and every field value it holds, with the field's REST id, its data type and
the option chosen. So the capabilities are read from the issues, the issue is
created and edited through repository addresses, and field values are written
by option name, which the REST field write takes.

`wf_issue_apply` chooses this path when the capability lookup fails with
GraphQL blocked (`caps['rest']`). Everything here returns what the GraphQL
helpers return, in the same shape, so the checks after each write are the
same either way. `scripts/README.md` has the module map.
"""

from urllib.parse import quote

import wf_core
from wf_capabilities import load_capability_cache, merge_capability_cache
from wf_config import field_name
from wf_io import gh_rest
from wf_issue_io import _label_key, issue_field_values
from wf_rest import (
    FIELD_ID_CACHE_KEY, REST_PAGE, _pages, field_value_nodes, number_of,
    remember_field_ids, repo_of, rest_blocked_by, rest_issue_node,
)


# Pages of recently updated issues read for the capabilities: 300 issues.
CAPABILITY_PAGES = 3

# REST field data types as the capability record names them.
REST_DATA_TYPES = {
    'single_select': 'single-select',
    'multi_select': 'multi-select',
    'text': 'text',
    'date': 'date',
    'number': 'number',
}

# The fields an issue cannot be filed without on this path: the three the
# picker reads, and `Stage`, which every issue is written right after its
# create and which has no other source of an id here.
REQUIRED_FIELD_KEYS = tuple(wf_core.MANDATORY_FIELD_KEYS) + ('field-stage',)


def _repo(cfg, repo=None):
    return repo or '%s/%s' % (cfg['org'], cfg['repo'])


def _known_options(cfg):
    """{field name: [option name]} the plugin itself writes, so an option no
    issue in the repository carries yet (`Urgent`, say) still validates."""
    known = {
        'field-priority': list(wf_core.PRIORITY_FIELD_OPTIONS.values()),
        'field-effort': list(wf_core.EFFORT_FIELD_OPTIONS.values()),
        'field-ownership': list(wf_core.OWNERSHIP_FIELD_OPTIONS.values()),
        'field-stage': list(wf_core.STAGE_NAMES.values()),
        'field-origin': list(wf_core.ORIGIN_FIELD_OPTIONS.values()),
        'field-type': list(wf_core.CLASSIFICATION_OPTIONS),
    }
    return {field_name(cfg, purpose): names for purpose, names in known.items()}


def _base_types():
    """The native types `NATIVE_TYPE_MAP` files issues as, without the
    preferences, which only win where the org is seen to have them."""
    return sorted({m['type'] for m in wf_core.NATIVE_TYPE_MAP.values()})


def _add_value(field_map, value):
    """Fold one REST field value into the capability record."""
    name, fid = value.get('issue_field_name'), value.get('issue_field_id')
    if not name or fid is None:
        return
    meta = field_map.setdefault(name, {
        'id': fid,
        'data_type': REST_DATA_TYPES.get(value.get('data_type'), 'unknown'),
        'options': {}})
    option = value.get('single_select_option')
    chosen = [option] if isinstance(option, dict) else []
    chosen += [o for o in value.get('multi_select_options') or ()
               if isinstance(o, dict)]
    for o in chosen:
        if o.get('name'):
            meta['options'][o['name']] = o['name']


def rest_capabilities(cfg, repo=None):
    """The org's issue types and fields, read from the repository's issues.
    (ok, caps, err).

    `caps` has the shape `resolve_org_capabilities` returns, with two
    differences that make it REST-only: `type_map` is {type name: type name}
    and each field's `options` is {option name: option name}, because the REST
    create takes a type by name and the REST field write takes an option by
    name. The `id` of each field is its REST id. So the record is never written
    to the GraphQL capability cache; only the field ids are kept, under
    `FIELD_ID_CACHE_KEY`, as every REST `Stage` write keeps them.

    A field no issue carries a value for is not in `field_map`, and
    `rest_unresolved_fields` names it. Options are the ones seen on issues
    plus the ones the plugin writes, so an option nobody has used yet still
    validates; GitHub refuses an option the org does not define, on write.
    `repo` is the repository the run writes to, the configured one by default.
    """
    repo = _repo(cfg, repo)
    type_map, field_map = {}, {}
    wanted_fields = {field_name(cfg, k) for k in REQUIRED_FIELD_KEYS
                     + tuple(wf_core.OPTIONAL_FIELD_KEYS)}
    base_types = set(_base_types())
    for page in range(1, CAPABILITY_PAGES + 1):
        ok, items, err = gh_rest('repos/%s/issues?state=all&sort=updated'
                                 '&direction=desc&per_page=%d&page=%d'
                                 % (repo, REST_PAGE, page))
        if not ok or not isinstance(items, list):
            if page == 1:
                return False, None, ('could not read the issues of %s through '
                                     'REST: %s' % (repo, err or 'unexpected answer'))
            break
        for raw in items:
            if not isinstance(raw, dict) or 'pull_request' in raw:
                continue
            kind = raw.get('type')
            if isinstance(kind, dict) and kind.get('name'):
                type_map[kind['name']] = kind['name']
            values = [v for v in raw.get('issue_field_values') or ()
                      if isinstance(v, dict)]
            remember_field_ids(values)
            for value in values:
                _add_value(field_map, value)
        if len(items) < REST_PAGE:
            break
        # Enough is known once every field the spec can name has an id and
        # every type an issue is filed as has been seen.
        if wanted_fields <= set(field_map) and base_types <= set(type_map):
            break

    if type_map:
        # An org that types issues has the types the plugin files issues as;
        # one no issue here carries yet is refused by GitHub on create if not.
        for name in base_types:
            type_map.setdefault(name, name)
    known = _known_options(cfg)
    for name, meta in field_map.items():
        if meta['data_type'] not in ('single-select', 'multi-select'):
            continue
        have = {_label_key(o) for o in meta['options']}
        for option in known.get(name, ()):
            if _label_key(option) not in have:
                meta['options'][option] = option

    try:
        kept = dict(load_capability_cache().get(FIELD_ID_CACHE_KEY) or {})
        kept.update({n: m['id'] for n, m in field_map.items()})
        merge_capability_cache({FIELD_ID_CACHE_KEY: kept})
    except OSError:
        pass
    return True, {'type_capable': bool(type_map), 'type_map': type_map,
                  'field_map': field_map, 'owner_kind': 'organization',
                  'cached': False, 'denied': [], 'errors': [],
                  'rest': True}, ''


def rest_unresolved_fields(cfg, caps):
    """The required fields `rest_capabilities` found no id for, by name."""
    return [field_name(cfg, k) for k in REQUIRED_FIELD_KEYS
            if field_name(cfg, k) not in caps.get('field_map', {})]


def rest_field_payload(field_inputs):
    """`validate_spec` field inputs, built from a REST capability record, as
    the REST write's `issue_field_values`."""
    out = []
    for item in field_inputs or ():
        if 'singleSelectOptionId' in item:
            value = item['singleSelectOptionId']
        elif 'multiSelectOptionIds' in item:
            value = list(item['multiSelectOptionIds'])
        elif 'textValue' in item:
            value = item['textValue']
        elif 'dateValue' in item:
            value = item['dateValue']
        else:
            value = item.get('numberValue')
        out.append({'field_id': item['fieldId'], 'value': value})
    return out


def _not_found(err):
    text = (err or '').lower()
    return 'http 404' in text or 'not found' in text


def _db_node(raw, repo, edges=None):
    """A REST issue as a GraphQL node whose `id` is the REST database id,
    which every REST link write takes."""
    node = rest_issue_node(raw, repo, edges=edges)
    node['id'] = raw.get('id')
    return node


def rest_spec_context(cfg, label_names, numbers, repo=None, milestone_titles=None):
    """`wf_issue_io.resolve_spec_context` through REST. (ok, context, err).

    The same keys, with REST values: `labels` maps each name to the
    repository's own spelling, `milestones` maps a title to its number, and
    `issues` maps an issue number to its REST database id. `repo_id` is None,
    since the REST create is addressed by the repository's path.
    """
    repo = _repo(cfg, repo)
    ok, labels, err = _pages('repos/%s/labels' % repo)
    if not ok:
        return False, None, 'could not read the labels: %s' % err
    have_labels = {}
    for item in labels:
        if isinstance(item, dict) and item.get('name'):
            have_labels.setdefault(_label_key(item['name']), item['name'])
    wanted_milestones = sorted(set(milestone_titles or ()))
    have_milestones = {}
    if wanted_milestones:
        ok, milestones, err = _pages('repos/%s/milestones?state=open' % repo)
        if not ok:
            return False, None, 'could not read the milestones: %s' % err
        have_milestones = {m['title']: m['number'] for m in milestones
                           if isinstance(m, dict) and m.get('title')}

    issues, issue_types, issue_parents, issue_live = {}, {}, {}, {}
    missing_issues, types_by_number = [], {}

    def read(number):
        got, raw, why = gh_rest('repos/%s/issues/%d' % (repo, number))
        if not got and _not_found(why):
            return True, None, ''
        if not got or not isinstance(raw, dict):
            return False, None, why or 'unexpected answer for #%d' % number
        return True, raw, ''

    for number in sorted({int(n) for n in numbers}):
        ok, raw, err = read(number)
        if not ok:
            return False, None, 'could not read #%d: %s' % (number, err)
        if raw is None or 'pull_request' in raw:
            missing_issues.append(number)
            continue
        node = rest_issue_node(raw, repo)
        issues[number] = raw.get('id')
        issue_types[number] = types_by_number[number] = (
            (node.get('issueType') or {}).get('name'))
        issue_live[number] = {'title': node.get('title') or '',
                              'fields': issue_field_values(node)}
        issue_parents[number] = (None, None)
        parent_url = raw.get('parent_issue_url')
        if parent_url and repo_of(parent_url) in (None, repo):
            issue_parents[number] = (number_of(parent_url), None)

    # The parent's type, for the hierarchy rule: read once per parent the
    # spec's own issues did not already supply.
    for number, (parent, _type) in list(issue_parents.items()):
        if parent is None:
            continue
        if parent not in types_by_number:
            ok, raw, err = read(parent)
            if not ok:
                return False, None, 'could not read #%d: %s' % (parent, err)
            types_by_number[parent] = ((raw or {}).get('type') or {}).get('name')
        issue_parents[number] = (parent, types_by_number[parent])

    return True, {
        'repo_id': None,
        'repo': repo,
        'labels': {n: have_labels[_label_key(n)] for n in label_names
                   if _label_key(n) in have_labels},
        'missing_labels': [n for n in label_names
                           if _label_key(n) not in have_labels],
        'milestones': {t: have_milestones[t] for t in wanted_milestones
                       if t in have_milestones},
        'missing_milestones': [t for t in wanted_milestones
                               if t not in have_milestones],
        'issues': issues,
        'issue_types': issue_types,
        'issue_parents': issue_parents,
        'issue_live': issue_live,
        'missing_issues': missing_issues,
    }, ''


def rest_write_fields(cfg, number, field_inputs, repo=None):
    """Write field values on one issue. (ok, values, err), where `values` is
    every value the issue now carries, as GitHub answered the write."""
    ok, values, err = gh_rest('repos/%s/issues/%d/issue-field-values'
                              % (_repo(cfg, repo), int(number)), 'POST',
                              {'issue_field_values': rest_field_payload(field_inputs)})
    if not ok:
        return False, None, err
    values = values if isinstance(values, list) else []
    remember_field_ids(values)
    return True, values, ''


def rest_add_sub_issue(cfg, parent_number, child_db_id, repo=None):
    """Put an issue under a parent, moving it from any other. (ok, err)."""
    ok, _data, err = gh_rest('repos/%s/issues/%d/sub_issues'
                             % (_repo(cfg, repo), int(parent_number)), 'POST',
                             {'sub_issue_id': child_db_id, 'replace_parent': True})
    return ok, err


def rest_create(cfg, ctx, payload, field_inputs, parent_number):
    """Create one issue, then write its fields and its parent.
    (ok, node, errors).

    `payload` is the REST create body: title, body, label names, milestone
    number and type name. `ok` is False only when no issue was created. An
    issue that was created and then failed a later write comes back with
    `ok` True, its node and the errors, so its number is still recorded and a
    re-run finishes it as an update.
    """
    repo = ctx['repo']
    ok, raw, err = gh_rest('repos/%s/issues' % repo, 'POST', payload)
    if not ok or not isinstance(raw, dict) or not raw.get('number'):
        return False, None, [err or 'the create returned no issue']
    node = _db_node(raw, repo)
    number = raw['number']
    errors = []
    if field_inputs:
        done, values, why = rest_write_fields(cfg, number, field_inputs, repo)
        if done:
            node['issueFieldValues'] = field_value_nodes(values)
        else:
            errors.append('set fields failed: %s' % why)
    if parent_number is not None and not errors:
        done, why = rest_add_sub_issue(cfg, parent_number, raw.get('id'), repo)
        if done:
            node['parent'] = {'number': int(parent_number),
                              'repository': {'nameWithOwner': repo}}
        else:
            errors.append('set parent failed: %s' % why)
    return True, node, errors


def rest_read_issue_for_update(cfg, number, repo=None):
    """One issue with its blocked-by edges, `id` its database id.
    (ok, node, err)."""
    repo = _repo(cfg, repo)
    ok, raw, err = gh_rest('repos/%s/issues/%d' % (repo, int(number)))
    if not ok or not isinstance(raw, dict):
        return False, None, err or 'issue #%s not found in %s' % (number, repo)
    return True, _db_node(raw, repo, edges=rest_blocked_by(cfg, number, repo=repo)), ''


def rest_edit_issue(cfg, number, changes, repo=None):
    """PATCH an issue's title, body, milestone or type. (ok, err)."""
    ok, _data, err = gh_rest('repos/%s/issues/%d' % (_repo(cfg, repo), int(number)),
                             'PATCH', changes)
    return ok, err


def rest_edit_labels(cfg, number, add, remove, repo=None):
    """Add and take off labels on one issue. (ok, err)."""
    repo = _repo(cfg, repo)
    if add:
        ok, _data, err = gh_rest('repos/%s/issues/%d/labels' % (repo, int(number)),
                                 'POST', {'labels': list(add)})
        if not ok:
            return False, err
    for name in remove or ():
        ok, _data, err = gh_rest('repos/%s/issues/%d/labels/%s'
                                 % (repo, int(number), quote(name, safe='')),
                                 'DELETE')
        if not ok:
            return False, err
    return True, ''


def rest_issue_db_ids(cfg, numbers, repo=None):
    """{number: REST database id} for each issue that could be read."""
    found = {}
    for number in sorted({int(n) for n in numbers}):
        ok, raw, _err = gh_rest('repos/%s/issues/%d' % (_repo(cfg, repo), number))
        if ok and isinstance(raw, dict) and raw.get('id') is not None:
            found[number] = raw['id']
    return found


def rest_add_blocked_by(cfg, number, blocking_db_id, repo=None):
    """Add one blocked-by edge. (ok, err)."""
    ok, _data, err = gh_rest('repos/%s/issues/%d/dependencies/blocked_by'
                             % (_repo(cfg, repo), int(number)), 'POST',
                             {'issue_id': blocking_db_id})
    return ok, err


def rest_remove_blocked_by(cfg, number, blocking_db_id, repo=None):
    """Remove one blocked-by edge. (ok, err)."""
    ok, _data, err = gh_rest('repos/%s/issues/%d/dependencies/blocked_by/%s'
                             % (_repo(cfg, repo), int(number), blocking_db_id),
                             'DELETE')
    return ok, err
