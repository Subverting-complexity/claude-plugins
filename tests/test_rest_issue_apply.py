#!/usr/bin/env python3
"""
`wf issue-apply` in a session that blocks GraphQL and every `orgs/...` address.

A Claude Code cloud session answers GraphQL with HTTP 403 and refuses the org
endpoints too, so the org's issue types and fields cannot be read the usual
way and nothing could be filed. The REST path reads the field ids, option
names and type names from the repository's own issues, and creates and edits
the issue through repository addresses. These tests run the whole command
against an in-memory GitHub that refuses GraphQL and `orgs/...`, and check
that the issue lands with its type, fields, edges and `Stage`, that nothing
after the first refused GraphQL request goes to GraphQL or to an org address,
and that a field no issue carries is named and nothing is filed.

Run standalone (`python3 tests/test_rest_issue_apply.py`) or via `run-tests.sh`.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock
from urllib.parse import unquote

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'synergy', 'scripts'))
import wf  # noqa: E402
import wf_capabilities  # noqa: E402
import wf_io  # noqa: E402
import wf_rest  # noqa: E402


REPO = 'acme/widgets'
BASE = 'repos/%s/' % REPO
FORBIDDEN = (1, '{"message":"Forbidden"}', 'gh: Forbidden (HTTP 403)')
NOT_FOUND = (1, '{"message":"Not Found"}', 'gh: Not Found (HTTP 404)')

# The REST ids of the org's fields, as the repository's issues carry them.
FIELDS = {
    'Priority': (37200542, 'single_select'),
    'Effort': (37200543, 'single_select'),
    'Ownership': (37200544, 'single_select'),
    'Stage': (37200545, 'single_select'),
    'Classification': (46475853, 'multi_select'),
}
FIELDS_BY_ID = {fid: (name, kind) for name, (fid, kind) in FIELDS.items()}


def _page(path):
    """The `page` a REST list asks for; 1 when it names none."""
    for part in path.split('?', 1)[-1].split('&'):
        if part.startswith('page='):
            return int(part[len('page='):])
    return 1


def _cfg():
    return {'org': 'acme', 'repo': 'widgets', 'default_branch': 'main',
            'labels': {}, 'review_labels': {}, 'fields': {}, 'board': {}}


def _value(name, option):
    fid, kind = FIELDS[name]
    value = {'issue_field_id': fid, 'issue_field_name': name, 'data_type': kind}
    if kind == 'multi_select':
        names = option if isinstance(option, list) else [option]
        value['multi_select_options'] = [{'id': 1, 'name': n} for n in names]
        value['value'] = names
    else:
        value['single_select_option'] = {'id': 1, 'name': option}
        value['value'] = option
    return value


def _issue(number, type_name, values, labels=()):
    return {'id': 1000 + number, 'node_id': 'I_%d' % number, 'number': number,
            'title': 'Issue %d' % number, 'body': 'Body %d' % number,
            'html_url': 'https://github.com/%s/issues/%d' % (REPO, number),
            'state': 'open', 'labels': [{'name': n} for n in labels],
            'milestone': None, 'assignees': [],
            'type': {'id': 9, 'name': type_name} if type_name else None,
            'issue_field_values': values}


def _seed(effort=True):
    """Two existing issues. #10 carries every field the spec writes, and #11
    is an Epic carrying the three the picker reads."""
    ten = [_value('Priority', 'High'), _value('Ownership', 'Code agent'),
           _value('Stage', 'Backlog'), _value('Classification', ['Bug Fix'])]
    if effort:
        ten.append(_value('Effort', 'Low'))
    return {10: _issue(10, 'Bug', ten, ['docs']),
            11: _issue(11, 'Epic', [_value('Priority', 'Medium'),
                                    _value('Ownership', 'Human')])}


class _BlockedGitHub(object):
    """A GitHub that refuses GraphQL and `orgs/...`, and keeps the issues the
    REST writes make, so every read after a write sees it."""

    def __init__(self, issues):
        self.issues = issues
        self.labels = ['docs', 'bug']
        self.blockers = {}
        self.calls = []
        self.writes = []

    def paths(self):
        return [c[c.index('-X') + 2] for c in self.calls
                if c[:2] == ['gh', 'api'] and '-X' in c]

    def run(self, cmd, input_text=None):
        self.calls.append(list(cmd))
        if cmd[:3] == ['gh', 'api', 'graphql']:
            return FORBIDDEN
        if cmd[:2] == ['gh', 'api'] and '-X' in cmd:
            method, path = cmd[cmd.index('-X') + 1], cmd[cmd.index('-X') + 2]
            body = json.loads(input_text) if input_text else None
            if method != 'GET':
                self.writes.append((method, path, body))
            return self._rest(method, path, body)
        if cmd[:2] in (['gh', 'issue'], ['gh', 'pr']):
            return 1, '', 'HTTP 403: Forbidden (https://api.github.com/graphql)'
        return 1, '', 'unexpected command %r' % cmd

    def _by_id(self, db_id):
        return next(i for i in self.issues.values() if i['id'] == db_id)

    def _rest(self, method, path, body):
        if path.startswith('orgs/'):
            return FORBIDDEN
        if not path.startswith(BASE):
            return 1, '', 'unexpected REST call %s %s' % (method, path)
        rest = path[len(BASE):]
        if method == 'GET' and rest.startswith('issues?state=all'):
            page = _page(rest)
            items = list(self.issues.values()) if page == 1 else []
            return 0, json.dumps(items), ''
        if method == 'GET' and rest.startswith('labels?'):
            page = _page(rest)
            items = [{'name': n} for n in self.labels] if page == 1 else []
            return 0, json.dumps(items), ''
        if method == 'POST' and rest == 'issues':
            number = max(self.issues) + 1
            raw = _issue(number, body.get('type'), [], body.get('labels') or [])
            raw['title'], raw['body'] = body['title'], body.get('body') or ''
            self.issues[number] = raw
            return 0, json.dumps(raw), ''
        parts = rest.split('/')
        if parts[0] != 'issues' or not parts[1].isdigit():
            return 1, '', 'unexpected REST call %s %s' % (method, path)
        number = int(parts[1])
        if number not in self.issues:
            return NOT_FOUND
        issue = self.issues[number]
        tail = '/'.join(parts[2:])
        if method == 'GET' and tail == '':
            return 0, json.dumps(issue), ''
        if method == 'PATCH' and tail == '':
            if 'type' in body:
                issue['type'] = {'id': 9, 'name': body['type']}
            issue.update({k: v for k, v in body.items() if k in ('title', 'body')})
            return 0, json.dumps(issue), ''
        if method == 'POST' and tail == 'issue-field-values':
            kept = {v['issue_field_id']: v for v in issue['issue_field_values']}
            for item in body['issue_field_values']:
                name, _kind = FIELDS_BY_ID[item['field_id']]
                kept[item['field_id']] = _value(name, item['value'])
            issue['issue_field_values'] = list(kept.values())
            return 0, json.dumps(issue['issue_field_values']), ''
        if method == 'POST' and tail == 'sub_issues':
            child = self._by_id(body['sub_issue_id'])
            child['parent_issue_url'] = 'https://api.github.com/%sissues/%d' % (
                BASE, number)
            return 0, json.dumps(issue), ''
        if tail.startswith('dependencies/blocked_by'):
            have = self.blockers.setdefault(number, [])
            if method == 'GET':
                return 0, json.dumps([
                    {'number': n, 'state': self.issues[n]['state'],
                     'title': self.issues[n]['title'],
                     'repository_url': 'https://api.github.com/repos/%s' % REPO}
                    for n in have]), ''
            if method == 'POST':
                have.append(self._by_id(body['issue_id'])['number'])
                return 0, json.dumps(issue), ''
            if method == 'DELETE':
                have.remove(self._by_id(int(tail.rsplit('/', 1)[1]))['number'])
                return 0, json.dumps(issue), ''
        if method == 'POST' and tail == 'labels':
            issue['labels'].extend({'name': n} for n in body['labels'])
            return 0, json.dumps(issue['labels']), ''
        if method == 'DELETE' and tail.startswith('labels/'):
            name = unquote(tail[len('labels/'):])
            issue['labels'] = [l for l in issue['labels'] if l['name'] != name]
            return 0, '[]', ''
        if method == 'POST' and tail == 'comments':
            return 0, '{}', ''
        return 1, '', 'unexpected REST call %s %s' % (method, path)


class _Case(unittest.TestCase):

    def setUp(self):
        wf_io.reset_graphql_state()
        wf_rest.reset_rest_state()
        self.addCleanup(wf_io.reset_graphql_state)
        self.addCleanup(wf_rest.reset_rest_state)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.cache = {}
        os.environ.pop(wf_io.GRAPHQL_ENV, None)
        for p in (mock.patch.object(wf, 'load_capability_cache',
                                    lambda root=None: dict(self.cache)),
                  mock.patch.object(wf, 'merge_capability_cache',
                                    lambda values, root=None: self.cache.update(values)),
                  mock.patch.object(wf, 'load_config', lambda: (True, _cfg(), ''))):
            p.start()
            self.addCleanup(p.stop)

    def _apply(self, entries, hub):
        path = os.path.join(self.dir, 'spec.json')
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'issues': entries}, fh)
        args = wf.build_parser().parse_args(['issue-apply', path])
        out, err = io.StringIO(), io.StringIO()
        code = None
        with mock.patch.object(wf, 'run', hub.run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                wf.cmd_issue_apply(args)
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(out.getvalue()), err.getvalue()

    def _story(self, **fields):
        values = {'field-priority': 'High', 'field-effort': 'Medium',
                  'field-ownership': 'Code agent'}
        values.update(fields)
        return {'key': 'a', 'title': 'A story', 'kind': 'story', 'body': 'Why.',
                'labels': ['docs'], 'fields': values}

    def _posts(self, hub, tail):
        return [(p, b) for m, p, b in hub.writes if m == 'POST' and p.endswith(tail)]

    def assert_no_graphql_after_the_first(self, hub):
        graphql = [c for c in hub.calls if c[:3] == ['gh', 'api', 'graphql']]
        self.assertLessEqual(len(graphql), 1)
        self.assertEqual([p for p in hub.paths() if p.startswith('orgs/')], [])
        self.assertEqual([c for c in hub.calls if c[:2] in (['gh', 'issue'],
                                                           ['gh', 'pr'])], [])


class TestCreateWithEverythingBlocked(_Case):

    def test_the_issue_lands_with_its_type_fields_edge_and_stage(self):
        hub = _BlockedGitHub(_seed())
        entry = self._story()
        entry['blocked_by'] = [10]
        code, payload, notice = self._apply([entry], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertIn('REST', notice)
        self.assert_no_graphql_after_the_first(hub)

        created = self._posts(hub, BASE + 'issues')
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0][1], {'title': 'A story', 'body': 'Why.',
                                         'type': 'User Story', 'labels': ['docs']})

        # The ids are the REST ids the existing issues carry, and the options
        # go by name.
        field_write = self._posts(hub, 'issues/12/issue-field-values')[0][1]
        sent = {v['field_id']: v['value'] for v in field_write['issue_field_values']}
        self.assertEqual(sent, {37200542: 'High', 37200543: 'Medium',
                                37200544: 'Code agent',
                                46475853: ['New Feature']})
        self.assertEqual(self._posts(hub, 'issues/12/dependencies/blocked_by'),
                         [(BASE + 'issues/12/dependencies/blocked_by',
                           {'issue_id': 1010})])

        # `Stage` is written last, through REST, and reads back: #10 is open,
        # so the new issue waits on it.
        stage = [b for _p, b in self._posts(hub, 'issues/12/issue-field-values')
                 if b['issue_field_values'][0]['field_id'] == 37200545]
        self.assertEqual(stage, [{'issue_field_values': [
            {'field_id': 37200545, 'value': 'Blocked'}]}])
        result = payload['applied'][0]
        self.assertEqual(result['number'], 12)
        self.assertTrue(result['stage_set'])
        self.assertEqual(result['mismatches'], [])
        self.assertEqual(payload['numbers_written_back'], True)
        # The field ids are kept for later runs; the GraphQL record is not
        # written, because these ids and option names are not GraphQL's.
        self.assertEqual(self.cache['rest_field_ids']['Effort'], 37200543)
        self.assertNotIn('field_map', self.cache)

    def test_an_option_no_issue_carries_but_the_plugin_knows_is_sent(self):
        hub = _BlockedGitHub(_seed())
        code, payload, _ = self._apply([self._story(**{'field-priority': 'Urgent'})],
                                       hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        write = self._posts(hub, 'issues/12/issue-field-values')[0][1]
        self.assertIn({'field_id': 37200542, 'value': 'Urgent'},
                      write['issue_field_values'])

    def test_an_option_nobody_defines_is_refused_before_anything_is_written(self):
        hub = _BlockedGitHub(_seed())
        code, payload, _ = self._apply([self._story(**{'field-priority': 'Whenever'})],
                                       hub)
        self.assertEqual(code, wf.EXIT_SPEC, payload)
        self.assertEqual(hub.writes, [])

    def test_a_field_no_issue_carries_is_named_and_nothing_is_filed(self):
        hub = _BlockedGitHub(_seed(effort=False))
        code, payload, _ = self._apply([self._story()], hub)
        self.assertEqual(code, wf.EXIT_CAPABILITY, payload)
        self.assertEqual(payload['unresolved_fields'], ['Effort'])
        self.assertIn('Effort', payload['reason'])
        self.assertEqual(hub.writes, [])
        self.assert_no_graphql_after_the_first(hub)

    def test_a_child_is_put_under_its_parent(self):
        hub = _BlockedGitHub(_seed())
        hub.issues[11]['type'] = {'id': 9, 'name': 'Feature'}
        entry = self._story()
        entry['parent'] = 11
        code, payload, _ = self._apply([entry], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(self._posts(hub, 'issues/11/sub_issues'),
                         [(BASE + 'issues/11/sub_issues',
                           {'sub_issue_id': 1012, 'replace_parent': True})])
        self.assertEqual(payload['applied'][0]['mismatches'], [])


class TestUpdateWithEverythingBlocked(_Case):

    def test_a_changed_field_is_written_through_rest_and_read_back(self):
        hub = _BlockedGitHub(_seed())
        code, payload, _ = self._apply(
            [{'number': 10, 'fields': {'field-priority': 'Low'},
              'labels': ['bug']}], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assert_no_graphql_after_the_first(hub)
        result = payload['applied'][0]
        self.assertIn('fields', result['changed'])
        self.assertIn('labels', result['changed'])
        self.assertEqual(result['mismatches'], [])
        write = self._posts(hub, 'issues/10/issue-field-values')[0][1]
        self.assertEqual(write, {'issue_field_values': [
            {'field_id': 37200542, 'value': 'Low'}]})
        self.assertEqual(self._posts(hub, 'issues/10/labels'),
                         [(BASE + 'issues/10/labels', {'labels': ['bug']})])

    def test_an_edge_the_entry_no_longer_names_comes_off(self):
        hub = _BlockedGitHub(_seed())
        hub.blockers[10] = [11]
        code, payload, _ = self._apply([{'number': 10, 'blocked_by': []}], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertIn(('DELETE', BASE + 'issues/10/dependencies/blocked_by/1011', None),
                      hub.writes)
        self.assertIn('removed blocked-by #11', payload['applied'][0]['changed'])


class TestACachedRecordWithGraphqlBlocked(_Case):

    def test_the_run_switches_to_the_repository_record(self):
        # A GraphQL record from an earlier run: its ids are GraphQL node ids,
        # which no REST write takes, so the spec is checked again.
        self.cache.update({
            'type_capable': True, 'type_map': {'User Story': 'IT_story'},
            'field_map': {n: {'id': 'F_%s' % n, 'data_type': 'single-select',
                              'options': {'High': 'o1', 'Medium': 'o2',
                                          'Code agent': 'o3'}}
                          for n in ('Priority', 'Effort', 'Ownership', 'Stage')},
            'owner_kind': 'organization', 'fetched_at': int(time.time()),
            'schema': wf_capabilities.CAPABILITY_CACHE_SCHEMA})
        hub = _BlockedGitHub(_seed())
        code, payload, _ = self._apply([self._story()], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assert_no_graphql_after_the_first(hub)
        write = self._posts(hub, 'issues/12/issue-field-values')[0][1]
        self.assertIn({'field_id': 37200543, 'value': 'Medium'},
                      write['issue_field_values'])


class TestTheFieldIdLookup(_Case):

    def test_a_field_an_issue_carries_never_asks_the_org(self):
        hub = _BlockedGitHub(_seed())
        with mock.patch.object(wf, 'run', hub.run):
            fid = wf_rest.rest_field_id(_cfg(), 'Effort')
        self.assertEqual(fid, 37200543)
        self.assertEqual([p for p in hub.paths() if p.startswith('orgs/')], [])


if __name__ == '__main__':
    unittest.main()


class _FieldWriteRefused(_BlockedGitHub):
    """A GitHub that takes the create and then refuses the field write."""

    def _rest(self, method, path, body):
        if method == 'POST' and path.endswith('/issue-field-values'):
            return 1, '', 'gh: Validation Failed (HTTP 422)'
        return _BlockedGitHub._rest(self, method, path, body)


class TestAWriteAfterTheCreateFails(_Case):

    def test_the_number_is_kept_and_the_run_is_partial(self):
        hub = _FieldWriteRefused(_seed())
        code, payload, _err = self._apply([self._story()], hub)
        self.assertEqual(code, wf.EXIT_PARTIAL, payload)
        result = payload['applied'][0]
        self.assertEqual(result['number'], 12)
        self.assertTrue(result['errors'], result)
        self.assertTrue(payload['numbers_written_back'])
        # The entry failed, so its stage is not decided or written.
        self.assertNotIn('stage_set', result)


class TestEdgesFollowTheTargetRepository(_Case):

    def test_a_blocked_by_edge_is_written_in_the_repo_the_run_names(self):
        hub = _BlockedGitHub(_seed())
        entry = self._story()
        entry['blocked_by'] = [10]
        path = os.path.join(self.dir, 'spec.json')
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'issues': [entry]}, fh)
        other = dict(_cfg(), repo='elsewhere')
        args = wf.build_parser().parse_args(['issue-apply', path, '--repo', REPO])
        with mock.patch.object(wf, 'load_config', lambda: (True, other, '')), \
                mock.patch.object(wf, 'run', hub.run), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                wf.cmd_issue_apply(args)
            except SystemExit:
                pass
        edges = [p for _m, p, _b in hub.writes if 'dependencies/blocked_by' in p]
        self.assertTrue(edges)
        self.assertEqual([p for p in edges if not p.startswith(BASE)], [])


class TestTheStageStepFollowsTheTargetRepository(_Case):
    """`--repo` names where the issues are, so the stage step reads and writes
    there too: the same number in the configured repository is another issue
    (#472)."""

    def _apply_elsewhere(self, entries, hub):
        path = os.path.join(self.dir, 'spec.json')
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'issues': entries}, fh)
        other = dict(_cfg(), repo='elsewhere')
        args = wf.build_parser().parse_args(['issue-apply', path, '--repo', REPO])
        out = io.StringIO()
        code = None
        with mock.patch.object(wf, 'load_config', lambda: (True, other, '')), \
                mock.patch.object(wf, 'run', hub.run), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                wf.cmd_issue_apply(args)
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(out.getvalue())

    def test_every_read_and_write_goes_to_the_named_repo(self):
        issues = _seed()
        issues[10]['labels'].append({'name': 'needs-refinement'})
        hub = _BlockedGitHub(issues)
        create = self._story()
        create['blocked_by'] = [10]
        update = {'number': 10, 'fields': {'field-priority': 'Low'}}
        code, payload = self._apply_elsewhere([create, update], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)

        rest = [p for p in hub.paths() if not p.startswith('orgs/')]
        self.assertTrue(rest)
        self.assertEqual([p for p in rest if not p.startswith(BASE)], [])

        by_number = {r['number']: r for r in payload['applied']}
        # The new issue waits on #10, read from the named repository's edges.
        self.assertEqual(by_number[12]['stage'], 'Blocked')
        self.assertTrue(by_number[12]['stage_set'])
        self.assertTrue(by_number[10]['stage_set'])
        self.assertEqual(issues[12]['issue_field_values'][-1]
                         ['single_select_option']['name'], 'Blocked')
        # The retired label came off #10 in the named repository.
        self.assertNotIn('needs-refinement',
                         [l['name'] for l in issues[10]['labels']])

    def test_the_graphql_route_is_handed_the_named_repo(self):
        seen = []

        def edges(cfg, numbers):
            seen.append(('edges', cfg['org'], cfg['repo']))
            return {n: [] for n in numbers}, []

        def facets(cfg, numbers=None, **_kw):
            seen.append(('facets', cfg['org'], cfg['repo']))
            return True, {'stage': {n: 'Backlog' for n in numbers}}, ''

        def stages(cfg, wanted, ids=None, extra=None):
            seen.append(('stages', cfg['org'], cfg['repo']))
            return {n: (True, '') for n in wanted}

        import wf_issue_apply
        plan = {'entry': {'number': 10}, 'fields': {
            'Ownership': {'value': 'Code agent'}}}
        result = {'number': 10, 'errors': [], 'changed': [], 'mismatches': [],
                  'issue': {'labels': {'nodes': [{'name': 'needs-refinement'}]}}}
        calls = []
        with mock.patch.object(wf_issue_apply, 'issue_edges_map', edges), \
                mock.patch.object(wf_issue_apply, 'fetch_issue_facets', facets), \
                mock.patch.object(wf_issue_apply, 'set_stages', stages), \
                mock.patch.object(wf_issue_apply, 'graphql_blocked', lambda: False), \
                mock.patch.object(wf_issue_apply, 'run',
                                  lambda args, **_kw: calls.append(args) or (0, '', '')):
            wf_issue_apply.lifecycle_phase(dict(_cfg(), org='other', repo='elsewhere'),
                                           [plan], [result], REPO)
        self.assertEqual(seen, [('edges', 'acme', 'widgets'),
                                ('facets', 'acme', 'widgets'),
                                ('stages', 'acme', 'widgets')])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][calls[0].index('--repo') + 1], REPO)
        self.assertTrue(result['stage_set'])
