#!/usr/bin/env python3
"""
Integration tests for the `wf` CLI's I/O shell (synergy/scripts/wf.py).

The pure decision logic in `wf_core.py` is covered exhaustively by
`tests/test_decision_logic.py`. That suite is deliberately pure — no git, no
`gh`, no I/O — which leaves the *shell* in `wf.py` untested: the atomic claim
push, the status-emission contract (`ok` / `no-candidates` / `all-blocked` /
`error` / `unsupported`), and the two historical `gh`-output-shape bugs. This
glue runs on every real workflow invocation but had no regression net, so a
refactor or a `gh` output-shape change could silently break a fast path with no
test failing.

These tests close that gap **without hitting GitHub**:

  - the atomic-claim CAS is exercised against a real local git repo plus a
    local *bare* remote (no network), so the create / lost / error / release
    behaviour is locked in with repeatable plumbing;
  - the status contract is exercised with `wf`'s own seams
    (`check_environment`, `load_config`, `assemble_candidates`, `acquire_claim`)
    stubbed, asserting each command emits the right `status` and exit code;
  - the shape-regression guards run at the I/O-shell paths that *consume* the
    two shapes (`merged_pr_closing`, `cmd_post_merge`, `_graphql_args`).

Run standalone (`python3 tests/test_io_shell.py`) or via `run-tests.sh` /
`run-tests.ps1`, which now discover every `tests/test_*.py` module.
"""

import contextlib
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

# ── Subject under test ───────────────────────────────────────────────────────
# Import the I/O shell itself (not just its pure core). The shell talks to
# `gh`/`git` through the module-level `run`, `gh_json`, and `gh_graphql`
# helpers, so the tests stub those seams (or use real local git) rather than
# the network.
sys.path.insert(
    0,
    os.path.join(os.path.dirname(__file__), '..', 'synergy', 'scripts'),
)
import wf  # noqa: E402
import wf_core  # noqa: E402  (the batch-size cap)
import wf_review  # noqa: E402

# `WfCommandTestCase` holds the env/facets/claims mocking pattern most of the
# classes below need, plus the `_facets` fixture and its `_use_cfg` helper —
# see `tests/helpers.py` for why they live there instead of here.
sys.path.insert(0, os.path.dirname(__file__))
from helpers import WfCommandTestCase, facets as _facets  # noqa: E402


# ── helpers ──────────────────────────────────────────────────────────────────

def _capture(func, *args, **kwargs):
    """Run a command function; return (exit_code, parsed_stdout_json).

    Every command ends in `emit()`, which writes a single JSON object to stdout
    and calls `sys.exit(code)`. Redirect stdout, catch the SystemExit, and parse
    the captured object so a test can assert on both the status and the code.
    """
    buf = io.StringIO()
    code = None
    with contextlib.redirect_stdout(buf):
        try:
            func(*args, **kwargs)
        except SystemExit as exc:
            code = exc.code
    out = buf.getvalue()
    payload = json.loads(out) if out.strip() else None
    return code, payload


def _pick_args(*argv):
    """Build a parsed `pick` Namespace with real argparse defaults."""
    return wf.build_parser().parse_args(['pick', *argv])


def _candidates_args(*argv):
    """Build a parsed `candidates` Namespace with real argparse defaults."""
    return wf.build_parser().parse_args(['candidates', *argv])


_BASE_CFG = {
    'org': 'acme', 'repo': 'widgets', 'default_branch': 'main',
    'branch_convention': 'feature/{number}/{short-desc}',
    'labels': {}, 'review_labels': {}, 'fields': {},
    'type_capable': False,
    # A board is a view and nothing more since 12.0.0: an issue's state is the
    # org's `Stage` field, so nothing here reads or writes a board item. What
    # is left of the section is the project's own id and title.
    'board': {'project_node_id': 'PVT_base', 'project_title': None},
}


# The org's `Stage` field as the capability record carries it: every option the
# plugin ever writes, with the id a mutation names.
_STAGE_META = {
    'id': 'F_stage', 'data_type': 'single-select',
    'options': {name: 'o_stage_%d' % i
                for i, name in enumerate(wf_core.STAGE_NAMES.values())},
}

_STAGE_BY_ID = {i: name for name, i in _STAGE_META['options'].items()}


def _cfg(**over):
    """A deep copy of the baseline config with top-level overrides applied."""
    cfg = json.loads(json.dumps(_BASE_CFG))
    cfg.update(over)
    return cfg


def _isolate_checkout(case):
    """Point `wf.repo_root` at an empty temporary directory for one test.

    A command that reads `.claude/` state (the issue-field cache, claim
    markers) would otherwise read the checkout the tests run in, so a file a
    synergy run left there changes the result (#376).
    """
    root = tempfile.mkdtemp()
    case.addCleanup(shutil.rmtree, root, True)
    patch = mock.patch.object(wf, 'repo_root', lambda: root)
    patch.start()
    case.addCleanup(patch.stop)


# A body the unclear check passes: long enough, with acceptance criteria. A
# fixture's body is not what most tests are about, so it must not be the reason
# an issue leaves the pool.
_CLEAR_BODY = ('## Summary\n\nChange the thing the story names.\n\n'
               '## Acceptance criteria\n\n- [ ] The thing is changed.\n')


def _candidate(number, labels=(), milestone=None, stage=None):
    return {'number': number, 'title': 'issue %d' % number,
            'labels': list(labels), 'body': _CLEAR_BODY, 'milestone': milestone,
            'url': '', 'stage': stage}


def _git_available():
    try:
        return subprocess.run(['git', '--version'],
                              capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


# ── status-emission contract ─────────────────────────────────────────────────

class TestPickStatusContract(WfCommandTestCase):
    """`wf pick` must emit the documented status + exit code for each outcome.

    The selection/claim logic is driven through `wf`'s own seams; no network.
    """

    def test_empty_pool_emits_no_candidates(self):
        self._use_cfg(_cfg())
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, [], '')):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_NO_CANDIDATES)
        self.assertEqual(payload['status'], 'no-candidates')

    def test_all_claims_lost_emits_all_blocked(self):
        """Every candidate lost to a rival → all-blocked, never a false ok."""
        self._use_cfg(_cfg())
        pool = [_candidate(1), _candidate(2)]
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, pool, '')), \
                mock.patch.object(wf, 'acquire_claim', return_value='lost'):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_ALL_BLOCKED)
        self.assertEqual(payload['status'], 'all-blocked')
        # Each lost claim is reported as a side effect.
        self.assertEqual({s['issue'] for s in payload['side_effects']}, {1, 2})

    def test_a_pool_read_that_failed_is_an_error_not_an_empty_pool(self):
        """An unreadable pool and a finished backlog look identical to the
        caller, so the one that is a failure says so."""
        self._use_cfg(_cfg())
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(False, None, 'HTTP 502')):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')
        self.assertIn('HTTP 502', payload['reason'])

    def test_a_project_with_no_board_can_still_pick(self):
        """The pool is the issues themselves since 12.0.0, so a project that
        has never made a board has a pool exactly like any other."""
        self._use_cfg(_cfg(board={}))
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, [], '')):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_NO_CANDIDATES)
        self.assertEqual(payload['status'], 'no-candidates')

    def test_type_capable_feature_mode_uses_native_types(self):
        """feature mode on a type-capable org filters by native issueType."""
        self._use_cfg(_cfg(type_capable=True))
        with mock.patch.object(wf, 'load_issue_facets',
                               return_value=_facets({1: 'User Story', 2: 'Bug'})), \
                mock.patch.object(wf, 'assemble_candidates',
                                  return_value=(True, [_candidate(1), _candidate(2)], '')):
            # Only issue 1 (User Story) passes the native-type filter;
            # then all claims are lost → all-blocked.
            with mock.patch.object(wf, 'acquire_claim', return_value='lost'):
                code, payload = _capture(wf.cmd_pick, _pick_args('--mode', 'feature'))
        self.assertEqual(code, wf.EXIT_ALL_BLOCKED)
        self.assertEqual(payload['status'], 'all-blocked')
        # Only the User Story candidate was attempted (issue 2 / Bug was filtered out).
        self.assertEqual([s['issue'] for s in payload['side_effects']], [1])

    def test_feature_mode_without_native_types_is_refused(self):
        """No classifier, no answer -- and it says which, rather than guessing."""
        self._use_cfg(_cfg(type_capable=False))
        with mock.patch.object(wf, 'load_issue_facets', return_value=_facets({})), \
                mock.patch.object(wf, 'assemble_candidates',
                                  return_value=(True, [_candidate(1)], '')):
            code, payload = _capture(wf.cmd_pick, _pick_args('--mode', 'feature'))
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(payload['status'], 'no-capabilities')
        self.assertIn('native issue type', payload['reason'])

    def test_story_mode_never_asks_the_org_for_a_type(self):
        self._use_cfg(_cfg(type_capable=False))
        with mock.patch.object(wf, 'load_issue_facets', return_value=_facets({})), \
                mock.patch.object(wf, 'assemble_candidates',
                                  return_value=(True, [], '')):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_NO_CANDIDATES)
        self.assertEqual(payload['status'], 'no-candidates')

    def test_missing_org_repo_emits_error(self):
        self._use_cfg(_cfg(org=None))
        code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')

    def test_config_load_failure_emits_error(self):
        with mock.patch.object(wf, 'load_config',
                               return_value=(False, None, 'no ClaudeProject.md')):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')
        self.assertIn('ClaudeProject', payload['reason'])

    def test_explicit_closed_issue_emits_all_blocked(self):
        """`--issue N` against an already-closed issue → all-blocked."""
        self._use_cfg(_cfg())

        def fake_run(argv, input_text=None):
            if argv[:3] == ['gh', 'issue', 'view']:
                return 0, json.dumps({
                    'number': 9, 'title': 't', 'labels': [], 'body': '',
                    'milestone': None, 'url': '', 'state': 'CLOSED',
                }), ''
            return 0, '', ''

        with mock.patch.object(wf, 'run', side_effect=fake_run):
            code, payload = _capture(wf.cmd_pick, _pick_args('--issue', '9'))
        self.assertEqual(code, wf.EXIT_ALL_BLOCKED)
        self.assertEqual(payload['status'], 'all-blocked')


# -- bulk-execute: shared branch, sibling dependencies, unclaimed pool read ---

class TestBulkPickPaths(WfCommandTestCase):
    """`pick`'s two bulk affordances: `--no-branch` and `--sibling`.

    Both exist for `bulk-execute`, which claims several stories onto one
    branch. Neither may change single-story behaviour, so each test below has
    a counterpart asserting the default path is untouched.
    """

    @contextlib.contextmanager
    def _claimable(self, candidate, open_issues=(), closed_issues=()):
        """Stub the claim path so one candidate can be claimed without network.

        `open_issues` and `closed_issues` are the candidate's native blocked-by
        edges and their states -- the graph `validate_issue` reads. It used to
        read the body prose and look each reference up one call at a time; the
        edge is the source of truth now, so this stubs the edge.
        """
        edges = ([{'number': int(n), 'state': 'OPEN'} for n in open_issues]
                 + [{'number': int(n), 'state': 'CLOSED'} for n in closed_issues])

        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [candidate], '')), \
                mock.patch.object(wf, 'acquire_claim', return_value='won'), \
                mock.patch.object(wf, 'apply_in_progress', return_value=(True, 'assigned')), \
                mock.patch.object(wf, 'mark_blocked',
                                  return_value=(True, 'moved')), \
                mock.patch.object(wf, 'release_claim', return_value=True), \
                mock.patch.object(wf, 'merged_pr_closing', return_value=None), \
                mock.patch.object(wf, 'issue_edges', return_value=edges), \
                mock.patch.object(wf, 'gh_json', return_value=(True, [], '')), \
                mock.patch.object(wf, 'stage_in_progress',
                                  return_value=(True, 'Stage set to In Progress')) as stage, \
                mock.patch.object(wf, 'checkout_branch',
                                  return_value=('feature/1/x', True, 'created')) as branch:
            yield stage, branch

    def test_no_branch_writes_the_stage_but_creates_no_branch(self):
        """Bulk runs share one branch the caller creates, so `pick` must not."""
        self._use_cfg(_cfg())
        with self._claimable(_candidate(1)) as (stage, branch):
            code, payload = _capture(wf.cmd_pick,
                                     _pick_args('--checkout', '--no-branch'))
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['status'], 'ok')
        stage.assert_called_once()          # the Stage write still happens
        branch.assert_not_called()          # the branch does not
        self.assertTrue(payload['stage_set'])
        self.assertIsNone(payload.get('branch'))
        self.assertFalse(payload['checked_out'])

    def test_checkout_without_no_branch_still_branches(self):
        """The single-story path is unchanged by the new flag existing."""
        self._use_cfg(_cfg())
        with self._claimable(_candidate(1)) as (stage, branch):
            code, payload = _capture(wf.cmd_pick, _pick_args('--checkout'))
        self.assertEqual(code, wf.EXIT_OK)
        stage.assert_called_once()
        branch.assert_called_once()
        self.assertEqual(payload['branch'], 'feature/1/x')
        self.assertTrue(payload['checked_out'])

    def test_open_dependency_blocks_when_it_is_not_a_sibling(self):
        """Baseline: execute's dependency rule is intact with no siblings."""
        self._use_cfg(_cfg())
        cand = _candidate(1)
        cand['body'] += '\nBlocked by #7'
        with self._claimable(cand, open_issues=[7]):
            code, payload = _capture(wf.cmd_pick, _pick_args())
        self.assertEqual(code, wf.EXIT_ALL_BLOCKED)
        self.assertEqual(payload['side_effects'][0]['action'], 'marked-blocked')
        self.assertIn('#7', payload['side_effects'][0]['detail'])

    def test_open_dependency_on_a_sibling_does_not_block(self):
        """Same issue, same open dependency -- but #7 is in this bulk set."""
        self._use_cfg(_cfg())
        cand = _candidate(1)
        cand['body'] += '\nBlocked by #7'
        with self._claimable(cand, open_issues=[7]):
            code, payload = _capture(wf.cmd_pick, _pick_args('--sibling', '7'))
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual(payload['number'], 1)
        self.assertEqual(payload['siblings'], [7])

    def test_sibling_carve_out_does_not_cover_other_dependencies(self):
        """#7 is a sibling, #8 is not -- #8 still blocks the pick."""
        self._use_cfg(_cfg())
        cand = _candidate(1)
        cand['body'] += '\nDepends on #7\nDepends on #8'
        with self._claimable(cand, open_issues=[7, 8]):
            code, payload = _capture(wf.cmd_pick, _pick_args('--sibling', '7'))
        self.assertEqual(code, wf.EXIT_ALL_BLOCKED)
        self.assertIn('#8', payload['side_effects'][0]['detail'])
        self.assertNotIn('#7', payload['side_effects'][0]['detail'])


class TestBestEffortSteps(WfCommandTestCase):
    """A cosmetic side effect must never cost the run its branch.

    The `Stage` write sits between the claim and the branch. If it raises, `checkout_branch` never runs and the story
    is left claimed with nowhere to work -- the one outcome the caller cannot
    recover from on its own.
    """

    def test_the_wrapper_turns_a_raise_into_a_message(self):
        def boom(cfg, number):
            raise ValueError('too many values to unpack')

        ok, msg = wf.best_effort(boom, _cfg(), 1)
        self.assertFalse(ok)
        self.assertIn('ValueError', msg)
        self.assertIn('too many values to unpack', msg)

    def _pick_with(self, **patches):
        with mock.patch.object(wf, 'load_config',
                               return_value=(True, _cfg(), '')),                 mock.patch.object(wf, 'assemble_candidates',
                                  return_value=(True, [_candidate(1)], '')),                 mock.patch.object(wf, 'acquire_claim', return_value='won'),                 mock.patch.object(wf, 'apply_in_progress', return_value=(True, 'assigned')),                 mock.patch.object(wf, 'release_claim'),                 mock.patch.object(wf, 'merged_pr_closing', return_value=None),                 mock.patch.object(wf, 'issue_edges', return_value=[]),                 mock.patch.object(wf, 'gh_json', return_value=(True, [], '')),                 mock.patch.object(wf, 'checkout_branch',
                                  return_value=('feature/1/x', True, 'created')) as branch,                 contextlib.ExitStack() as stack:
            for name, patch in patches.items():
                # `__name__` so the wrapper can label the step it caught,
                # which a bare Mock does not carry and a real function does.
                stack.enter_context(
                    mock.patch.object(wf, name, __name__=name, **patch))
            code, payload = _capture(wf.cmd_pick, _pick_args('--checkout'))
        return code, payload, branch

    def test_a_raising_stage_write_still_leaves_a_branch(self):
        code, payload, branch = self._pick_with(
            stage_in_progress={'side_effect': RuntimeError('field API down')})
        self.assertEqual(code, wf.EXIT_OK)
        branch.assert_called_once()
        self.assertFalse(payload['stage_set'])
        self.assertIn('stage in progress', payload['stage_message'])


def _facet_node(number, type_name=None, values=()):
    """One issue as the facets query returns it."""
    nodes = []
    for field, value in values:
        if isinstance(value, (list, tuple)):
            nodes.append({'field': {'name': field},
                          'options': [{'name': v} for v in value]})
        else:
            nodes.append({'field': {'name': field}, 'name': value})
    return {'number': number,
            'issueType': {'name': type_name} if type_name else None,
            'issueFieldValues': {'nodes': nodes}}


def _facet_page(nodes, has_next=False, cursor='c1'):
    return {'repository': {'issues': {
        'pageInfo': {'hasNextPage': has_next, 'endCursor': cursor},
        'nodes': nodes}}}


class TestIssueFacets(unittest.TestCase):
    """The one query that tells the picker what the org itself says.

    It replaced a query that asked for 200 records on a connection GitHub caps
    at 100. That is a hard `EXCESSIVE_PAGINATION` error rather than a short
    answer, so the query failed on every repo, every time, and the picker fell
    back to labels while reporting a type-capable org. Nothing failed loudly
    enough to notice, which is what these tests are for.
    """

    def _run(self, pages, cfg=None):
        """Drive `fetch_issue_facets` over a scripted list of responses."""
        calls = []

        def fake(query, **fields):
            calls.append((query, fields))
            return (True, pages[len(calls) - 1], '')

        with mock.patch.object(wf, 'gh_graphql', side_effect=fake):
            ok, facets, err = wf.fetch_issue_facets(cfg or _cfg())
        return ok, facets, err, calls

    def test_the_page_size_is_within_githubs_connection_limit(self):
        ok, _, _, calls = self._run([_facet_page([])])
        self.assertTrue(ok)
        size = int(re.search(r'issues\(first:(\d+)', calls[0][0]).group(1))
        self.assertLessEqual(size, 100, 'GitHub rejects a page over 100 outright')

    def test_one_query_answers_type_priority_and_classification(self):
        page = _facet_page([
            _facet_node(1, 'Feature', [('Priority', 'Urgent'),
                                       ('Classification', ['Tech Debt'])]),
            _facet_node(2, 'Bug', [('Priority', 'Low')]),
            _facet_node(3),
        ])
        ok, facets, _, calls = self._run([page])
        self.assertTrue(ok)
        self.assertEqual(len(calls), 1)
        self.assertEqual(facets['types'], {1: 'Feature', 2: 'Bug'})
        self.assertEqual(facets['priority'], {1: 'Urgent', 2: 'Low'})
        self.assertEqual(facets['classification'], {1: ['Tech Debt']})

    def test_a_second_page_is_followed_with_the_cursor(self):
        pages = [_facet_page([_facet_node(1, 'Bug')], has_next=True, cursor='CUR'),
                 _facet_page([_facet_node(2, 'Feature')])]
        ok, facets, _, calls = self._run(pages)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertIn('after:$cursor', calls[1][0])
        self.assertEqual(calls[1][1]['cursor'], 'CUR')
        self.assertEqual(facets['types'], {1: 'Bug', 2: 'Feature'})

    def test_the_first_page_declares_no_cursor_variable(self):
        """An unused non-null variable is a GraphQL error, not a no-op."""
        _, _, _, calls = self._run([_facet_page([])])
        self.assertNotIn('cursor', calls[0][0])
        self.assertNotIn('cursor', calls[0][1])

    def test_paging_stops_at_the_cap_and_says_so(self):
        """A read that stopped at the cap is not a smaller backlog. It used to
        come back as success, and every issue past the cap had no Priority,
        Effort or Ownership as far as the picker knew."""
        pages = [_facet_page([_facet_node(n, 'Bug')], has_next=True,
                             cursor='C%d' % n)
                 for n in range(1, wf.FACET_MAX_PAGES + 2)]
        ok, _, err, calls = self._run(pages)
        self.assertEqual(len(calls), wf.FACET_MAX_PAGES)
        self.assertFalse(ok)
        self.assertIn('more than', err)

    def test_a_failed_query_stops_the_command(self):
        """Every decision reads these fields, so an empty answer is not a
        degraded one. It used to fall back to empty maps, and an empty pool
        read exactly like a finished backlog."""
        with mock.patch.object(wf, 'gh_graphql', return_value=(False, None, 'boom')):
            code, payload = _capture(wf.load_issue_facets, _cfg())
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')
        self.assertIn('boom', payload['reason'])

    def test_a_renamed_field_is_read_under_the_project_name(self):
        """A project that renamed `Priority` still orders by its field."""
        cfg = _cfg(fields={'field-priority': 'Urgency'})
        page = _facet_page([_facet_node(1, 'Bug', [('Urgency', 'High')])])
        with mock.patch.object(wf, 'gh_graphql', return_value=(True, page, '')):
            facets = wf.load_issue_facets(cfg)
        self.assertEqual(facets['priority'], {1: 'High'})


def _open_issue(number, stage='Backlog', labels=(), assignee=None, edges=None):
    """One issue as the open-issue `Stage` query returns it."""
    node = {'number': number, 'title': 'story %d' % number, 'body': '',
            'url': '',
            'labels': {'nodes': [{'name': n} for n in labels]},
            'milestone': None,
            'assignees': {'nodes': [{'login': assignee}] if assignee else []},
            'issueFieldValues': {'nodes': (
                [{'field': {'name': 'Stage'}, 'name': stage}] if stage else [])}}
    if edges is not None:
        node['blockedBy'] = {'nodes': list(edges)}
    return node


def _open_issue_page(nodes, has_next=False, cursor=None):
    return {'repository': {'issues': {
        'pageInfo': {'hasNextPage': has_next, 'endCursor': cursor},
        'nodes': list(nodes)}}}


class TestSpecBodyFile(unittest.TestCase):
    """A body that lives in a file rather than inside the JSON.

    A body is prose -- fenced code, backticks, `$`, quotes, blank lines -- and
    hand-building that into a JSON string in a shell is where bodies get
    mangled. Naming a file sidesteps it.
    """

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, 'body.md')
        with open(self.path, 'w', encoding='utf-8') as fh:
            fh.write('## Summary\n\nA `$PATH` "quote" and a ``fence``.\n')

    def test_the_file_is_read_verbatim(self):
        body, err = wf.entry_body({'body_file': self.path})
        self.assertEqual(err, '')
        self.assertIn('A `$PATH` "quote"', body)

    def test_an_inline_body_wins_and_reads_nothing(self):
        body, err = wf.entry_body({'body': 'inline', 'body_file': 'nope.md'})
        self.assertEqual((body, err), ('inline', ''))

    def test_an_entry_with_neither_has_no_body(self):
        self.assertEqual(wf.entry_body({'title': 'x'}), (None, ''))

    def test_a_file_that_is_not_there_is_a_spec_error(self):
        errors = wf.spec_body_errors([{'title': 'x',
                                       'body_file': os.path.join(self.dir, 'gone.md')}])
        self.assertEqual(len(errors), 1)
        self.assertIn('body_file', errors[0])

    def test_a_readable_spec_reports_nothing(self):
        self.assertEqual(wf.spec_body_errors([{'body_file': self.path}]), [])


class TestTypedCreateInput(unittest.TestCase):
    """What `issue-apply` writes when the org types the issue natively.

    The rule lives at the one place that builds a create, so the three
    commands that file issues cannot each keep their own house style -- which
    is why the board ended up with `[BUG]` titles beside untitled ones and a
    `bug` label beside a `Bug` type.
    """

    CTX = {'repo_id': 'R_1', 'labels': {'type-bug': 'L_type', 'priority-high':
                                        'L_pri', 'status-parked': 'L_parked'}}
    CAPS = {'type_map': {'Bug': 'IT_bug'}}

    def _build(self, entry, native_type='Bug', cfg=None):
        plan = {'type': native_type, 'fields': {}}
        dropped = []
        args = wf._create_input(cfg or _cfg(), self.CTX, self.CAPS, entry, plan,
                                None, entry.get('body'), dropped)
        return args, dropped

    def test_a_type_label_is_not_written_when_the_type_says_it(self):
        args, dropped = self._build(
            {'title': 'Crash on save',
             'labels': ['type-bug', 'priority-high', 'status-parked']})
        self.assertEqual(args['labelIds'], sorted(['L_pri', 'L_parked']))
        self.assertEqual(dropped, ['type-bug'])

    def test_a_kind_prefix_is_not_written_into_the_title(self):
        args, dropped = self._build({'title': '[BUG] Crash on save',
                                     'labels': ['status-parked']})
        self.assertEqual(args['title'], 'Crash on save')
        self.assertIn('[BUG]', dropped)

    def test_the_native_type_is_still_set(self):
        args, _ = self._build({'title': 'Crash on save'})
        self.assertEqual(args['issueTypeId'], 'IT_bug')

    def test_an_untyped_entry_is_stripped_the_same_way(self):
        """On every org: a classifier nothing reads is clutter, not a fallback."""
        args, dropped = self._build({'title': '[BUG] Crash on save',
                                     'labels': ['type-bug', 'status-parked']},
                                    native_type=None)
        self.assertEqual(args['title'], 'Crash on save')
        self.assertEqual(args['labelIds'], ['L_parked'])
        self.assertEqual(dropped, ['type-bug', '[BUG]'])
        self.assertNotIn('issueTypeId', args)

    def test_a_named_milestone_rides_in_the_same_create(self):
        """Sprint placement is part of the one write, not a follow-up edit."""
        ctx = dict(self.CTX, milestones={'Sprint 7': 'MI_7'})
        args = wf._create_input(_cfg(), ctx, self.CAPS,
                                {'title': 'Crash on save', 'milestone': 'Sprint 7'},
                                {'type': 'Bug', 'fields': {}}, None, None, [])
        self.assertEqual(args['milestoneId'], 'MI_7')

    def test_no_milestone_key_means_no_milestone_written(self):
        args, _ = self._build({'title': 'Crash on save'})
        self.assertNotIn('milestoneId', args)

    def test_nothing_is_reported_when_the_entry_was_already_clean(self):
        _, dropped = self._build({'title': 'Crash on save',
                                  'labels': ['status-parked']})
        self.assertEqual(dropped, [])


class TestStageIssues(unittest.TestCase):
    """The pool read: the repository's own open issues, filtered by `Stage`.

    It read a board column until 12.0.0, which cost the pool two things no
    amount of care could buy back: an issue with no card had no state and could
    not be picked at all, and a board past its item limit could not be read. The
    repository is the source now, so the only thing that can hide an issue is
    the page cap -- and reaching that is an error rather than a short pool.
    """

    def _run(self, pages, stages=('', 'Backlog'), **kwargs):
        calls = []

        def fake(query, **fields):
            calls.append((query, fields))
            return (True, pages[len(calls) - 1], '')

        with mock.patch.object(wf, 'gh_graphql', side_effect=fake):
            ok, issues, err = wf.stage_issues(_cfg(), stages, **kwargs)
        return ok, issues, err, calls

    def test_the_page_size_is_within_githubs_connection_limit(self):
        ok, _, _, calls = self._run([_open_issue_page([])])
        self.assertTrue(ok)
        size = int(re.search(r'issues\(first:(\d+)', calls[0][0]).group(1))
        self.assertLessEqual(size, 100, 'GitHub rejects a page over 100 outright')
        self.assertEqual(size, wf.STAGE_PAGE_SIZE)

    def test_the_page_size_leaves_room_for_the_nested_connections(self):
        """A page of 100 with the pool's nested connections returns
        RESOURCE_LIMITS_EXCEEDED on every node, even on a small repository, and
        `plan-set`, `pick` and `candidates` all stop on it. A page of 50 reads
        the same repository cleanly."""
        self.assertLessEqual(wf.STAGE_PAGE_SIZE, 50)

    def test_the_page_cap_still_reads_two_thousand_issues(self):
        self.assertGreaterEqual(wf.STAGE_PAGE_SIZE * wf.STAGE_MAX_PAGES, 2000)

    RESOURCE_LIMIT = ('[{"type":"RESOURCE_LIMITS_EXCEEDED","message":'
                      '"Resource limits for this query exceeded."}]')

    def _run_with_failures(self, results):
        """`results` is one (ok, data, err) per call, in order."""
        calls = []

        def fake(query, **fields):
            calls.append((query, fields))
            return results[len(calls) - 1]

        with mock.patch.object(wf, 'gh_graphql', side_effect=fake):
            ok, issues, err = wf.stage_issues(_cfg(), ('', 'Backlog'))
        sizes = [int(re.search(r'issues\(first:(\d+)', q).group(1))
                 for q, _ in calls]
        return ok, issues, err, calls, sizes

    def test_a_resource_limit_error_retries_the_same_page_smaller(self):
        results = [(False, None, self.RESOURCE_LIMIT),
                   (True, _open_issue_page([_open_issue(1)]), '')]
        ok, issues, _, calls, sizes = self._run_with_failures(results)
        self.assertTrue(ok)
        self.assertEqual(sizes, [wf.STAGE_PAGE_SIZE, wf.STAGE_PAGE_SIZE // 2])
        self.assertEqual([i['number'] for i in issues], [1])

    def test_the_retry_keeps_the_cursor_and_the_smaller_size(self):
        """Nothing is skipped or read twice, and later pages do not ask for
        the size GitHub just refused."""
        results = [
            (True, _open_issue_page([_open_issue(1)], has_next=True,
                                    cursor='CUR'), ''),
            (False, None, self.RESOURCE_LIMIT),
            (True, _open_issue_page([_open_issue(2)], has_next=True,
                                    cursor='CUR2'), ''),
            (True, _open_issue_page([_open_issue(3)]), ''),
        ]
        ok, issues, _, calls, sizes = self._run_with_failures(results)
        self.assertTrue(ok)
        half = wf.STAGE_PAGE_SIZE // 2
        self.assertEqual(sizes, [wf.STAGE_PAGE_SIZE, wf.STAGE_PAGE_SIZE, half, half])
        self.assertEqual([c[1].get('cursor') for c in calls],
                         [None, "CUR", "CUR", "CUR2"])
        self.assertEqual([i['number'] for i in issues], [1, 2, 3])

    def test_the_retry_stops_halving_at_the_smallest_page_and_then_fails(self):
        results = [(False, None, self.RESOURCE_LIMIT)] * 20
        ok, issues, err, calls, sizes = self._run_with_failures(results)
        self.assertFalse(ok)
        self.assertIsNone(issues)
        self.assertIn('Resource limits', err)
        self.assertEqual(sizes[-1], wf.STAGE_MIN_PAGE_SIZE)
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertEqual(len(calls), len(set(sizes)))

    def test_another_error_is_not_retried(self):
        results = [(False, None, 'HTTP 502 bad gateway')]
        ok, _, err, calls, _ = self._run_with_failures(results)
        self.assertFalse(ok)
        self.assertEqual(len(calls), 1)
        self.assertIn('502', err)

    def test_smaller_pages_count_against_the_cap_by_the_issues_they_asked_for(self):
        """A halved page must not let the run read more than the cap allows,
        and must not cut the cap short either."""
        half = wf.STAGE_PAGE_SIZE // 2
        results = [(False, None, self.RESOURCE_LIMIT)] + [
            (True, _open_issue_page([_open_issue(n)], has_next=True,
                                    cursor='C%d' % n), '')
            for n in range(1, wf.STAGE_MAX_PAGES * 2 + 2)]
        ok, _, err, calls, sizes = self._run_with_failures(results)
        self.assertFalse(ok)
        self.assertIn('more than', err)
        self.assertEqual(sum(sizes[1:]) // 1,
                         wf.STAGE_PAGE_SIZE * wf.STAGE_MAX_PAGES)
        self.assertEqual(set(sizes[1:]), {half})

    def test_only_open_issues_are_asked_for(self):
        """The state filter is the query's, so a closed issue never arrives."""
        _, _, _, calls = self._run([_open_issue_page([])])
        self.assertIn('states:OPEN', calls[0][0])

    def test_a_second_page_is_followed_with_the_cursor(self):
        pages = [_open_issue_page([_open_issue(1)], has_next=True, cursor='CUR'),
                 _open_issue_page([_open_issue(2)])]
        ok, issues, _, calls = self._run(pages)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertIn('after:$cursor', calls[1][0])
        self.assertEqual(calls[1][1]['cursor'], 'CUR')
        self.assertEqual([i['number'] for i in issues], [1, 2])

    def test_the_first_page_declares_no_cursor_variable(self):
        """An unused non-null variable is a GraphQL error, not a no-op."""
        _, _, _, calls = self._run([_open_issue_page([])])
        self.assertNotIn('cursor', calls[0][0])
        self.assertNotIn('cursor', calls[0][1])

    def test_paging_stops_at_the_cap_and_says_so(self):
        """The issues past the cap could be the whole of the pool, so a partial
        read is an unknown pool rather than a short one."""
        pages = [_open_issue_page([_open_issue(n)], has_next=True,
                                  cursor='C%d' % n)
                 for n in range(1, wf.STAGE_MAX_PAGES + 2)]
        ok, _, err, calls = self._run(pages)
        self.assertEqual(len(calls), wf.STAGE_MAX_PAGES)
        self.assertFalse(ok)
        self.assertIn('more than', err)

    def test_only_the_wanted_stages_are_kept_and_blank_counts_as_one(self):
        """`''` in the wanted set is a blank `Stage`, which means the same
        thing as Backlog: nobody has decided anything about this issue yet."""
        pages = [_open_issue_page([
            _open_issue(1),
            _open_issue(2, stage='In Progress'),
            _open_issue(3, assignee='someone'),
            _open_issue(4, stage=None),
            _open_issue(5, stage='Done'),
        ])]
        ok, issues, _, _ = self._run(pages)
        self.assertTrue(ok)
        self.assertEqual([i['number'] for i in issues], [1, 4])
        self.assertEqual([i['stage'] for i in issues], ['Backlog', None])

    def test_an_assigned_issue_is_kept_when_the_caller_asks_for_it(self):
        """`unblock` sweeps assigned issues too: a blocked issue can still
        carry the assignee it had when it was blocked, and skipping it would
        leave it blocked for good."""
        pages = [_open_issue_page([_open_issue(3, stage='Blocked',
                                               assignee='someone')])]
        ok, issues, _, _ = self._run(pages, stages=('Blocked',),
                                     unassigned_only=False)
        self.assertTrue(ok)
        self.assertEqual([i['number'] for i in issues], [3])
        self.assertTrue(issues[0]['assigned'])
        self.assertEqual(issues[0]['assignees'], ['someone'])

    def test_an_extra_selection_rides_in_the_same_query(self):
        """`unblock` asks for the native edges here, so reading every blocked
        issue and reading each one's dependencies is one request."""
        extra = 'blockedBy(first:20){ nodes { number state title } }'
        pages = [_open_issue_page([_open_issue(
            3, stage='Blocked', edges=[{'number': 9, 'state': 'OPEN'}])])]
        ok, issues, _, calls = self._run(pages, stages=('Blocked',),
                                         unassigned_only=False, extra=extra)
        self.assertTrue(ok)
        self.assertIn(extra, calls[0][0])
        self.assertEqual(issues[0]['blockedBy']['nodes'],
                         [{'number': 9, 'state': 'OPEN'}])

    def test_a_failed_query_is_an_error_not_an_empty_pool(self):
        with mock.patch.object(wf, 'gh_graphql', return_value=(False, None, 'boom')):
            ok, issues, err = wf.stage_issues(_cfg(), ('', 'Backlog'))
        self.assertFalse(ok)
        self.assertIsNone(issues)
        self.assertIn('boom', err)

    def test_the_pool_reads_every_open_issue_with_its_tree_facts(self):
        """`assemble_candidates` reads every stage, assigned or not, because
        open blockers and a Feature's stories decide what is pickable (#256)."""
        with mock.patch.object(wf, 'stage_issues',
                               return_value=(True, [], '')) as read:
            wf.assemble_candidates(_cfg())
        self.assertIsNone(read.call_args[0][1])
        self.assertFalse(read.call_args[1]['unassigned_only'])
        self.assertEqual(read.call_args[1]['extra'], wf.POOL_SELECTION)

    def test_a_repository_past_a_thousand_open_issues_is_read_completely(self):
        pages = [_open_issue_page([_open_issue(p * 100 + k + 1) for k in range(100)],
                                  has_next=p < 11, cursor='C%d' % p)
                 for p in range(12)]
        ok, issues, _, calls = self._run(pages, stages=None, unassigned_only=False)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 12)
        self.assertEqual(len(issues), 1200)

    def test_the_tree_facts_are_read_and_a_foreign_parent_is_dropped(self):
        node = _open_issue(5)
        node.update({
            'issueType': {'name': 'User Story'},
            'parent': {'number': 2, 'repository': {'nameWithOwner': 'acme/other'}},
            'subIssues': {'totalCount': 2, 'nodes': [
                {'number': 6, 'state': 'OPEN', 'repository': {'nameWithOwner': 'acme/widgets'}},
                {'number': 7, 'state': 'CLOSED', 'repository': {'nameWithOwner': 'acme/widgets'}}]},
            'closedByPullRequestsReferences': {'nodes': [
                {'number': 40, 'state': 'OPEN'}, {'number': 41, 'state': 'MERGED'}]}})
        ok, issues, _, _ = self._run([_open_issue_page([node])], stages=None,
                                     unassigned_only=False)
        self.assertTrue(ok)
        self.assertEqual(issues[0]['type'], 'User Story')
        self.assertIsNone(issues[0]['parent'])
        self.assertEqual(issues[0]['sub_issues'], {'total': 2, 'open': [6]})
        self.assertEqual(issues[0]['open_prs'], [40])

    def test_the_blocked_read_keeps_assigned_issues_and_asks_for_edges(self):
        with mock.patch.object(wf, 'stage_issues',
                               return_value=(True, [], '')) as read:
            wf.blocked_issues(_cfg())
        self.assertEqual(list(read.call_args[0][1]), ['Blocked'])
        self.assertFalse(read.call_args[1]['unassigned_only'])
        self.assertIn('blockedBy', read.call_args[1]['extra'])


class TestCandidatesCommand(WfCommandTestCase):
    """`wf candidates` reads the pool and claims nothing.

    `bulk-execute` has to see the pool before it can decide which stories
    belong in one pull request, so this command must apply exactly `pick`'s
    filters and sort while performing no writes at all.
    """

    def setUp(self):
        super().setUp()
        self._use_cfg(_cfg())
        # The command reads each candidate's blocked-by edges. A test about
        # edges patches this again with its own; every other test gets none,
        # so it never sends that read to GitHub for the fake repository.
        edges = mock.patch.object(wf, 'issue_edges_map', return_value=({}, set()))
        edges.start()
        self.addCleanup(edges.stop)
        self._refuse_gh()

    def _refuse_gh(self):
        """Fail the test if anything it runs calls `gh`.

        The suite runs offline. A `gh` call here either fails or reaches
        GitHub on a signed-in machine, and the test passes both ways, so only
        this check notices one. `git` still runs, because some seams read the
        local repository.
        """
        real_run = subprocess.run
        gh_calls = []

        def guarded(args, *a, **kw):
            if args and os.path.basename(str(args[0])).lower() in ('gh', 'gh.exe'):
                gh_calls.append(list(args))
                return subprocess.CompletedProcess(args, 1, '', 'gh is refused in this test')
            return real_run(args, *a, **kw)

        patch = mock.patch.object(subprocess, 'run', side_effect=guarded)
        patch.start()
        self.addCleanup(lambda: self.assertEqual(gh_calls, [], 'the test called gh'))
        self.addCleanup(patch.stop)

    def test_the_pool_is_ordered_by_the_org_priority_field(self):
        """The field is the whole order, and the listing carries its value.

        The labels here are the ones that used to decide it, and they now
        decide nothing: `priority-critical` on #4 loses to an `Urgent` field
        value on #2, and #4 -- carrying no field value at all -- sorts last.
        """
        pool = [_candidate(4, labels=('priority-critical',)),
                _candidate(2, labels=('priority-low',))]
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, pool, '')),                 mock.patch.object(wf, 'load_issue_facets',
                                  return_value=_facets(priority={2: 'Urgent'})):
            code, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual([c['number'] for c in payload['candidates']], [2, 4])
        self.assertEqual(payload['candidates'][0]['priority'], 'Urgent')
        self.assertIsNone(payload['candidates'][1]['priority'])
        # #4 has no field value, so nothing ranks it -- and that is reported.
        self.assertEqual(payload['unprioritised_count'], 1)

    def test_pool_is_returned_in_priority_order(self):
        pool = [_candidate(4), _candidate(2)]
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, pool, '')),                 mock.patch.object(wf, 'load_issue_facets',
                                  return_value=_facets(priority={4: 'Low',
                                                                2: 'Urgent'})):
            code, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual([c['number'] for c in payload['candidates']], [2, 4])
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['unprioritised_count'], 0)

    def test_nothing_is_claimed_or_labelled(self):
        """The whole point of the command: a read with no side effects."""
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [_candidate(1)], '')), \
                mock.patch.object(wf, 'acquire_claim') as claim, \
                mock.patch.object(wf, 'apply_in_progress', return_value=(True, 'assigned')) as marker, \
                mock.patch.object(wf, 'set_stages') as stages:
            code, _ = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(code, wf.EXIT_OK)
        claim.assert_not_called()
        marker.assert_not_called()
        stages.assert_not_called()

    def test_dependencies_come_from_the_native_edges(self):
        """The set chooser groups on real linkage, and it needs to know which
        of those dependencies are still open. The body says nothing here on
        purpose: prose naming a blocker is not a dependency."""
        cand = _candidate(1)
        cand['body'] += '\nPart of the epic.\n\nBlocked by #7'
        edges = {1: [{'number': 7, 'state': 'OPEN'},
                     {'number': 8, 'state': 'CLOSED'}]}
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [cand], '')), \
                mock.patch.object(wf, 'issue_edges_map',
                                  return_value=(edges, set())):
            _, payload = _capture(wf.cmd_candidates, _candidates_args())
        entry = payload['candidates'][0]
        self.assertEqual(entry['dependencies'], [7, 8])
        self.assertEqual(entry['dependencies_open'], [7])
        self.assertTrue(entry['blocked'])

    def test_an_issue_with_no_edges_is_not_blocked_whatever_its_body_says(self):
        cand = _candidate(1)
        cand['body'] += '\n## Blocked by\n\n#979\n'
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [cand], '')), \
                mock.patch.object(wf, 'issue_edges_map', return_value=({}, set())):
            _, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(payload['candidates'][0]['dependencies'], [])
        self.assertFalse(payload['candidates'][0]['blocked'])

    def test_work_a_code_agent_cannot_do_is_not_listed(self):
        """`bulk-execute` reads this to decide what goes in one pull request,
        so an issue only a person or a browser agent can finish has no business
        in the answer — whatever stage the issue happens to be in.

        `Ownership` decides it, not the `[Browser]` title and not a label. Both
        are on this issue and neither is read.
        """
        browser = _candidate(1, labels=['browser-agent'])
        browser['title'] = '[Browser] Turn on the API'
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [browser, _candidate(2)], '')), \
                mock.patch.object(wf, 'load_issue_facets',
                                  return_value=_facets(ownership={
                                      1: 'Browser agent', 2: 'Code agent'})), \
                mock.patch.object(wf, 'issue_edges_map', return_value=({}, set())):
            _, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual([c['number'] for c in payload['candidates']], [2])

    def test_an_issue_nobody_owns_is_not_listed(self):
        """Opt-out has one exception and this is it. A backlog issue is
        available unless a field says otherwise -- but `Ownership` unset is not
        a field saying "code agent", it is a question nobody has answered, and
        the picker will not answer it on the org's behalf."""
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [_candidate(1)], '')), \
                mock.patch.object(wf, 'load_issue_facets',
                                  return_value=_facets(ownership={})), \
                mock.patch.object(wf, 'issue_edges_map', return_value=({}, set())):
            code, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(code, wf.EXIT_NO_CANDIDATES)

    def test_the_listing_says_who_owns_each_candidate(self):
        with mock.patch.object(wf, 'assemble_candidates',
                               return_value=(True, [_candidate(1)], '')), \
                mock.patch.object(wf, 'issue_edges_map', return_value=({}, set())):
            _, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(payload['candidates'][0]['scope'], 'code')

    def test_bodies_are_truncated_and_flagged(self):
        cand = _candidate(1)
        cand['body'] = _CLEAR_BODY + 'x' * 900
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, [cand], '')):
            _, payload = _capture(wf.cmd_candidates,
                                  _candidates_args('--body-chars', '10'))
        self.assertEqual(payload['candidates'][0]['body'], _CLEAR_BODY[:10])
        self.assertTrue(payload['candidates'][0]['body_truncated'])

    def test_zero_body_chars_keeps_the_whole_body(self):
        cand = _candidate(1)
        cand['body'] = _CLEAR_BODY + 'x' * 900
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, [cand], '')):
            _, payload = _capture(wf.cmd_candidates,
                                  _candidates_args('--body-chars', '0'))
        self.assertEqual(len(payload['candidates'][0]['body']), len(_CLEAR_BODY) + 900)
        self.assertFalse(payload['candidates'][0]['body_truncated'])

    def test_limit_clips_the_listing_but_total_reports_the_pool(self):
        pool = [_candidate(n) for n in range(1, 6)]
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, pool, '')):
            _, payload = _capture(wf.cmd_candidates, _candidates_args('--limit', '2'))
        self.assertEqual(payload['listed'], 2)
        self.assertEqual(payload['total'], 5)

    def test_empty_pool_emits_no_candidates(self):
        with mock.patch.object(wf, 'assemble_candidates', return_value=(True, [], '')):
            code, payload = _capture(wf.cmd_candidates, _candidates_args())
        self.assertEqual(code, wf.EXIT_NO_CANDIDATES)
        self.assertEqual(payload['status'], 'no-candidates')


# ── atomic claim compare-and-swap (real local git, no network) ───────────────

@unittest.skipUnless(_git_available(), 'git is required for the claim CAS tests')
class TestAtomicClaimCAS(unittest.TestCase):
    """The claim ref is the workflow's exclusive lock. Prove the CAS holds
    against a real bare remote: first writer wins, a rival is detected as a lost
    claim, an unreachable remote is an error (not a phantom lost), and release
    clears both the ref and the local marker."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bare = os.path.join(self.tmp, 'remote.git')
        self.work = os.path.join(self.tmp, 'work')
        self._git(['init', '--bare', self.bare], cwd=self.tmp)
        self._git(['init', self.work], cwd=self.tmp)
        self._configure(self.work)
        # An initial commit, so the checkout has a HEAD like a real one.
        with open(os.path.join(self.work, 'README.md'), 'w'):
            pass
        self._git(['add', '.'], cwd=self.work)
        self._git(['commit', '-m', 'init'], cwd=self.work)
        self._git(['remote', 'add', 'origin', self.bare], cwd=self.work)
        self._prev_cwd = os.getcwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, self._prev_cwd)

    def _git(self, argv, cwd):
        r = subprocess.run(['git'] + argv, cwd=cwd, capture_output=True, text=True)
        if r.returncode != 0:
            self.fail('git %s failed: %s' % (' '.join(argv), r.stderr.strip()))
        return r

    @staticmethod
    def _configure(repo):
        for key, val in (('user.email', 'test@example.com'),
                         ('user.name', 'Test'),
                         ('commit.gpgsign', 'false'),
                         ('init.defaultBranch', 'main')):
            subprocess.run(['git', 'config', key, val], cwd=repo, capture_output=True)

    @staticmethod
    def _ref_exists(target):
        return subprocess.run(
            ['git', 'ls-remote', '--exit-code', 'origin', 'refs/claims/%s' % target],
            capture_output=True, text=True).returncode == 0

    def _marker(self, target):
        # Resolve the marker path the way acquire_claim does, so a symlinked
        # temp dir (e.g. macOS /var → /private/var) doesn't cause a mismatch.
        return wf._claim_marker_path(wf.repo_root(), target)

    def test_first_claim_wins_and_writes_marker(self):
        self.assertEqual(wf.acquire_claim('issue-1'), 'won')
        self.assertTrue(self._ref_exists('issue-1'))
        self.assertTrue(os.path.isfile(self._marker('issue-1')))

    def test_second_distinct_object_is_lost(self):
        self.assertEqual(wf.acquire_claim('issue-1'), 'won')
        # The next attempt builds a different claim object (timestamp/pid/random
        # in the message) and pushes it to the same, already-held ref → a
        # non-fast-forward rejection, which the ls-remote probe resolves to a
        # lost claim rather than an error.
        self.assertEqual(wf.acquire_claim('issue-1'), 'lost')

    def test_release_removes_ref_and_marker(self):
        self.assertEqual(wf.acquire_claim('issue-1'), 'won')
        marker = self._marker('issue-1')
        wf.release_claim('issue-1')
        self.assertFalse(self._ref_exists('issue-1'))
        self.assertFalse(os.path.isfile(marker))

    def _claim_object(self, target, what):
        return subprocess.run(
            ['git', '--git-dir', self.bare, 'log', '-1', '--format=' + what,
             'refs/claims/%s' % target],
            capture_output=True, text=True).stdout.strip()

    def test_claim_commit_is_the_empty_tree_with_no_parent(self):
        """#431: built on HEAD's tree with no parent, a claim push sent the
        whole project. On the empty tree it is two objects, whatever the
        remote has, and an unpushed local commit never rides along."""
        with open(os.path.join(self.work, 'big.txt'), 'w') as fh:
            fh.write('x' * 10000)
        self._git(['add', '.'], cwd=self.work)
        self._git(['commit', '-m', 'unpushed'], cwd=self.work)
        self.assertEqual(wf.acquire_claim('issue-1'), 'won')
        empty = subprocess.run(['git', 'mktree'], cwd=self.work, input='',
                               capture_output=True, text=True).stdout.strip()
        self.assertEqual(self._claim_object('issue-1', '%T'), empty)
        self.assertEqual(self._claim_object('issue-1', '%P'), '')
        self.assertRegex(self._claim_object('issue-1', '%s'),
                         r'^claim issue-1 \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ pid\d+-\d+$')
        objects = subprocess.run(
            ['git', '--git-dir', self.bare, 'rev-list', '--objects', '--all'],
            capture_output=True, text=True).stdout.split()
        self.assertEqual(len([o for o in objects if len(o) >= 40]), 2)

    def test_absent_ref_push_failure_is_error(self):
        """A push that fails while the ref stays absent is an environment error,
        never mistaken for a rival's claim (which would read as a phantom
        all-blocked / empty backlog)."""
        self._git(['remote', 'set-url', 'origin',
                   os.path.join(self.tmp, 'does-not-exist.git')], cwd=self.work)
        with contextlib.redirect_stderr(io.StringIO()):
            outcome = wf.acquire_claim('issue-2')
        self.assertEqual(outcome, 'error')
        self.assertFalse(os.path.isfile(self._marker('issue-2')))


# ── gh-output shape regression guards (I/O-shell consumer paths) ─────────────

class TestShapeRegressionGuards(unittest.TestCase):
    """The two historical `gh`-output-shape bugs, guarded at the I/O-shell paths
    that consume them — complementing the pure-helper tests in
    test_decision_logic.py with the actual shell call sites."""

    def setUp(self):
        _isolate_checkout(self)

    def test_merged_pr_closing_reads_graphql_nodes_shape(self):
        """`closingIssuesReferences` arrives wrapped in `{nodes:[…]}` from GraphQL;
        merged_pr_closing must find the issue and return the PR number."""
        cfg = _cfg()
        data = {'repository': {'pullRequests': {'nodes': [
            {'number': 42,
             'closingIssuesReferences': {'nodes': [{'number': 7}]}},
        ]}}}
        with mock.patch.object(wf, 'gh_graphql', return_value=(True, data, '')):
            self.assertEqual(wf.merged_pr_closing(cfg, 7), 42)
            self.assertIsNone(wf.merged_pr_closing(cfg, 999))

    def test_the_closing_reference_reads_cover_a_large_bulk_pull_request(self):
        """A bulk pull request closes as many stories as a person named, so a
        page of 10 would miss a duplicate or a merged fix past the tenth."""
        with mock.patch.object(wf, 'gh_graphql', return_value=(True, None, '')) as read:
            wf.merged_pr_closing(_cfg(), 7)
        for query in (read.call_args[0][0], wf_review.SIBLING_PR_QUERY):
            self.assertIn('closingIssuesReferences(first:100)', query)

    def test_post_merge_consumes_flat_list_shape(self):
        """`gh pr view --json` returns the references as a *flat list*; the
        historical crash fed that list to `.get('nodes')`. cmd_post_merge must
        settle the linked issue without crashing."""
        cfg = _cfg()

        def fake_run(argv, input_text=None):
            if argv[:3] == ['gh', 'pr', 'view']:
                return 0, json.dumps({
                    'number': 50, 'state': 'MERGED', 'mergedAt': '2026-06-24T00:00:00Z',
                    'baseRefName': 'main',
                    'closingIssuesReferences': [{'number': 5}],
                }), ''
            return _settle_graphql(argv, input_text) or (0, '', '')

        args = wf.build_parser().parse_args(['post-merge', '--pr', '50',
                                             '--no-unblock'])
        with mock.patch.object(wf, 'check_environment', return_value=None), \
                mock.patch.object(wf, 'load_config', return_value=(True, cfg, '')), \
                mock.patch.object(wf, 'set_stages',
                                  lambda cfg, wanted, ids=None, extra=None:
                                  {int(n): (True, 'Stage set to Done') for n in wanted}), \
                mock.patch.object(wf, 'close_finished_ancestors',
                                  return_value=([], [])), \
                mock.patch.object(wf, 'run', side_effect=fake_run):
            code, payload = _capture(args.func, args)
        self.assertEqual(code, wf.EXIT_OK)
        # Everything landed: one line naming what settled.
        self.assertEqual(payload['settled'], [5])

    def test_graphql_args_keep_digit_only_id_as_string(self):
        """A digit-only single-select option id must stay a `-f` string; a real
        Int! arg goes through `-F`. (`-F` coerces all-digit values to ints,
        which GitHub rejects for a String!/ID! variable.)"""
        args = wf._graphql_args('mutation($o:String!,$n:Int!){ x }',
                                {'o': '98236657', 'n': 73})
        o_idx = args.index('o=98236657')
        n_idx = args.index('n=73')
        self.assertEqual(args[o_idx - 1], '-f')
        self.assertEqual(args[n_idx - 1], '-F')


def _settle_graphql(argv, input_text, state='OPEN', close_fails=(), stages=None):
    """Answer post-merge's aliased issue read and its settle mutation (#300).

    Returns a `run` result for either, and None for any other command. Every
    issue reads as `state` with no labels; a close for an issue in
    `close_fails` is refused the way GitHub refuses one alias of a batch.
    `stages` gives an issue a `Stage` value by number.
    """
    if argv[:3] != ['gh', 'api', 'graphql']:
        return None
    if input_text is None:
        query = next((a for a in argv if a.startswith('query=')), '')
        numbers = re.findall(r'i(\d+): issue\(number:\d+\)', query)
        return 0, json.dumps({'data': {'repository': {
            'i%s' % n: {'id': 'I_%s' % n, 'state': state, 'labels': {'nodes': []},
                        'issueFieldValues': {'nodes': (
                            [{'field': {'name': 'Stage'},
                              'name': (stages or {})[int(n)]}]
                            if int(n) in (stages or {}) else [])}}
            for n in numbers}}}), ''
    body = json.loads(input_text)['query']
    data, errors = {}, []
    for n in re.findall(r'c(\d+): closeIssue', body):
        data['m%s' % n] = {'subject': {'id': 'I_%s' % n}}
        if int(n) in close_fails:
            data['c%s' % n] = None
            errors.append({'path': ['c%s' % n], 'message': 'HTTP 502'})
        else:
            data['c%s' % n] = {'issue': {'id': 'I_%s' % n, 'state': 'CLOSED'}}
    return 0, json.dumps({'data': data, 'errors': errors}), ''


class TestPostMergeClosesFinishedContainers(unittest.TestCase):
    """A merge closes the Epic or Feature its last story finished (#240)."""

    def setUp(self):
        _isolate_checkout(self)

    def _post_merge(self, chain, close_fails=False, linked=(5,), stages=None):
        cfg, calls = _cfg(), []
        self.stage_writes, self.mutations = [], []

        def fake_run(argv, input_text=None):
            calls.append(argv)
            if input_text is not None:
                self.mutations.append(input_text)
            if argv[:3] == ['gh', 'pr', 'view']:
                return 0, json.dumps({
                    'number': 50, 'state': 'MERGED', 'mergedAt': '2026-09-10T00:00:00Z',
                    'baseRefName': 'main',
                    'closingIssuesReferences': [{'number': n} for n in linked]}), ''
            return _settle_graphql(argv, input_text,
                                   close_fails=(5,) if close_fails else (),
                                   stages=stages) \
                or (0, '', '')

        def set_stages(cfg, wanted, ids=None, extra=None):
            self.stage_writes.extend(int(n) for n in wanted)
            return {int(n): (True, 'Stage set to Done') for n in wanted}

        args = wf.build_parser().parse_args(['post-merge', '--pr', '50', '--no-unblock'])
        with mock.patch.object(wf, 'check_environment', return_value=None), \
                mock.patch.object(wf, 'load_config', return_value=(True, cfg, '')), \
                mock.patch.object(wf, 'run', side_effect=fake_run), \
                mock.patch.object(wf, 'set_stage',
                                  return_value=(True, 'Stage set to Done')), \
                mock.patch.object(wf, 'set_stages', set_stages), \
                mock.patch.object(wf, 'fetch_parent_chains',
                                  lambda cfg, numbers: {int(n): (True, chain, '')
                                                        for n in numbers}):
            code, payload = _capture(args.func, args)
        closes = [c for c in calls if c[:3] == ['gh', 'issue', 'close']]
        return code, payload, closes

    def test_an_epic_still_marked_area_is_closed_like_any_other(self):
        """Area epics were removed in 19.0.0, so no merge decision reads the
        `Area` stage: an Epic whose every sub-issue is closed is finished,
        whatever its `Stage` says (#391)."""
        legacy = dict(self._node(1, 'Epic', (10, 'OPEN')), stage='Area')
        chain = [self._node(10, 'Feature', (5, 'OPEN')), legacy]
        code, payload, _ = self._post_merge(chain)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual([c['issue'] for c in payload['containers_closed']],
                         [10, 1])

    def test_a_linked_issue_marked_area_is_settled_like_any_other(self):
        code, payload, _ = self._post_merge([], linked=(5, 1), stages={1: 'Area'})
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['settled'], [5, 1])
        self.assertNotIn('skipped_areas', payload)

    @staticmethod
    def _node(number, kind, *children):
        cfg = _cfg()
        return {'number': number, 'type': kind, 'state': 'OPEN',
                'repo': '%s/%s' % (cfg['org'], cfg['repo']),
                'children': [{'number': n, 'state': s} for n, s in children]}

    def test_closing_the_last_story_closes_its_feature_then_its_epic(self):
        # The read still shows #5 open: GitHub may not have caught up with
        # the close this run just made, and the walk must not wait for it.
        chain = [self._node(10, 'Feature', (5, 'OPEN')),
                 self._node(1, 'Epic', (10, 'OPEN'), (20, 'CLOSED'))]
        code, payload, closes = self._post_merge(chain)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual([(c['issue'], c['finished_by'], c['closed'])
                          for c in payload['containers_closed']],
                         [(10, 5, True), (1, 10, True)])
        for number, close in zip(('10', '1'), closes[-2:]):
            self.assertEqual(close[3], number)
            self.assertIn('completed', close)

    def test_a_parent_with_an_open_story_left_stays_open(self):
        chain = [self._node(10, 'Feature', (5, 'OPEN'), (6, 'OPEN'))]
        _, payload, closes = self._post_merge(chain)
        self.assertEqual(payload['containers_closed'], [])
        self.assertNotIn('10', [c[3] for c in closes])

    def test_a_story_whose_close_failed_finishes_nothing(self):
        """An attempted close is not a close: the Feature would otherwise be
        closed over a story that is still open."""
        chain = [self._node(10, 'Feature', (5, 'OPEN'))]
        _, payload, closes = self._post_merge(chain, close_fails=True)
        self.assertEqual(payload['containers_closed'], [])
        self.assertFalse(payload['settled'][0]['closed'])
        self.assertNotIn('10', [c[3] for c in closes])


class TestRunDecoding(unittest.TestCase):
    """`run()` must decode subprocess output as UTF-8 regardless of host locale.

    `gh` emits UTF-8 (issue bodies carry smart quotes, em dashes, emoji). On
    Windows `subprocess(text=True)` defaults to cp1252, whose reader thread
    dies with `UnicodeDecodeError` on the first unmappable byte — leaving
    `stdout=None` and surfacing only a downstream `'NoneType' … strip` error.
    The picker's fast path crashed exactly here on a real run. These guards
    drive the real `run()` (no mocks) to lock the UTF-8 + errors='replace'
    contract.
    """

    def _emit_bytes(self, raw):
        """Run a child that writes `raw` to stdout's byte buffer; return run()'s stdout."""
        code, out, _ = wf.run([
            sys.executable, '-c',
            'import sys; sys.stdout.buffer.write(%r)' % (raw,),
        ])
        self.assertEqual(code, 0)
        return out

    def test_utf8_output_is_decoded_not_mojibaked(self):
        """An em dash (UTF-8 e2 80 94) round-trips as U+2014, not cp1252 mojibake."""
        self.assertEqual(self._emit_bytes('em—dash'.encode('utf-8')), 'em—dash')

    def test_byte_undefined_in_cp1252_does_not_crash(self):
        """A lone 0x8f (undefined in cp1252, the byte that killed the real run)
        degrades to U+FFFD instead of dropping stdout to None."""
        out = self._emit_bytes(b'before\x8fafter')
        self.assertIsInstance(out, str)
        self.assertIn('before', out)
        self.assertIn('after', out)

    def test_gh_json_tolerates_none_stdout(self):
        """Belt-and-suspenders: even if a future seam hands back None stdout,
        gh_json reports a clean parse outcome rather than an AttributeError."""
        with mock.patch.object(wf, 'run', return_value=(0, None, None)):
            ok, parsed, err = wf.gh_json(['anything'])
        self.assertTrue(ok)
        self.assertIsNone(parsed)


# ── org capability resolution ────────────────────────────────────────────────

_ORG_CAPS_RESPONSE = {
    'organization': {
        'issueTypes': {'nodes': [
            {'id': 'IT_bug', 'name': 'Bug', 'isEnabled': True},
            {'id': 'IT_story', 'name': 'User Story', 'isEnabled': True},
            {'id': 'IT_task', 'name': 'Task', 'isEnabled': False},
        ]},
        'issueFields': {'nodes': [
            {'__typename': 'IssueFieldSingleSelect', 'id': 'IFSS_pri',
             'name': 'Priority',
             'options': [{'id': 'o_urgent', 'name': 'Urgent'},
                         {'id': 'o_low', 'name': 'Low'}]},
            {'__typename': 'IssueFieldMultiSelect', 'id': 'IFMS_class',
             'name': 'Classification',
             'options': [{'id': 'o_newfeat', 'name': 'New Feature'}]},
            {'__typename': 'IssueFieldDate', 'id': 'IFD_start',
             'name': 'Due date'},
            {'__typename': 'IssueFieldText', 'id': 'IFT_notes',
             'name': 'Notes'},
        ]},
    },
}


class TestParseOrgCapabilities(unittest.TestCase):
    """Shaping the GraphQL response is pure, so assert it without any I/O."""

    def test_enabled_types_and_typed_fields(self):
        capable, types, fields = wf.parse_org_capabilities(_ORG_CAPS_RESPONSE)
        self.assertTrue(capable)
        # `Task` is disabled: carrying it would only invite a mutation that fails.
        self.assertEqual(types, {'Bug': 'IT_bug', 'User Story': 'IT_story'})
        self.assertEqual(fields['Priority']['data_type'], 'single-select')
        self.assertEqual(fields['Classification']['data_type'], 'multi-select')
        self.assertEqual(fields['Due date']['data_type'], 'date')
        self.assertEqual(fields['Notes']['data_type'], 'text')

    def test_multi_select_option_ids_survive(self):
        """The whole reason this query is GraphQL and not REST."""
        _, _, fields = wf.parse_org_capabilities(_ORG_CAPS_RESPONSE)
        self.assertEqual(fields['Classification']['options'],
                         {'New Feature': 'o_newfeat'})
        self.assertEqual(fields['Priority']['options'],
                         {'Urgent': 'o_urgent', 'Low': 'o_low'})

    def test_user_account_is_not_type_capable(self):
        """A user-owned repo resolves `organization` to null. Valid, not an error."""
        capable, types, fields = wf.parse_org_capabilities({'organization': None})
        self.assertFalse(capable)
        self.assertEqual((types, fields), ({}, {}))


class TestCapabilityCache(unittest.TestCase):
    """The cache must hit, miss, refresh, and never clobber a neighbouring key."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.cfg = _cfg(org='acme')
        self.calls = []

    def _stub_graphql(self, data=None, errors=(), err=''):
        def fake(query, **fields):
            self.calls.append(fields)
            return (data if data is not None else _ORG_CAPS_RESPONSE), list(errors), err
        return fake

    def test_miss_queries_then_writes_the_cache(self):
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub_graphql()):
            ok, caps, err = wf.resolve_org_capabilities(self.cfg, root=self.root)
        self.assertTrue(ok, err)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(caps['cached'])
        with open(wf.capability_cache_path(self.root), encoding='utf-8') as fh:
            on_disk = json.load(fh)
        self.assertEqual(on_disk['type_map'], {'Bug': 'IT_bug', 'User Story': 'IT_story'})

    def test_hit_skips_the_round_trip(self):
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub_graphql()):
            wf.resolve_org_capabilities(self.cfg, root=self.root)
            ok, caps, _ = wf.resolve_org_capabilities(self.cfg, root=self.root)
        self.assertTrue(ok)
        self.assertTrue(caps['cached'])
        self.assertEqual(len(self.calls), 1, 'second call must not re-query')

    def test_refresh_forces_a_requery(self):
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub_graphql()):
            wf.resolve_org_capabilities(self.cfg, root=self.root)
            ok, caps, _ = wf.resolve_org_capabilities(self.cfg, root=self.root, refresh=True)
        self.assertTrue(ok)
        self.assertFalse(caps['cached'])
        self.assertEqual(len(self.calls), 2)

    def test_merge_preserves_unrelated_keys(self):
        """`issue-apply` and `issue-audit` share this file; a refresh must not eat them."""
        wf.merge_capability_cache({'skips_reported': True, 'type_map': {'stale': 'x'}},
                                  root=self.root)
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub_graphql()):
            wf.resolve_org_capabilities(self.cfg, root=self.root, refresh=True)
        with open(wf.capability_cache_path(self.root), encoding='utf-8') as fh:
            on_disk = json.load(fh)
        self.assertTrue(on_disk['skips_reported'], 'unrelated key was clobbered')
        self.assertNotIn('stale', on_disk['type_map'], 'refresh must replace its own keys')

    def test_unreadable_cache_is_ignored_not_fatal(self):
        path = wf.capability_cache_path(self.root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('{not json')
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub_graphql()):
            with contextlib.redirect_stderr(io.StringIO()):
                ok, caps, _ = wf.resolve_org_capabilities(self.cfg, root=self.root)
        self.assertTrue(ok)
        self.assertFalse(caps['cached'])


_EMPTY_ORG_RESPONSE = {
    'organization': {
        'issueTypes': {'nodes': []},
        'issueFields': {'nodes': []},
    },
}


class TestEmptyCapabilityRecord(unittest.TestCase):
    """An org answering with nothing is a failed lookup, not a configuration.

    The FORBIDDEN guard above only catches the denial GitHub bothers to name.
    An under-scoped or expired token can also come back with empty nodes and no
    error at all, and caching that made every later run fall back to labels in
    silence -- the exact failure the denial guard exists to prevent.
    """

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.calls = []

    def _stub(self, response):
        def fake(query, **fields):
            self.calls.append(fields)
            return response, [], ''
        return fake

    def test_empty_org_answer_is_not_cached(self):
        with mock.patch.object(wf, 'gh_graphql_partial',
                               self._stub(_EMPTY_ORG_RESPONSE)):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertTrue(ok)
        self.assertFalse(caps['type_capable'])
        self.assertEqual(caps['owner_kind'], 'organization')
        self.assertFalse(os.path.isfile(wf.capability_cache_path(self.root)),
                         'an empty org answer was written to the cache')

    def test_poisoned_cache_re_queries_and_heals(self):
        """Nobody knows to pass `--refresh` for a failure that reports nothing."""
        wf.merge_capability_cache({'type_capable': False, 'type_map': {},
                                   'field_map': {}}, root=self.root)
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub(_ORG_CAPS_RESPONSE)):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertTrue(ok)
        self.assertFalse(caps['cached'], 'an all-empty record was trusted')
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(caps['type_capable'])
        with open(wf.capability_cache_path(self.root), encoding='utf-8') as fh:
            on_disk = json.load(fh)
        self.assertEqual(on_disk['type_map'],
                         {'Bug': 'IT_bug', 'User Story': 'IT_story'})

    def test_user_owned_empty_is_cached_and_then_trusted(self):
        """A user-owned repo has no issue types by design, so its empty record
        is legitimate and must not cost a round trip on every run."""
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub({'organization': None})):
            wf.resolve_org_capabilities(_cfg(org='someone'), root=self.root)
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='someone'), root=self.root)
        self.assertTrue(ok)
        self.assertTrue(caps['cached'])
        self.assertEqual(len(self.calls), 1, 'a legitimate empty record was re-queried')
        with open(wf.capability_cache_path(self.root), encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['owner_kind'], 'user')

    def test_populated_record_with_no_age_is_re_queried(self):
        """A populated record written before `fetched_at` existed was trusted
        forever, which is how an org that later created `Stage` went on being
        reported as having none. It has no age, so it costs one round trip."""
        wf.merge_capability_cache({'type_capable': True,
                                   'type_map': {'Bug': 'IT_bug'},
                                   'field_map': {}}, root=self.root)
        with mock.patch.object(wf, 'gh_graphql_partial', self._stub(_ORG_CAPS_RESPONSE)):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertTrue(ok)
        self.assertFalse(caps['cached'])
        self.assertEqual(len(self.calls), 1)
        self.assertIsInstance(wf.load_capability_cache(self.root)['fetched_at'], int)


def _stage_field(options=None):
    names = options if options is not None else list(wf_core.STAGE_NAMES.values())
    return {'id': 'IFSS_stage', 'data_type': 'single-select',
            'options': {n: 'o_%d' % i for i, n in enumerate(names)}}


def _complete_field_map():
    single = {'data_type': 'single-select', 'options': {}}
    return {'Priority': dict(single, id='IFSS_pri'),
            'Effort': dict(single, id='IFSS_eff'),
            'Ownership': dict(single, id='IFSS_own'),
            'Stage': _stage_field()}


class TestCapabilityCacheAge(unittest.TestCase):
    """A successful answer is still only true of the org when it was fetched.

    The org's fields change: `Stage` is created after a run has cached the
    field list, a field is deleted, an option is added. A record trusted
    forever reports the org as it was, and preflight then fails a project on a
    field the org has had for days. The file also outlives its run -- a new
    worktree can start with a copy of the main checkout's `.claude/` -- so the
    age has to travel inside the record.
    """

    NOW = 1_800_000_000

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.calls = []

    def _clock(self, now):
        return mock.patch.object(wf, 'time', mock.Mock(time=lambda: now))

    def _record(self, age, field_map):
        wf.merge_capability_cache({'type_capable': True,
                                   'type_map': {'Bug': 'IT_bug'},
                                   'field_map': field_map,
                                   'owner_kind': 'organization',
                                   'fetched_at': self.NOW - age,
                                   'schema': wf.CAPABILITY_CACHE_SCHEMA}, self.root)

    def _resolve(self, response=_ORG_CAPS_RESPONSE, now=None):
        def fake(query, **fields):
            self.calls.append(fields)
            return response, [], ''
        with self._clock(self.NOW if now is None else now), \
                mock.patch.object(wf, 'gh_graphql_partial', fake):
            return wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)

    def test_a_query_stamps_when_it_was_fetched(self):
        self._resolve()
        self.assertEqual(wf.load_capability_cache(self.root)['fetched_at'], self.NOW)

    def test_a_complete_recent_record_costs_no_round_trip(self):
        self._record(wf.CAPABILITY_CACHE_MAX_AGE - 1, _complete_field_map())
        ok, caps, _ = self._resolve()
        self.assertTrue(ok)
        self.assertTrue(caps['cached'])
        self.assertEqual(self.calls, [])

    def test_a_record_past_its_age_is_re_queried(self):
        self._record(wf.CAPABILITY_CACHE_MAX_AGE, _complete_field_map())
        ok, caps, _ = self._resolve()
        self.assertFalse(caps['cached'])
        self.assertEqual(len(self.calls), 1)

    def test_a_record_stamped_in_the_future_is_re_queried(self):
        """A record copied from a machine whose clock runs ahead has no age."""
        self._record(-60, _complete_field_map())
        ok, caps, _ = self._resolve()
        self.assertFalse(caps['cached'])

    def test_a_record_missing_stage_heals_once_the_org_creates_it(self):
        """The reported failure: `Stage` was created after the record was
        written, and preflight kept reporting `stage-absent` from the cache."""
        stale = _complete_field_map()
        del stale['Stage']
        self._record(wf.CAPABILITY_CACHE_GAP_RECHECK, stale)
        now_has_stage = json.loads(json.dumps(_ORG_CAPS_RESPONSE))
        now_has_stage['organization']['issueFields']['nodes'].append(
            {'__typename': 'IssueFieldSingleSelect', 'id': 'IFSS_stage', 'name': 'Stage',
             'options': [{'id': 'o_b', 'name': 'Backlog'}]})
        ok, caps, _ = self._resolve(now_has_stage)
        self.assertFalse(caps['cached'], 'a record lacking Stage was trusted')
        self.assertIn('Stage', caps['field_map'])
        self.assertIn('Stage', wf.load_capability_cache(self.root)['field_map'])

    def test_a_record_missing_a_stage_option_is_re_queried(self):
        fields = _complete_field_map()
        fields['Stage'] = _stage_field(['Backlog', 'In Progress'])
        self._record(wf.CAPABILITY_CACHE_GAP_RECHECK, fields)
        self._resolve()
        self.assertEqual(len(self.calls), 1)

    def test_a_just_written_record_with_a_gap_is_not_re_queried(self):
        """An org that genuinely lacks a field must not pay on every call."""
        stale = _complete_field_map()
        del stale['Stage']
        self._record(wf.CAPABILITY_CACHE_GAP_RECHECK - 1, stale)
        ok, caps, _ = self._resolve()
        self.assertTrue(caps['cached'])
        self.assertEqual(self.calls, [])

    def test_a_renamed_stage_field_is_looked_up_by_its_configured_name(self):
        fields = _complete_field_map()
        fields['Workflow state'] = fields.pop('Stage')
        self.assertEqual(wf._capability_record_gaps(
            {'field_map': fields}, {'field-stage': 'Workflow state'}), [])
        self.assertEqual(wf._capability_record_gaps({'field_map': fields}), ['Stage'])


class TestOrgCapabilitiesCommand(unittest.TestCase):
    """The command's status/exit contract, which is what callers branch on."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        patches = [
            mock.patch.object(wf, 'repo_root', lambda: self.root),
            mock.patch.object(wf, 'load_config', lambda: (True, _cfg(org='acme'), '')),
        ]
        for pa in patches:
            pa.start()
            self.addCleanup(pa.stop)

    def _args(self, *argv):
        return wf.build_parser().parse_args(['org-capabilities', *argv])

    def test_ok_reports_resolved_purpose_keys(self):
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: (_ORG_CAPS_RESPONSE, [], '')):
            code, payload = _capture(wf.cmd_org_capabilities, self._args())
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['status'], 'ok')
        self.assertTrue(payload['type_capable'])
        self.assertEqual(payload['resolved_fields']['field-priority'], 'Priority')
        # Effort is absent from this fixture org, so it is reported, not assumed.
        missing = {m['purpose'] for m in payload['missing_fields']}
        self.assertIn('field-effort', missing)

    def test_user_account_exits_zero(self):
        """Not every repo is org-owned, and that is a configuration, not a fault."""
        self.addCleanup(mock.patch.object(wf, 'org_exists', lambda cfg: False).stop)
        mock.patch.object(wf, 'org_exists', lambda cfg: False).start()
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: ({'organization': None}, [], '')):
            code, payload = _capture(wf.cmd_org_capabilities, self._args())
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['owner_kind'], 'user')
        self.assertFalse(payload['type_capable'])

    def test_empty_org_exits_non_zero(self):
        """An org that resolves but reports nothing is an under-scoped token."""
        empty = {'organization': {'issueTypes': {'nodes': []},
                                  'issueFields': {'nodes': []}}}

        # The capability query comes back empty; the existence probe confirms
        # the org is really there, which is what makes this a failure.
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: (empty, [], '')), \
             mock.patch.object(wf, 'org_exists', lambda cfg: True):
            code, payload = _capture(wf.cmd_org_capabilities, self._args())
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(payload['status'], 'no-capabilities')
        self.assertIn('read:org', payload['reason'])

    def test_query_failure_is_an_environment_error(self):
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: (None, [], 'HTTP 401')):
            code, payload = _capture(wf.cmd_org_capabilities, self._args())
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')


class TestFieldNameOverrides(unittest.TestCase):
    """A project that renamed an org field must keep working."""

    def test_claude_project_section_overrides_the_default(self):
        cfg = wf.parse_claude_project(
            '# P\n\n## Issue Types & Fields\n\n'
            '| Purpose key | Field name |\n| --- | --- |\n'
            '| field-priority | `Urgency` |\n'
            '| field-effort | `Effort` |\n')
        self.assertEqual(cfg['fields']['field-priority'], 'Urgency')
        self.assertEqual(wf.field_name(cfg, 'field-priority'), 'Urgency')
        # An unlisted key still falls through to the default inventory.
        self.assertEqual(wf.field_name(cfg, 'field-origin'), 'Origin')

    def test_a_retired_purpose_key_is_read_and_ignored(self):
        """A project file written before 17.10.0 still lists `field-start` and
        `field-target`. It keeps parsing, and neither key reaches the inventory
        anything iterates, so no pick or preflight looks for either field."""
        cfg = wf.parse_claude_project(
            '# P\n\n## Issue Types & Fields\n\n'
            '| Purpose key | Field name |\n| --- | --- |\n'
            '| field-priority | `Priority` |\n'
            '| field-start | `Kick-off` |\n'
            '| field-target | `Deadline` |\n'
            '\n## Project Board\n\n| Setting | Value |\n| --- | --- |\n'
            '| start-date-field-id | `n/a` |\n')
        self.assertEqual(wf.field_name(cfg, 'field-priority'), 'Priority')
        self.assertNotIn('field-start', wf_core.FIELD_NAME_DEFAULTS)
        self.assertNotIn('field-target', wf_core.FIELD_NAME_DEFAULTS)
        self.assertEqual(set(cfg['board']), {'project_node_id', 'project_title'})
        self.assertIsNone(wf_core.field_purpose_for_name('Kick-off', cfg['fields']))

    def test_absent_section_leaves_every_default_in_place(self):
        cfg = wf.parse_claude_project('# P\n\n## Identity\n\n| org | acme |\n')
        self.assertEqual(cfg['fields'], {})
        self.assertEqual(wf.field_name(cfg, 'field-type'), 'Classification')


class TestTypeCapableTableParsing(unittest.TestCase):
    """`type_capable` is read from the Capability table's own cell, not guessed
    from prose. `templates/ClaudeProject.md` documents the row as `| type-capable
    | `yes` |` and describes it in a sentence that never contains the literal
    phrase "is type-capable" -- a regex keyed on that phrase left every project
    following the template mis-detected as not type-capable, which silently
    emptied the feature/maintenance pool (`select_pool` -> `filter_by_native_type`
    treats a missing type_map as "no native types" and drops every candidate).
    """

    def test_yes_row_is_type_capable(self):
        cfg = wf.parse_claude_project(
            '# P\n\n## Issue Types & Fields\n\n### Capability\n\n'
            '| Setting | Value |\n| --- | --- |\n| type-capable | `yes` |\n\n'
            'The owner is an org with native GitHub issue types enabled.\n')
        self.assertTrue(cfg['type_capable'])

    def test_no_row_is_not_type_capable(self):
        cfg = wf.parse_claude_project(
            '# P\n\n## Issue Types & Fields\n\n### Capability\n\n'
            '| Setting | Value |\n| --- | --- |\n| type-capable | `no` |\n')
        self.assertFalse(cfg['type_capable'])

    def test_absent_section_defaults_to_not_type_capable(self):
        cfg = wf.parse_claude_project('# P\n\n## Identity\n\n| org | acme |\n')
        self.assertFalse(cfg['type_capable'])


class TestDeniedCapability(unittest.TestCase):
    """A refused capability must not read as an absent one.

    GraphQL answers a partly-authorised query with the fields the token may
    read plus a FORBIDDEN error for the rest. Treating that as "this org has no
    issue types" is how a run ends up creating issues with blank metadata and
    reporting success.
    """

    FORBIDDEN = [{'type': 'FORBIDDEN', 'path': ['organization', 'issueTypes'],
                  'message': 'acctname does not have permission to retrieve '
                             'issueType information.'}]
    PARTIAL = {'organization': {
        'issueTypes': None,
        'issueFields': {'nodes': [
            {'__typename': 'IssueFieldSingleSelect', 'id': 'IFSS_pri',
             'name': 'Priority', 'options': [{'id': 'o1', 'name': 'Urgent'}]},
        ]},
    }}

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        for pa in (mock.patch.object(wf, 'repo_root', lambda: self.root),
                   mock.patch.object(wf, 'load_config',
                                     lambda: (True, _cfg(org='acme'), ''))):
            pa.start()
            self.addCleanup(pa.stop)

    def _args(self, *argv):
        return wf.build_parser().parse_args(['org-capabilities', *argv])

    def test_denied_path_is_extracted(self):
        self.assertEqual(wf._denied_paths(self.FORBIDDEN),
                         {'organization', 'issueTypes'})

    def test_not_found_is_a_denial(self):
        """NOT_FOUND is what GitHub answers for an org the token may not see.

        Reading it as an absence is how a real organisation came to be cached
        as a personal account, after which every issue was created with no type
        and no field values and nothing reported it.
        """
        self.assertEqual(wf._denied_paths([{'type': 'NOT_FOUND', 'path': ['organization']}]),
                         {'organization'})

    def test_a_refusal_with_no_path_still_counts(self):
        self.assertEqual(wf._denied_paths([{'type': 'FORBIDDEN'}]), {'organization'})

    def test_an_ordinary_error_is_not_a_denial(self):
        self.assertEqual(wf._denied_paths([{'type': 'INTERNAL', 'path': ['x']}]), set())

    def test_denial_exits_non_zero_even_though_fields_resolved(self):
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: (self.PARTIAL, self.FORBIDDEN, '')):
            code, payload = _capture(wf.cmd_org_capabilities, self._args())
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(payload['status'], 'no-capabilities')
        self.assertIn('issueTypes', payload['denied'])
        self.assertIn('gh auth switch', payload['reason'])

    def test_denial_is_never_cached(self):
        """A cached `type_capable: false` that meant 'not allowed to look'
        would make every later run fall back to labels in silence."""
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: (self.PARTIAL, self.FORBIDDEN, '')):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertTrue(ok)
        self.assertEqual(caps['denied'], ['issueTypes', 'organization'])
        self.assertFalse(os.path.isfile(wf.capability_cache_path(self.root)),
                         'a denied capability was written to the cache')

    def test_an_org_read_as_a_user_is_not_cached(self):
        """An unreadable org answers with `organization: null` and an error.

        Caching that as a personal account is what silently switched a whole
        org onto the label-only path: no type, no field values, no complaint.
        """
        answer = ({'organization': None},
                  [{'type': 'NOT_FOUND', 'path': ['organization']}], '')
        with mock.patch.object(wf, 'gh_graphql_partial', lambda q, **f: answer):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertTrue(ok)
        self.assertEqual(caps['denied'], ['organization'])
        self.assertFalse(os.path.isfile(wf.capability_cache_path(self.root)),
                         'an unreadable org was cached as a user account')

    def test_an_empty_answer_carrying_any_error_is_not_cached(self):
        answer = ({'organization': None}, [{'type': 'INTERNAL'}], '')
        with mock.patch.object(wf, 'gh_graphql_partial', lambda q, **f: answer):
            wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertFalse(os.path.isfile(wf.capability_cache_path(self.root)))

    def test_a_genuine_user_account_is_cached_with_the_schema(self):
        answer = ({'organization': None}, [], '')
        with mock.patch.object(wf, 'gh_graphql_partial', lambda q, **f: answer):
            wf.resolve_org_capabilities(_cfg(org='someone'), root=self.root)
        cached = wf.load_capability_cache(self.root)
        self.assertEqual(cached['owner_kind'], 'user')
        self.assertEqual(cached['schema'], wf.CAPABILITY_CACHE_SCHEMA)

    def test_an_empty_record_from_an_older_schema_is_re_queried(self):
        """A cache poisoned before the fix heals itself, without `--refresh`."""
        wf.merge_capability_cache({'type_capable': False, 'type_map': {},
                                   'field_map': {}, 'owner_kind': 'user'},
                                  self.root)
        self.assertFalse(wf._capability_record_is_usable(
            wf.load_capability_cache(self.root)))
        calls = []

        def _answer(q, **f):
            calls.append(f)
            return ({'organization': {'issueTypes': {'nodes': [
                {'id': 'IT_1', 'name': 'Bug', 'isEnabled': True}]},
                'issueFields': {'nodes': []}}}, [], '')

        with mock.patch.object(wf, 'gh_graphql_partial', _answer):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='acme'), root=self.root)
        self.assertEqual(len(calls), 1, 'the poisoned record was trusted')
        self.assertTrue(caps['type_capable'])
        self.assertEqual(wf.load_capability_cache(self.root)['schema'],
                         wf.CAPABILITY_CACHE_SCHEMA)

    def test_a_current_schema_user_record_costs_no_round_trip(self):
        wf.merge_capability_cache({'type_capable': False, 'type_map': {},
                                   'field_map': {}, 'owner_kind': 'user',
                                   'fetched_at': int(time.time()),
                                   'schema': wf.CAPABILITY_CACHE_SCHEMA}, self.root)

        def _boom(q, **f):
            raise AssertionError('a valid cached record was re-queried')

        with mock.patch.object(wf, 'gh_graphql_partial', _boom):
            ok, caps, _ = wf.resolve_org_capabilities(_cfg(org='someone'), root=self.root)
        self.assertTrue(ok)
        self.assertTrue(caps['cached'])

    def test_unparseable_response_is_an_error(self):
        with mock.patch.object(wf, 'gh_graphql_partial',
                               lambda q, **f: (None, [], 'HTTP 502')):
            code, payload = _capture(wf.cmd_org_capabilities, self._args())
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')


class TestGraphqlPartial(unittest.TestCase):
    """`gh` exits non-zero on a partial response; the body still matters."""

    def test_data_survives_a_non_zero_exit(self):
        body = json.dumps({'data': {'organization': {'issueFields': {'nodes': []}}},
                           'errors': [{'type': 'FORBIDDEN', 'path': ['organization',
                                                                     'issueTypes']}]})
        with mock.patch.object(wf, 'run', lambda a, input_text=None: (1, body, 'forbidden')):
            data, errors, err = wf.gh_graphql_partial('query{}', login='acme')
        self.assertIsNotNone(data)
        self.assertEqual(len(errors), 1)
        self.assertEqual(err, 'forbidden')

    def test_empty_body_is_reported_as_an_error(self):
        with mock.patch.object(wf, 'run', lambda a, input_text=None: (1, '', 'boom')):
            data, errors, err = wf.gh_graphql_partial('query{}', login='acme')
        self.assertIsNone(data)
        self.assertEqual(err, 'boom')


# ── issue-apply ──────────────────────────────────────────────────────────────
# The command writes, so the transport is recorded rather than sent. The fake
# below is a small GitHub: it applies each mutation to an in-memory store and
# serves `read_issue` from the same store, so a test can assert both what was
# sent *and* that reading it back agrees — which is the property the command's
# verification step exists to enforce.

_APPLY_CAPS = {
    'type_capable': True,
    'type_map': {'User Story': 'IT_story', 'Epic': 'IT_epic'},
    'field_map': {
        'Priority': {'id': 'F_pri', 'data_type': 'single-select',
                     'options': {'High': 'o_hi', 'Medium': 'o_med'}},
        'Effort': {'id': 'F_eff', 'data_type': 'single-select',
                   'options': {'Medium': 'o_effmed'}},
        'Classification': {'id': 'F_cls', 'data_type': 'multi-select',
                           'options': {'New Feature': 'o_nf'}},
        'Ownership': {'id': 'F_own', 'data_type': 'single-select',
                      'options': {'Code agent': 'o_code',
                                  'Browser agent': 'o_browser',
                                  'Human': 'o_human'}},
        # `Classification` and `Origin` are the optional pair: an org may
        # define them or not, and a spec may fill them or not. The three the
        # picker reads -- Priority, Effort, Ownership -- are above, and an org
        # missing one of those cannot have an issue filed against it at all.
        'Origin': {'id': 'F_org', 'data_type': 'single-select',
                   'options': {'Development': 'o_dev'}},
        # Where an issue's state lives. Every transition writes it, so an org
        # that does not define it is a `preflight` failure rather than a
        # degraded run -- which is why it is part of the baseline here.
        'Stage': _STAGE_META,
    },
    'denied': [], 'errors': [], 'cached': False,
}


class _FakeHub(object):
    """An in-memory GitHub for the requests `issue-apply` sends.

    It applies each mutation to a store and serves every read from the same
    store, so a test can assert both what was sent *and* that reading it back
    agrees — which is the property the command's verification exists to
    enforce. It also counts requests, because the round-trip budget for an epic
    tree is itself a requirement.
    """

    def __init__(self, issues=(), labels=None, swallow_fields=False,
                 fail_create=(), fail_link=False, closed_edges=(),
                 stages=None, type_map=None):
        # Blocker numbers this hub reports as CLOSED on the batched edge read.
        # Everything else reads OPEN, which is what a freshly written edge is.
        self.closed_edges = set(closed_edges)
        # Each issue's `Stage` before the run. An issue absent here carries no
        # value at all, which is what a created issue looks like.
        self.stages = {int(n): s for n, s in (stages or {}).items()}
        # Every `setIssueFieldValue` this hub served against the `Stage` field,
        # as (issue number, option name) in the order they were sent.
        self.stage_writes = []
        self.issues = {i['number']: i for i in issues}
        self.next_number = max(self.issues, default=100) + 1
        self.labels = dict(labels if labels is not None
                           else {'priority-high': 'L_hi', 'priority-medium': 'L_med'})
        self.queries = []      # read round trips
        self.mutations = []    # write round trips
        self.sent = []         # (mutation name, variables) per alias, in order
        # `swallow_fields` models the failure verification is for: a mutation
        # GitHub accepts that changes nothing.
        self.swallow_fields = swallow_fields
        self.fail_create = set(fail_create)
        self.fail_link = fail_link
        # The caps a test runs with decide which type ids exist, so the hub
        # has to read a created issue's type back under the same map.
        self.type_names = {v: k for k, v
                           in (type_map or _APPLY_CAPS['type_map']).items()}
        self.field_names = {m['id']: (n, m) for n, m
                            in _APPLY_CAPS['field_map'].items()}

    # -- reads --
    def _readback(self, issue):
        nodes = []
        for name, value in issue['fields'].items():
            if isinstance(value, list):
                nodes.append({'field': {'name': name},
                              'options': [{'name': v} for v in value]})
            else:
                nodes.append({'field': {'name': name}, 'name': value})
        return {
            'id': issue['id'], 'number': issue['number'],
            'title': issue['title'], 'body': issue['body'],
            'issueType': {'name': issue['type']} if issue['type'] else None,
            'parent': ({'number': issue['parent'],
                        'issueType': ({'name': issue['parent_type']}
                                      if issue.get('parent_type') else None)}
                       if issue['parent'] else None),
            'blockedBy': {'nodes': [{'number': n} for n in issue['blocked_by']]},
            'labels': {'nodes': [{'name': n} for n in issue['labels']]},
            'issueFieldValues': {'nodes': nodes},
        }

    def gh_graphql(self, query, **fields):
        self.queries.append(query)
        if 'labels(first:100)' in query:
            repository = {'id': 'R_1',
                          'labels': {'nodes': [{'id': i, 'name': n}
                                               for n, i in self.labels.items()]}}
            for alias, number in re.findall(r'(n\d+): issue\(number:(\d+)\)', query):
                issue = self.issues.get(int(number))
                repository[alias] = self._readback(issue) if issue else None
            return True, {'repository': repository}, ''
        if re.search(r'n\d+: issue\(number:\d+\)\{ id number \}', query):
            # `resolve_issue_ids` — the ids of blockers an entry dropped, which
            # were never in the spec's own prerequisite lookup.
            repository = {}
            for alias, number in re.findall(r'(n\d+): issue\(number:(\d+)\)',
                                            query):
                issue = self.issues.get(int(number))
                repository[alias] = ({'id': issue['id'],
                                      'number': issue['number']}
                                     if issue else None)
            return True, {'repository': repository}, ''
        if re.search(r'blockedBy\(first:\d+\)', query) and ': issue(number:' in query:
            repository = {}
            for alias, number in re.findall(
                    r'(e\d+): issue\(number:(\d+)\)', query):
                issue = self.issues.get(int(number))
                repository[alias] = {'blockedBy': {'nodes': [
                    {'number': n, 'title': 'blocker %d' % n,
                     'state': 'CLOSED' if n in self.closed_edges else 'OPEN'}
                    for n in issue['blocked_by']]}} if issue else None
            return True, {'repository': repository}, ''
        if re.search(r'f\d+: issue\(number:\d+\)', query):
            # `fetch_issue_facets` — the stage each issue is in before the run,
            # which is how the lifecycle phase knows a stage it may not write.
            repository = {}
            for alias, number in re.findall(r'(f\d+): issue\(number:(\d+)\)',
                                            query):
                issue = self.issues.get(int(number))
                if not issue:
                    repository[alias] = None
                    continue
                stage = self.stages.get(int(number))
                repository[alias] = {
                    'number': issue['number'],
                    'issueType': ({'name': issue['type']} if issue['type']
                                  else None),
                    'issueFieldValues': {'nodes': (
                        [{'field': {'name': 'Stage'}, 'name': stage}]
                        if stage else [])}}
            return True, {'repository': repository}, ''
        if 'issue(number:$number)' in query:
            issue = self.issues.get(int(fields['number']))
            return True, {'repository': {'issue': self._readback(issue)
                                         if issue else None}}, ''
        raise AssertionError('unexpected query: %s' % query)

    def read_issue(self, cfg, number, repo=None):
        ok, data, err = self.gh_graphql(wf.ISSUE_READBACK_QUERY, owner='o',
                                        repo='r', number=number)
        issue = ((data or {}).get('repository') or {}).get('issue')
        if not issue:
            return False, None, 'issue #%s not found' % number
        return True, issue, ''

    # -- writes --
    def _by_id(self, node_id):
        for issue in self.issues.values():
            if issue['id'] == node_id:
                return issue
        return None

    def _apply_fields(self, issue, inputs):
        if self.swallow_fields:
            return
        for spec in inputs:
            name, meta = self.field_names[spec['fieldId']]
            back = {v: k for k, v in (meta.get('options') or {}).items()}
            if 'multiSelectOptionIds' in spec:
                issue['fields'][name] = sorted(back[o] for o
                                               in spec['multiSelectOptionIds'])
            elif 'singleSelectOptionId' in spec:
                issue['fields'][name] = back[spec['singleSelectOptionId']]
            else:
                issue['fields'][name] = list(spec.values())[1]

    def _create(self, arg):
        number = self.next_number
        self.next_number += 1
        issue = {'id': 'I_%d' % number, 'number': number,
                 'title': arg.get('title'), 'body': arg.get('body') or '',
                 'type': self.type_names.get(arg.get('issueTypeId')),
                 'fields': {}, 'parent': None, 'blocked_by': [],
                 'labels': sorted(n for n, i in self.labels.items()
                                  if i in (arg.get('labelIds') or []))}
        self.issues[number] = issue
        self._apply_fields(issue, arg.get('issueFields') or [])
        if arg.get('parentIssueId'):
            parent = self._by_id(arg['parentIssueId'])
            issue['parent'] = parent['number'] if parent else None
        return issue

    def graphql_json(self, query, variables):
        self.mutations.append(query)
        data, errors = {}, []

        if 'createIssue' in query:
            for alias in sorted(variables, key=lambda a: int(a[1:])):
                arg = variables[alias]
                self.sent.append(('createIssue', arg))
                if arg.get('title') in self.fail_create:
                    data[alias] = None
                    errors.append({'path': [alias], 'message': 'nope'})
                    continue
                data[alias] = {'issue': self._readback(self._create(arg))}
            return 0, json.dumps({'data': data, 'errors': errors}), ''

        staged = re.findall(r'(s\d+): setIssueFieldValue', query)
        if staged:
            # The one aliased `Stage` write the lifecycle phase sends for the
            # whole spec. Recorded per issue, so a test can assert which option
            # was written and which issue it was written for.
            for alias in staged:
                number = int(alias[1:])
                issue = self._by_id(variables['%s_i' % alias])
                spec = variables['%s_f' % alias][0]
                name = _STAGE_BY_ID[spec['singleSelectOptionId']]
                self.sent.append(('setStage', (issue['number'], name)))
                self.stage_writes.append((issue['number'], name))
                self.stages[number] = name
                data[alias] = {'issue': {'id': issue['id']}}
            return 0, json.dumps({'data': data, 'errors': errors}), ''

        aliased = re.findall(r'(b\d+): (addBlockedBy|removeBlockedBy|updateIssue)',
                             query)
        if aliased:
            for alias, kind in aliased:
                if self.fail_link:
                    data[alias] = None
                    errors.append({'path': [alias], 'message': 'nope'})
                    continue
                issue = self._by_id(variables['%s_i' % alias])
                if kind in ('addBlockedBy', 'removeBlockedBy'):
                    blocker = self._by_id(variables['%s_b' % alias])
                    self.sent.append((kind, blocker['number']))
                    if kind == 'addBlockedBy':
                        issue['blocked_by'].append(blocker['number'])
                    else:
                        issue['blocked_by'] = [n for n in issue['blocked_by']
                                               if n != blocker['number']]
                    data[alias] = {'issue': {
                        'id': issue['id'],
                        'blockedBy': {'nodes': [{'number': n}
                                                for n in issue['blocked_by']]}}}
                else:
                    self.sent.append(('updateIssue', issue['number']))
                    issue['body'] = variables['%s_t' % alias]
                    data[alias] = {'issue': {'id': issue['id'],
                                             'body': issue['body']}}
            return 0, json.dumps({'data': data, 'errors': errors}), ''

        # Single-issue update mutations, which stay unbatched.
        def ok(payload):
            return 0, json.dumps({'data': payload}), ''

        if 'updateIssueIssueType' in query:
            issue = self._by_id(variables['i'])
            self.sent.append(('updateIssueIssueType', variables))
            issue['type'] = self.type_names.get(variables['t'])
            return ok({'updateIssueIssueType': {'issue': {'id': issue['id']}}})

        if 'setIssueFieldValue' in query:
            issue = self._by_id(variables['i'])
            self.sent.append(('setIssueFieldValue', variables))
            self._apply_fields(issue, variables['f'])
            return ok({'setIssueFieldValue': {'issue': {'id': issue['id']}}})

        if 'addSubIssue' in query:
            parent, child = self._by_id(variables['p']), self._by_id(variables['c'])
            self.sent.append(('addSubIssue', variables))
            child['parent'] = parent['number']
            return ok({'addSubIssue': {'issue': {'id': parent['id']}}})

        raise AssertionError('unexpected mutation: %s' % query)

    def edit_labels(self, cmd):
        """Apply the label flags of a `gh issue edit` to the store, so the
        read-back after an update holds the labels the command asked for."""
        if list(cmd[:3]) != ['gh', 'issue', 'edit']:
            return
        issue = self.issues.get(int(cmd[3]))
        if not issue:
            return
        for flag, value in zip(cmd[4:], cmd[5:]):
            if flag == '--add-label' and value not in issue['labels']:
                issue['labels'].append(value)
            elif flag == '--remove-label' and value in issue['labels']:
                issue['labels'].remove(value)

    def names_sent(self):
        return [name for name, _ in self.sent]

    def round_trips(self):
        return len(self.queries) + len(self.mutations)


def _existing(number, **over):
    # Titled as `_ApplyCase._full` titles its entry, so an update that says
    # nothing new about the title writes none (#242).
    issue = {'id': 'I_%d' % number, 'number': number, 'title': 'A story',
             'body': '', 'type': None, 'fields': {}, 'parent': None,
             'blocked_by': [], 'labels': []}
    issue.update(over)
    return issue


class TestSetIssueFieldsMutation(unittest.TestCase):
    """The mutation text itself, which every other apply test stubs out.

    `issue-apply`'s tests mock `_graphql_json`, so they assert what the caller
    intended to send and never look at the query. That is how a malformed
    declaration reached users: GitHub rejected every field write with
    "Nullability mismatch on variable $f", the value being sent was fine, and
    no test could see the query that was wrong.
    """

    def _capture(self, *args):
        sent = {}

        def fake(query, variables):
            sent['query'] = query
            sent['variables'] = variables
            return 0, json.dumps({'data': {'setIssueFieldValue':
                                           {'issue': {'id': 'I_1'}}}}), ''

        with mock.patch.object(wf, '_graphql_json', fake):
            ok, node, err = wf.set_issue_fields(*args)
        self.assertTrue(ok, err)
        return sent

    def test_the_list_variable_is_declared_non_null(self):
        """`issueFields` is `[IssueFieldCreateOrUpdateInput!]!` on the input
        object, and GraphQL refuses a nullable variable in a non-null position
        however good the value is."""
        sent = self._capture('I_1', [{'fieldId': 'F_1', 'textValue': 'x'}])
        self.assertIn('$f:[IssueFieldCreateOrUpdateInput!]!', sent['query'])

    def test_every_declared_list_variable_is_non_null(self):
        """The same mismatch in any future list argument fails the same way."""
        sent = self._capture('I_1', [{'fieldId': 'F_1', 'textValue': 'x'}])
        decls = re.search(r'mutation\((.*?)\)\{', sent['query']).group(1)
        for decl in decls.split(','):
            if '[' in decl:
                self.assertTrue(decl.rstrip().endswith(']!'),
                                'nullable list variable: %s' % decl)

    def test_the_inputs_are_passed_through_unchanged(self):
        inputs = [{'fieldId': 'F_1', 'singleSelectOptionId': 'O_1'},
                  {'fieldId': 'F_2', 'multiSelectOptionIds': ['O_2', 'O_3']}]
        sent = self._capture('I_9', inputs)
        self.assertEqual(sent['variables'], {'i': 'I_9', 'f': inputs})


class _ApplyCase(unittest.TestCase):
    """Shared plumbing: a spec file on disk and a run against the fake hub."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _spec_file(self, entries):
        path = os.path.join(self.dir, 'spec.json')
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'issues': entries}, fh)
        return path

    def _run(self, entries, hub, extra_argv=(), calls=None, caps=None, cfg=None):
        path = self._spec_file(entries)
        args = wf.build_parser().parse_args(['issue-apply', path, *extra_argv])
        stderr = io.StringIO()
        cfg = cfg or _cfg()

        def fake_run(cmd, input_text=None):
            if calls is not None:
                calls.append(list(cmd))
            hub.edit_labels(cmd)
            return 0, '', ''

        with mock.patch.object(wf, 'load_config', lambda: (True, cfg, '')), \
                mock.patch.object(wf, 'resolve_org_capabilities',
                                  lambda cfg, refresh=False, root=None:
                                  (True, caps or _APPLY_CAPS, '')), \
                mock.patch.object(wf, 'gh_graphql', hub.gh_graphql), \
                mock.patch.object(wf, '_graphql_json', hub.graphql_json), \
                mock.patch.object(wf, 'run', fake_run), \
                contextlib.redirect_stderr(stderr):
            code, payload = _capture(wf.cmd_issue_apply, args)
        with open(path, encoding='utf-8') as fh:
            written = json.load(fh)
        return code, payload, stderr.getvalue(), written

    def _full(self, **over):
        entry = {'key': 'a', 'title': 'A story', 'kind': 'story',
                 'fields': {'field-priority': 'High', 'field-effort': 'Medium',
                            'field-ownership': 'Code agent'}}
        entry.update(over)
        return entry


_AREA_CAPS = dict(_APPLY_CAPS, type_map=dict(_APPLY_CAPS['type_map'],
                                             Feature='IT_feat'))
_FULL_FIELDS = {'Priority': 'High', 'Effort': 'Medium', 'Ownership': 'Code agent',
                'Classification': ['New Feature']}


class TestIssueApplyAreas(_ApplyCase):
    """What is left of area epics in a spec: nothing (#391)."""

    def test_a_create_in_a_repository_with_no_areas_table_is_noted(self):
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_OK)
        number = payload['applied'][0]['number']
        self.assertEqual(payload['notes'],
                         ['#%d was filed with no area label: ClaudeProject.md '
                          'has no Areas table' % number])

    def test_the_retired_area_state_is_refused_before_any_write(self):
        """`"state": "area"` filed an area epic until 19.0.0. It is refused
        with what to write in its place, on an Epic and on anything else."""
        for entry in ({'key': 'r', 'title': 'Reading', 'type': 'Epic',
                       'state': 'area', 'body': 'What reading covers.'},
                      self._full(state='area')):
            hub = _FakeHub()
            code, payload, _, _ = self._run([entry], hub)
            self.assertEqual(code, wf.EXIT_SPEC, payload)
            self.assertIn('no longer a state', ' '.join(payload['errors']))
            self.assertIn('`area`', ' '.join(payload['errors']))
            self.assertEqual(hub.mutations, [])
            self.assertEqual(hub.stage_writes, [])


_AREA_TABLE = [{'name': 'Library', 'description': 'Books and shelves'},
               {'name': 'Listening', 'description': 'Playback and voices'}]
_AREA_LABELS = {'priority-high': 'L_hi', 'area: Library': 'L_lib',
                'area: Listening': 'L_lis'}


class TestIssueApplyAreaLabel(_ApplyCase):
    """The `area` key: exactly 1 `area: {name}` label on the issue (#388)."""

    def _apply(self, entries, hub, **kwargs):
        return self._run(entries, hub, cfg=_cfg(areas=_AREA_TABLE), **kwargs)

    def test_a_create_carries_the_area_label_and_no_other(self):
        hub = _FakeHub(labels=_AREA_LABELS)
        code, payload, _, _ = self._apply([self._full(area='Library')], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        result = payload['applied'][0]
        self.assertEqual(result['area'], 'Library')
        self.assertEqual(hub.sent[0][1]['labelIds'], ['L_lib'])
        self.assertEqual(hub.issues[result['number']]['labels'], ['area: Library'])

    def test_a_name_in_another_case_writes_the_rows_label(self):
        hub = _FakeHub(labels=_AREA_LABELS)
        code, payload, _, _ = self._apply([self._full(area='library ')], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.sent[0][1]['labelIds'], ['L_lib'])

    def test_a_label_that_differs_only_in_case_is_found(self):
        hub = _FakeHub(labels={'Area: library': 'L_lib'})
        code, payload, _, _ = self._apply([self._full(area='Library')], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.sent[0][1]['labelIds'], ['L_lib'])

    def test_an_update_to_another_area_leaves_exactly_one(self):
        hub = _FakeHub([_existing(42, type='User Story', fields=dict(_FULL_FIELDS),
                                  labels=['bug', 'area: Listening'])],
                       labels=_AREA_LABELS)
        calls = []
        code, payload, _, _ = self._apply([{'number': 42, 'area': 'Library'}],
                                          hub, calls=calls)
        self.assertEqual(code, wf.EXIT_OK, payload)
        edits = [c for c in calls if '--add-label' in c or '--remove-label' in c]
        self.assertEqual(edits, [['gh', 'issue', 'edit', '42', '--repo',
                                  'acme/widgets', '--add-label', 'area: Library',
                                  '--remove-label', 'area: Listening']])
        self.assertEqual(payload['applied'][0]['changed'], ['area'])
        self.assertEqual(wf_core.area_labels_on(hub.issues[42]['labels']),
                         ['area: Library'])

    def test_an_update_naming_the_area_it_has_writes_nothing(self):
        hub = _FakeHub([_existing(42, type='User Story', fields=dict(_FULL_FIELDS),
                                  labels=['area: Library'])],
                       labels=_AREA_LABELS, stages={42: 'Backlog'})
        calls = []
        code, payload, _, _ = self._apply([{'number': 42, 'area': 'Library'}],
                                          hub, calls=calls)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(payload['applied'][0]['changed'], [])
        self.assertEqual(calls, [])
        self.assertEqual(hub.issues[42]['labels'], ['area: Library'])

    def test_an_update_that_does_not_land_is_a_mismatch(self):
        """`gh` answers 0 and the old label is still there: exit 23, named."""
        hub = _FakeHub([_existing(42, type='User Story', fields=dict(_FULL_FIELDS),
                                  labels=['area: Listening'])],
                       labels=_AREA_LABELS)
        hub.edit_labels = lambda cmd: None
        code, payload, _, _ = self._apply([{'number': 42, 'area': 'Library'}], hub)
        self.assertEqual(code, wf.EXIT_VERIFY)
        self.assertEqual(payload['mismatches'],
                         ["#42: area label is 'area: Listening', expected only "
                          "'area: Library'"])

    def test_a_bug_with_no_parent_and_one_area_label_is_filed(self):
        """An issue needs no parent: its area is the label (#391). Against an
        org with `Feature` and `Bug` enabled, where a parent rule would run."""
        types = dict(_APPLY_CAPS['type_map'], Feature='IT_feat', Bug='IT_bug')
        caps = dict(_APPLY_CAPS, type_map=types)
        hub = _FakeHub(labels=_AREA_LABELS, type_map=types)
        entry = self._full(kind='bug', title='A bug', area='Library')
        # The fake org's `Classification` has no `Bug Fix` option to default to.
        entry['fields']['field-type'] = ['New Feature']
        code, payload, _, _ = self._apply([entry], hub, caps=caps)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertNotIn('notes', payload)
        filed = hub.issues[payload['applied'][0]['number']]
        self.assertEqual(filed['type'], 'Bug')
        self.assertIsNone(filed.get('parent'))
        self.assertEqual(filed['labels'], ['area: Library'])

    def test_a_story_with_no_parent_and_one_area_label_is_filed(self):
        types = dict(_APPLY_CAPS['type_map'], Feature='IT_feat')
        hub = _FakeHub(labels=_AREA_LABELS, type_map=types)
        code, payload, _, _ = self._apply(
            [self._full(area='Library')], hub,
            caps=dict(_APPLY_CAPS, type_map=types))
        self.assertEqual(code, wf.EXIT_OK, payload)
        filed = hub.issues[payload['applied'][0]['number']]
        self.assertIsNone(filed.get('parent'))
        self.assertEqual(filed['labels'], ['area: Library'])

    def test_a_create_with_no_area_is_refused_before_any_write(self):
        hub = _FakeHub(labels=_AREA_LABELS)
        code, payload, _, _ = self._apply([self._full()], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn('missing `area`', payload['errors'][0])
        self.assertEqual((hub.queries, hub.mutations), ([], []))

    def test_an_area_label_the_repository_lacks_is_refused(self):
        hub = _FakeHub()
        code, payload, _, _ = self._apply([self._full(area='Library')], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertEqual(payload['labels'], ['area: Library'])
        self.assertIn('wf labels-ensure', payload['reason'])
        self.assertEqual(hub.mutations, [])

    def test_a_dry_run_names_the_area(self):
        hub = _FakeHub(labels=_AREA_LABELS)
        code, payload, _, _ = self._apply([self._full(area='Library')], hub,
                                          extra_argv=['--dry-run'])
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(payload['would_apply'][0]['area'], 'Library')
        self.assertEqual(hub.mutations, [])

    def test_no_table_behaves_as_before(self):
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertIsNone(payload['applied'][0]['area'])
        self.assertNotIn('labelIds', hub.sent[0][1])

    def test_an_area_with_no_table_is_refused(self):
        hub = _FakeHub(labels=_AREA_LABELS)
        code, payload, _, _ = self._run([self._full(area='Library')], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn('no Areas table', payload['errors'][0])
        self.assertEqual(hub.mutations, [])


class TestSpecContextLabels(unittest.TestCase):
    """`resolve_spec_context` reads every label, however many pages."""

    def test_a_label_on_the_second_page_is_found(self):
        pages = [
            {'repository': {'id': 'R_1', 'labels': {
                'pageInfo': {'hasNextPage': True, 'endCursor': 'c1'},
                'nodes': [{'id': 'L_1', 'name': 'bug'}]}}},
            {'repository': {'labels': {
                'pageInfo': {'hasNextPage': False, 'endCursor': None},
                'nodes': [{'id': 'L_lib', 'name': 'area: Library'}]}}},
        ]
        seen = []

        def fake(query, **fields):
            seen.append(fields.get('cursor'))
            return True, pages[len(seen) - 1], ''

        with mock.patch.object(wf, 'gh_graphql', fake):
            ok, ctx, err = wf.resolve_spec_context(
                _cfg(), ['area: library', 'gone'], [])
        self.assertTrue(ok, err)
        self.assertEqual(seen, [None, 'c1'])
        self.assertEqual(ctx['labels'], {'area: library': 'L_lib'})
        self.assertEqual(ctx['missing_labels'], ['gone'])

    def test_a_failed_later_page_is_an_error_not_a_missing_label(self):
        first = {'repository': {'id': 'R_1', 'labels': {
            'pageInfo': {'hasNextPage': True, 'endCursor': 'c1'}, 'nodes': []}}}
        answers = iter([(True, first, ''), (False, None, 'HTTP 502')])
        with mock.patch.object(wf, 'gh_graphql', lambda q, **f: next(answers)):
            ok, _, err = wf.resolve_spec_context(_cfg(), ['area: Library'], [])
        self.assertFalse(ok)
        self.assertIn('HTTP 502', err)


def _stage_values(stage):
    return {'nodes': [{'field': {'name': 'Stage'}, 'name': stage}] if stage else []}


class TestAreasCommand(unittest.TestCase):
    """`wf areas`: the rows of the areas table, or the area label an issue
    carries. Nothing reads a parent (#391)."""

    def _run(self, argv, gh_graphql=None, cfg=None):
        args = wf.build_parser().parse_args(['areas', *argv])
        cfg = cfg or _cfg(areas=_AREA_TABLE)
        self.queries = []

        def read(query, **fields):
            self.queries.append((query, fields))
            return gh_graphql(query, **fields)

        with mock.patch.object(wf, 'load_config', lambda: (True, cfg, '')), \
                mock.patch.object(wf, 'gh_graphql', read), \
                mock.patch.object(wf, '_graphql_json',
                                  side_effect=AssertionError('areas must not write')), \
                mock.patch.object(wf, 'run',
                                  side_effect=AssertionError('areas must not write')), \
                contextlib.redirect_stderr(io.StringIO()):
            return _capture(args.func, args)

    @staticmethod
    def _labelled(number, *names):
        """The read of one issue that carries `names` as labels."""
        node = {'number': number, 'title': 'Story %d' % number,
                'labels': {'nodes': [{'name': n} for n in names]}}
        return lambda query, **fields: (True, {'repository': {'issue': node}}, '')

    def test_it_lists_the_rows_of_the_table_and_reads_nothing(self):
        code, payload = self._run([])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['count'], 2)
        self.assertEqual(payload['areas'], [
            {'name': 'Library', 'description': 'Books and shelves',
             'label': 'area: Library'},
            {'name': 'Listening', 'description': 'Playback and voices',
             'label': 'area: Listening'}])
        self.assertEqual(self.queries, [])

    def test_no_table_is_still_ok(self):
        code, payload = self._run([], cfg=_cfg())
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual((payload['areas'], payload['count']), ([], 0))

    def test_an_issue_area_is_the_label_it_carries(self):
        code, payload = self._run(['--issue', '30'],
                                  self._labelled(30, 'bug', 'area: library'))
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['issue'], 30)
        self.assertEqual(payload['area'], {
            'name': 'Library', 'description': 'Books and shelves',
            'label': 'area: Library'})

    def test_the_issue_read_never_asks_for_a_parent(self):
        """The acceptance criterion: one read, of the issue's own labels."""
        self._run(['--issue', '30'], self._labelled(30, 'area: Library'))
        self.assertEqual(len(self.queries), 1)
        query, fields = self.queries[0]
        self.assertNotIn('parent', query)
        self.assertNotIn('issueFieldValues', query)
        self.assertIn('labels', query)
        self.assertEqual(fields['number'], 30)

    def test_an_issue_with_no_area_label_says_so(self):
        code, payload = self._run(['--issue', '30'], self._labelled(30, 'bug'))
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIsNone(payload['area'])
        self.assertIn('#30 carries no area label', payload['reason'])

    def test_an_issue_with_two_area_labels_has_no_area(self):
        code, payload = self._run(
            ['--issue', '30'],
            self._labelled(30, 'area: Library', 'area: Listening'))
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIsNone(payload['area'])
        self.assertIn('2 area labels', payload['reason'])

    def test_a_label_the_table_does_not_have_is_no_area(self):
        code, payload = self._run(['--issue', '30'],
                                  self._labelled(30, 'area: Gone'))
        self.assertIsNone(payload['area'])
        self.assertIn('names no row', payload['reason'])

    def test_a_failed_read_is_an_error(self):
        code, payload = self._run(['--issue', '30', '--repo', 'acme/other'],
                                  lambda query, **fields: (False, None, 'HTTP 502'))
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(payload['status'], 'error')
        self.assertIn('acme/other', payload['reason'])

    def test_a_missing_issue_is_an_error(self):
        code, payload = self._run(
            ['--issue', '9'],
            lambda query, **fields: (True, {'repository': {'issue': None}}, ''))
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertIn('#9', payload['reason'])


class TestIssueApply(_ApplyCase):
    """One command, everything on the issue, and every write read back."""

    def test_a_create_is_one_mutation_carrying_everything(self):
        """The point of the command: no create-then-patch sequence to half-fail."""
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_OK)
        # The create, and then the one `Stage` write every issue gets. Nothing
        # between them: no create-then-patch sequence to half-fail.
        self.assertEqual(hub.names_sent(), ['createIssue', 'setStage'])
        sent = hub.sent[0][1]
        self.assertEqual(sent['issueTypeId'], 'IT_story')
        self.assertEqual(len(sent['issueFields']), 4)
        self.assertEqual(payload['applied'][0]['action'], 'create')

    def test_the_created_number_is_written_back_to_the_spec(self):
        """So a re-run after a partial failure completes it instead of duplicating."""
        hub = _FakeHub()
        _, payload, _, written = self._run([self._full()], hub)
        self.assertTrue(payload['numbers_written_back'])
        self.assertEqual(written['issues'][0]['number'],
                         payload['applied'][0]['number'])

    def test_re_applying_an_already_correct_issue_changes_nothing(self):
        """Idempotence is what makes re-running a spec a safe recovery step.

        The `Stage` restatement is the one write left, and it is idempotent by
        construction: the issue is already in Backlog and is written to Backlog.
        """
        hub = _FakeHub([_existing(42, type='User Story',
                                  fields={'Priority': 'High', 'Effort': 'Medium',
                                          'Ownership': 'Code agent',
                                          'Classification': ['New Feature']})],
                       stages={42: 'Backlog'})
        code, payload, _, _ = self._run([self._full(number=42)], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.names_sent(), ['setStage'])
        self.assertEqual(hub.stage_writes, [(42, 'Backlog')])
        self.assertEqual(payload['applied'][0]['changed'], [])

    def test_an_update_sets_only_what_differs(self):
        hub = _FakeHub([_existing(42, type='User Story',
                                  fields={'Priority': 'Medium', 'Effort': 'Medium',
                                          'Ownership': 'Code agent',
                                          'Classification': ['New Feature']})])
        _, payload, _, _ = self._run([self._full(number=42)], hub)
        self.assertEqual(hub.names_sent(), ['setIssueFieldValue', 'setStage'])
        self.assertEqual(len(hub.sent[0][1]['f']), 1)
        self.assertEqual(payload['applied'][0]['changed'], ['fields'])

    _CORRECT = {'type': 'User Story',
                'fields': {'Priority': 'High', 'Effort': 'Medium',
                           'Ownership': 'Code agent',
                           'Classification': ['New Feature']}}

    def test_an_update_writes_a_changed_title_and_body(self):
        """#242: an update used to exit 0 and leave both as they were."""
        hub = _FakeHub([_existing(42, **self._CORRECT)])
        body = os.path.join(self.dir, 'body.md')
        with open(body, 'w', encoding='utf-8') as fh:
            fh.write('A new body\n')
        calls = []
        _, payload, _, _ = self._run(
            [self._full(number=42, title='A new title', body_file=body)], hub,
            calls=calls)
        edits = [c for c in calls if c[:3] == ['gh', 'issue', 'edit']]
        self.assertEqual(len(edits), 1)
        self.assertIn('A new title', edits[0])
        self.assertIn('--body-file', edits[0])
        applied = payload['applied'][0]
        self.assertEqual(applied['changed'], ['title', 'body'])
        # The fake hub never applies a `gh issue edit`, so the read-back still
        # holds the old title and body: the mismatch the command must report.
        self.assertTrue(any('title' in m for m in applied['mismatches']))
        self.assertTrue(any('body' in m for m in applied['mismatches']))

    def test_an_update_whose_title_and_body_match_writes_nothing(self):
        hub = _FakeHub([_existing(42, title='A story', body='The body',
                                  **self._CORRECT)])
        calls = []
        _, payload, _, _ = self._run(
            [self._full(number=42, body='The body\r\n')], hub, calls=calls)
        self.assertFalse(any(c[:3] == ['gh', 'issue', 'edit'] for c in calls))
        self.assertEqual(payload['applied'][0]['changed'], [])

    def test_a_missing_mandatory_field_refuses_before_any_write(self):
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full(fields={'field-effort': 'Medium'})],
                                        hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertEqual(payload['status'], 'spec-invalid')
        self.assertIn('Priority', payload['errors'][0])
        self.assertEqual(hub.mutations, [])

    def test_a_cycle_refuses_before_any_write(self):
        hub = _FakeHub()
        entries = [self._full(key='a', blocked_by=['b']),
                   self._full(key='b', blocked_by=['a'])]
        code, payload, _, _ = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertEqual(hub.mutations, [])
        self.assertTrue(payload['cycles'])

    def test_a_parent_cycle_refuses_before_any_write(self):
        """A different fault from a blocked-by cycle, and just as unresolvable."""
        hub = _FakeHub()
        entries = [self._full(key='a', parent='b'), self._full(key='b', parent='a')]
        code, payload, _, _ = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn('parent cycle', payload['reason'])
        self.assertEqual(hub.mutations, [])

    def test_an_undefined_field_is_reported_once_for_the_run(self):
        """Once per issue would bury the errors that actually matter.

        `Origin` is the field to skip here because it is optional: an org that
        has never created it still files issues, so the spec asking for it is
        a note rather than a failure. Asking for a field the picker reads is
        the other case entirely, and `validate_spec` refuses the whole run.
        """
        hub = _FakeHub()
        caps = dict(_APPLY_CAPS, field_map={
            n: m for n, m in _APPLY_CAPS['field_map'].items() if n != 'Origin'})
        fields = {'field-priority': 'High', 'field-effort': 'Medium',
                  'field-ownership': 'Code agent', 'field-origin': 'Development'}
        entries = [self._full(key='a', fields=fields),
                   self._full(key='b', fields=fields)]
        code, payload, stderr, _ = self._run(entries, hub, caps=caps)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['skipped_fields'], ['Origin'])
        self.assertEqual(stderr.count('Origin'), 1)

    def test_a_write_that_does_not_stick_exits_verify_failed(self):
        """An accepted mutation is not a changed value. This is the whole point."""
        hub = _FakeHub(swallow_fields=True)
        code, payload, _, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_VERIFY)
        self.assertEqual(payload['status'], 'verify-failed')
        self.assertTrue(any('Priority' in m for m in payload['mismatches']))

    def test_a_dependency_is_written_as_an_edge_and_only_as_an_edge(self):
        """It used to be written twice, as the edge and as `## Dependencies`
        prose, and on one real backlog the two disagreed on nine of the fourteen
        issues carrying both."""
        hub = _FakeHub([_existing(7)])
        code, payload, _, _ = self._run([self._full(blocked_by=[7])], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('addBlockedBy', hub.names_sent())
        created = hub.issues[payload['applied'][0]['number']]
        self.assertEqual(created['blocked_by'], [7])
        self.assertNotIn('Dependencies', created['body'])

    def test_an_issue_created_with_an_open_dependency_is_set_to_blocked(self):
        """Nothing did this before: a spec could write the edge and leave the
        issue sitting in the pool, so `pick` offered work whose dependency had
        not been built yet."""
        hub = _FakeHub([_existing(7)])
        code, payload, _, _ = self._run([self._full(blocked_by=[7])], hub)
        self.assertEqual(code, wf.EXIT_OK)
        applied = payload['applied'][0]
        self.assertEqual(applied['stage'], 'Blocked')
        self.assertTrue(applied['stage_set'])
        # The mutation itself: the Blocked option, on the issue just created.
        self.assertEqual(hub.stage_writes, [(applied['number'], 'Blocked')])

    def test_browser_work_is_set_to_non_code_not_to_blocked(self):
        """The stage a sweep never releases from. Blocked means a dependency is
        open, and no dependency closing will make a code agent able to click
        through a console.

        `Ownership` decides it. The `[Browser]` title prefix is a fallback for
        an issue the org has not answered for, and it is not what is read here.
        """
        hub = _FakeHub()
        entry = self._full(title='[Browser] Turn on the API',
                           fields={'field-priority': 'High',
                                   'field-effort': 'Medium',
                                   'field-ownership': 'Browser agent'})
        code, payload, _, _ = self._run([entry], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Non-code')
        self.assertEqual(hub.stage_writes,
                         [(payload['applied'][0]['number'], 'Non-code')])

    def test_ownership_wins_over_a_dependency(self):
        """Both are true at once and only one can name a stage. The owner is a
        property of the work, and no dependency closing changes it."""
        hub = _FakeHub([_existing(7)])
        entry = self._full(title='[Manual] Device pass', blocked_by=[7],
                           fields={'field-priority': 'High',
                                   'field-effort': 'Medium',
                                   'field-ownership': 'Human'})
        code, payload, _, _ = self._run([entry], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Non-code')

    def test_a_pickable_issue_is_still_written_as_backlog(self):
        """Backlog rather than left blank. Both mean available, and the written
        value is the one a board groups under a column a person recognises."""
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Backlog')
        self.assertEqual(hub.stage_writes,
                         [(payload['applied'][0]['number'], 'Backlog')])

    def test_an_update_whose_blockers_closed_returns_to_the_pool(self):
        """An issue whose last dependency closed resolved to pickable, so it
        stayed Blocked until a separate sweep happened to scan it."""
        hub = _FakeHub([_existing(7, blocked_by=[6]), _existing(6)],
                       closed_edges={6}, stages={7: 'Blocked'})
        code, payload, _, _ = self._run([self._full(number=7)], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Backlog')
        self.assertEqual(hub.stage_writes, [(7, 'Backlog')])

    def test_an_update_leaves_an_in_flight_issue_where_it_is(self):
        """Reproduced live: a spec setting one field on an issue in progress
        put it back in Backlog, where a second agent could pick up work already
        underway. A stage this phase does not own is kept."""
        hub = _FakeHub([_existing(7, type='User Story')],
                       stages={7: 'In Progress'})
        code, payload, _, _ = self._run([self._full(number=7)], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage_kept'], 'In Progress')
        self.assertEqual(hub.stage_writes, [])

    def test_a_parked_issue_is_not_silently_unparked(self):
        hub = _FakeHub([_existing(7, type='User Story')], stages={7: 'Parked'})
        _, payload, _, _ = self._run([self._full(number=7)], hub)
        self.assertEqual(payload['applied'][0]['stage_kept'], 'Parked')
        self.assertEqual(hub.stage_writes, [])

    def test_an_explicit_state_overrules_even_an_in_flight_stage(self):
        """Asking for a stage is a decision, not an inference, so it wins."""
        hub = _FakeHub([_existing(7, type='User Story')],
                       stages={7: 'In Progress'})
        code, payload, _, _ = self._run([self._full(number=7, state='parked')],
                                        hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Parked')
        self.assertNotIn('stage_kept', payload['applied'][0])
        self.assertEqual(hub.stage_writes, [(7, 'Parked')])

    def test_a_thin_issue_can_be_filed_straight_into_needs_refinement(self):
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full(state='refinement')], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Needs refinement')
        self.assertEqual(hub.stage_writes,
                         [(payload['applied'][0]['number'],
                           'Needs refinement')])

    def test_a_state_the_spec_does_not_know_is_refused(self):
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full(state='ready')], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertEqual(hub.mutations, [])

    def test_a_new_issue_is_never_filed_as_parked(self):
        """Parked is work a person set aside, so it needs an issue that
        already exists. A create that cannot be built yet goes to Backlog."""
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full(state='parked')], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn('never filed as parked', ' '.join(payload['errors']))
        self.assertEqual(hub.mutations, [])

    def test_a_parked_issue_is_released_by_asking_for_backlog(self):
        hub = _FakeHub([_existing(7, type='Feature')], stages={7: 'Parked'})
        code, payload, _, _ = self._run([self._full(number=7, state='backlog')],
                                        hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['applied'][0]['stage'], 'Backlog')
        self.assertEqual(hub.stage_writes, [(7, 'Backlog')])

    def test_a_backlog_issue_is_still_re_staged_by_its_state(self):
        """Backlog is a stage this phase owns, so an edge written on an issue
        sitting there moves it to Blocked."""
        hub = _FakeHub([_existing(7, type='User Story'), _existing(6)],
                       stages={7: 'Backlog'})
        _, payload, _, _ = self._run([self._full(number=7, blocked_by=[6])], hub)
        self.assertEqual(payload['applied'][0]['stage'], 'Blocked')
        self.assertEqual(hub.stage_writes, [(7, 'Blocked')])

    def test_restating_blocked_by_removes_an_edge_the_entry_left_out(self):
        """`blocked_by` is the whole set. An edge added by mistake had no way
        back off: `wf unblock` only releases an issue when its blockers close."""
        hub = _FakeHub([_existing(7, type='User Story', blocked_by=[5, 6]),
                        _existing(5), _existing(6)])
        code, payload, _, _ = self._run([self._full(number=7, blocked_by=[5])],
                                        hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.issues[7]['blocked_by'], [5])
        self.assertIn(('removeBlockedBy', 6), hub.sent)
        self.assertIn('removed blocked-by #6', payload['applied'][0]['changed'])

    def test_an_empty_blocked_by_releases_every_edge(self):
        hub = _FakeHub([_existing(7, type='User Story', blocked_by=[6]),
                        _existing(6)], stages={7: 'Blocked'})
        code, payload, _, _ = self._run([self._full(number=7, blocked_by=[])],
                                        hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.issues[7]['blocked_by'], [])
        self.assertEqual(payload['applied'][0]['stage'], 'Backlog')

    def test_an_entry_without_blocked_by_leaves_the_edges_alone(self):
        hub = _FakeHub([_existing(7, type='User Story', blocked_by=[6]),
                        _existing(6)])
        code, _, _, _ = self._run([self._full(number=7)], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.issues[7]['blocked_by'], [6])
        self.assertNotIn('removeBlockedBy', hub.names_sent())

    def test_one_issue_one_party(self):
        """A `[Manual]` title owned by `Code agent` is refused before any
        write: whichever of the two is wrong, the issue would mislead."""
        hub = _FakeHub()
        code, payload, _, _ = self._run([self._full(title='[Manual] Device pass')],
                                        hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn('one issue, one party', ' '.join(payload['errors']))
        self.assertEqual(hub.mutations, [])

    def test_a_retired_label_is_taken_off_whatever_the_spec_said(self):
        """How an existing backlog migrates: an issue still carrying a label
        from the label workflow is cleaned the next time a command touches it.

        The labels are read from the issue, not the spec, because an update
        entry does not restate them — which is why the one path that had to
        find a stale label never found one.
        """
        hub = _FakeHub([_existing(7, labels=['status-blocked', 'priority-high'],
                                  blocked_by=[6]),
                        _existing(6)], closed_edges={6})
        calls = []
        _, payload, _, _ = self._run([self._full(number=7)], hub, calls=calls)
        self.assertIn('cleared retired label(s) status-blocked, priority-high',
                      payload['applied'][0]['changed'])
        joined = [' '.join(c) for c in calls]
        self.assertTrue(any('issue edit 7' in c and '--remove-label' in c
                            and 'status-blocked' in c and '--add-label' not in c
                            for c in joined), joined)

    def test_a_created_issue_is_told_what_was_left_unset(self):
        """`Classification` and `Origin` are not worth refusing an issue over
        and are worth saying out loud. A stderr line reaches whoever ran the
        command; a comment reaches whoever opens the issue, who is the person
        who can fill the field in."""
        hub = _FakeHub()
        calls = []
        _, payload, _, _ = self._run(
            [self._full(kind=None, fields={'field-priority': 'High',
                                           'field-effort': 'Medium',
                                           'field-ownership': 'Code agent'})],
            hub, calls=calls)
        self.assertIn('commented on unset optional field(s)',
                      payload['applied'][0]['changed'])
        body = [c for c in calls if 'comment' in c][0][-1]
        self.assertIn('Classification', body)
        self.assertIn('Origin', body)

    def test_an_update_is_not_commented_on_for_a_field_it_never_mentioned(self):
        """An update about something else is not a report on the fields it did
        not restate, and commenting on every one would make the issue unusable
        within a week."""
        hub = _FakeHub([_existing(7)])
        calls = []
        self._run([self._full(number=7)], hub, calls=calls)
        self.assertEqual([c for c in calls if 'comment' in c], [])

    def test_a_spec_local_reference_resolves_to_the_number_just_created(self):
        hub = _FakeHub()
        entries = [self._full(key='epic', kind='epic'),
                   self._full(key='child', parent='epic', blocked_by=['epic'])]
        code, payload, _, _ = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_OK)
        epic_number = payload['applied'][0]['number']
        child = hub.issues[payload['applied'][1]['number']]
        self.assertEqual(child['parent'], epic_number)
        self.assertEqual(child['blocked_by'], [epic_number])

    def test_a_failed_entry_reports_partial_and_keeps_what_landed(self):
        hub = _FakeHub(fail_create={'A story'})
        code, payload, _, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertEqual(payload['status'], 'partial')
        self.assertIn('create failed', payload['failed'][0]['errors'][0])

    def test_dry_run_validates_and_writes_nothing(self):
        hub = _FakeHub()
        code, payload, _, written = self._run([self._full()], hub, ['--dry-run'])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertTrue(payload['dry_run'])
        self.assertEqual(hub.mutations, [])
        self.assertNotIn('number', written['issues'][0])

    def test_a_label_the_repo_does_not_have_refuses_before_writing(self):
        hub = _FakeHub(labels={})
        code, payload, _, _ = self._run([self._full(labels=['priority-high'])], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertEqual(payload['labels'], ['priority-high'])
        self.assertEqual(hub.mutations, [])

    def test_a_denied_capability_refuses_rather_than_writing_blanks(self):
        path = self._spec_file([self._full()])
        args = wf.build_parser().parse_args(['issue-apply', path])
        denied = dict(_APPLY_CAPS, denied=['organization.issueTypes'])
        with mock.patch.object(wf, 'load_config', lambda: (True, _cfg(), '')), \
                mock.patch.object(wf, 'resolve_org_capabilities',
                                  lambda cfg, refresh=False, root=None:
                                  (True, denied, '')):
            code, payload = _capture(wf.cmd_issue_apply, args)
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(payload['status'], 'no-capabilities')

    def test_a_create_naming_no_labels_is_not_warned_about(self):
        """Labels decide nothing. Priority is a field the spec must carry, so
        an issue with no labels is exactly as orderable as one with ten, and a
        warning saying otherwise sent people to add labels nothing reads."""
        hub = _FakeHub()
        code, _, stderr, _ = self._run([self._full()], hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertNotIn('label', stderr)


_FEATURE_CAPS = dict(_APPLY_CAPS,
                     type_map=dict(_APPLY_CAPS['type_map'], Feature='IT_feature'))


class TestIssueHierarchy(_ApplyCase):
    """Epic → Feature → User Story, enforced at the write.

    Only against an org that has the parent type enabled: `_APPLY_CAPS` has no
    `Feature`, which is why every other apply test can file a parentless story.
    """

    def _story(self, **over):
        return self._full(**over)

    def test_a_story_with_no_parent_is_accepted(self):
        """No type needs a parent since 19.0.0: the area is a label, and a
        parent holds at most 100 sub-issues (#391)."""
        hub = _FakeHub(type_map=_FEATURE_CAPS['type_map'])
        code, payload, _, _ = self._run([self._story()], hub, caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertIsNone(
            hub.issues[payload['applied'][0]['number']].get('parent'))

    def test_a_story_straight_under_an_epic_is_accepted(self):
        """A story that fits no Feature may go directly under an Epic."""
        hub = _FakeHub([_existing(50, type='Epic')])
        code, payload, _, _ = self._run([self._story(parent=50)], hub,
                                        caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.issues[payload['applied'][0]['number']]['parent'], 50)

    def test_a_story_under_another_story_is_refused(self):
        hub = _FakeHub([_existing(50, type='User Story')])
        code, payload, _, _ = self._run([self._story(parent=50)], hub,
                                        caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn("#50 is a 'User Story'", ' '.join(payload['errors']))

    def test_a_story_under_an_existing_feature_is_accepted(self):
        hub = _FakeHub([_existing(50, type='Feature')])
        code, payload, _, _ = self._run([self._story(parent=50)], hub,
                                        caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.issues[payload['applied'][0]['number']]['parent'], 50)

    def test_a_whole_tree_in_one_spec_is_accepted(self):
        fields = self._full()['fields']
        entries = [
            {'key': 'e', 'title': 'Epic', 'kind': 'epic', 'fields': dict(fields)},
            {'key': 'f', 'title': 'Feature', 'kind': 'feature', 'parent': 'e',
             'fields': dict(fields)},
            {'key': 's', 'title': 'Story', 'kind': 'story', 'parent': 'f',
             'fields': dict(fields)},
        ]
        hub = _FakeHub(type_map=_FEATURE_CAPS['type_map'])
        code, payload, _, _ = self._run(entries, hub, caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK, payload)
        by_key = {r['key']: r['number'] for r in payload['applied']}
        self.assertEqual(hub.issues[by_key['f']]['type'], 'Feature')
        self.assertEqual(hub.issues[by_key['s']]['parent'], by_key['f'])

    def test_numbers_are_written_back_as_each_level_lands(self):
        """A run that dies part way down the tree must leave the issues it
        created recorded in the spec, or the re-run creates them again."""
        fields = self._full()['fields']
        entries = [
            {'key': 'e', 'title': 'Epic', 'kind': 'epic', 'fields': dict(fields)},
            {'key': 'f', 'title': 'Feature', 'kind': 'feature', 'parent': 'e',
             'fields': dict(fields)},
            {'key': 's', 'title': 'Story', 'kind': 'story', 'parent': 'f',
             'fields': dict(fields)},
        ]
        hub, seen = _FakeHub(type_map=_FEATURE_CAPS['type_map']), []
        real = wf.write_back_numbers

        def spy(path, raw, spec_entries):
            seen.append(len(hub.mutations))
            return real(path, raw, spec_entries)

        with mock.patch.object(wf, 'write_back_numbers', spy):
            code, payload, _, written = self._run(entries, hub, caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK, payload)
        # One per created level, then the final one.
        self.assertEqual(len(seen), 4)
        self.assertLess(seen[0], seen[2])
        self.assertTrue(all(e.get('number') for e in written['issues']))

    def test_a_feature_may_stand_without_an_epic(self):
        hub = _FakeHub(type_map=_FEATURE_CAPS['type_map'])
        entry = self._full(kind='feature', title='A feature')
        code, payload, _, _ = self._run([entry], hub, caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.issues[payload['applied'][0]['number']]['type'],
                         'Feature')

    def test_an_update_moving_a_story_under_the_wrong_type_is_refused(self):
        """Found live: the entry named no `kind`, so the check never ran and
        a User Story was re-parented without its type being checked."""
        hub = _FakeHub([_existing(40, type='User Story'),
                        _existing(50, type='Feature'),
                        _existing(7, type='User Story', parent=50,
                                  parent_type='Feature')])
        code, payload, _, _ = self._run([{'number': 7, 'parent': 40}], hub,
                                        caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_SPEC, payload)
        self.assertIn("#40 is a 'User Story'", ' '.join(payload['errors']))
        self.assertEqual(hub.mutations, [])

    def test_an_update_need_not_restate_the_fields_the_issue_carries(self):
        hub = _FakeHub([_existing(7, fields={'Priority': 'High',
                                             'Effort': 'Medium',
                                             'Ownership': 'Code agent'})])
        code, payload, _, _ = self._run(
            [{'number': 7, 'fields': {'field-priority': 'Medium'}}], hub)
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.issues[7]['fields']['Priority'], 'Medium')

    def test_an_update_leaving_the_issue_without_a_required_value_is_refused(self):
        hub = _FakeHub([_existing(7, fields={'Priority': 'High'})])
        code, payload, _, _ = self._run(
            [{'number': 7, 'fields': {'field-priority': 'Medium'}}], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        joined = ' '.join(payload['errors'])
        self.assertIn('Effort', joined)
        self.assertIn('Ownership', joined)
        self.assertEqual(hub.mutations, [])

    def test_an_update_handing_an_unprefixed_issue_to_a_person_is_refused(self):
        hub = _FakeHub([_existing(7, fields={'Priority': 'High',
                                             'Effort': 'Medium',
                                             'Ownership': 'Code agent'})])
        code, payload, _, _ = self._run(
            [{'number': 7, 'fields': {'field-ownership': 'Human'}}], hub)
        self.assertEqual(code, wf.EXIT_SPEC)
        self.assertIn('[Manual]', ' '.join(payload['errors']))
        self.assertEqual(hub.mutations, [])

    def test_an_update_that_keeps_its_feature_parent_is_accepted(self):
        """An update need not restate a parent it already has."""
        hub = _FakeHub([_existing(50, type='Feature'),
                        _existing(7, type='User Story', parent=50,
                                  parent_type='Feature')])
        code, _, _, _ = self._run([self._story(number=7)], hub,
                                  caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK)

    def test_an_update_to_a_story_with_no_parent_is_accepted(self):
        hub = _FakeHub([_existing(7, type='User Story')])
        code, payload, _, _ = self._run([self._story(number=7)], hub,
                                        caps=_FEATURE_CAPS)
        self.assertEqual(code, wf.EXIT_OK, payload)

    def test_an_org_without_the_parent_type_is_not_held_to_it(self):
        """Refusing every create until somebody enables a type in the org
        settings would be a workflow this plugin broke."""
        hub = _FakeHub()
        code, _, _, _ = self._run([self._story()], hub)
        self.assertEqual(code, wf.EXIT_OK)


class TestEpicTreeBatching(_ApplyCase):
    """A whole tree in one invocation, batched by hierarchy level."""

    def _tree(self):
        """One epic, three features, nine stories — the shape from the story."""
        fields = {'field-priority': 'High', 'field-effort': 'Medium',
                  'field-ownership': 'Code agent'}
        entries = [{'key': 'epic', 'title': 'Epic', 'kind': 'epic',
                    'fields': dict(fields)}]
        for f in range(3):
            entries.append({'key': 'f%d' % f, 'title': 'Feature %d' % f,
                            'kind': 'story', 'parent': 'epic',
                            'fields': dict(fields)})
            for st in range(3):
                entries.append({'key': 's%d_%d' % (f, st),
                                'title': 'Story %d.%d' % (f, st), 'kind': 'story',
                                'parent': 'f%d' % f, 'fields': dict(fields)})
        return entries

    def test_thirteen_issues_take_five_round_trips(self):
        """Three levels, the link phase and one `Stage` write for the whole
        spec. Anything more is per-issue chatter."""
        hub = _FakeHub()
        entries = self._tree()
        # One edge, so the link phase runs and is counted.
        entries[1]['blocked_by'] = ['epic']
        code, payload, _, _ = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(len(payload['applied']), 13)
        self.assertEqual(len(hub.mutations), 5)
        self.assertEqual(len(hub.stage_writes), 13)
        # Four reads for thirteen issues, and the number does not move when the
        # tree grows: the prerequisite lookup (repo id and label ids together),
        # one batched edge read, so the lifecycle phase knows which of the edges
        # it just wrote point at something still open, one batched read of the
        # stage each issue is in now, so an update never drags an in-flight
        # issue back to Backlog, and one batched read of the node ids the
        # `Stage` mutation names.
        self.assertEqual(len(hub.queries), 4)

    def test_children_are_created_after_their_parents(self):
        hub = _FakeHub()
        code, payload, _, _ = self._run(self._tree(), hub)
        self.assertEqual(code, wf.EXIT_OK)
        by_key = {r['key']: r['number'] for r in payload['applied']}
        for f in range(3):
            feature = hub.issues[by_key['f%d' % f]]
            self.assertEqual(feature['parent'], by_key['epic'])
            for st in range(3):
                story = hub.issues[by_key['s%d_%d' % (f, st)]]
                self.assertEqual(story['parent'], by_key['f%d' % f])

    def test_a_level_larger_than_the_cap_is_split_across_requests(self):
        """The node limit is real, so a big level becomes several requests."""
        hub = _FakeHub()
        entries = [self._full(key='s%d' % n, title='Story %d' % n)
                   for n in range(wf_core.BATCH_MAX_NODES + 3)]
        code, payload, _, _ = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(len(payload['applied']), wf_core.BATCH_MAX_NODES + 3)
        self.assertEqual(len([m for m in hub.mutations if 'createIssue' in m]), 2)

    def test_an_edge_may_point_at_any_level_because_links_come_last(self):
        hub = _FakeHub()
        entries = self._tree()
        entries[0]['blocked_by'] = ['s2_2']   # the epic waits on the last story
        code, payload, _, _ = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_OK)
        by_key = {r['key']: r['number'] for r in payload['applied']}
        epic = hub.issues[by_key['epic']]
        self.assertEqual(epic['blocked_by'], [by_key['s2_2']])

    def test_one_failed_entry_does_not_stop_the_others_in_its_batch(self):
        hub = _FakeHub(fail_create={'Story 1'})
        entries = [self._full(key='s%d' % n, title='Story %d' % n) for n in range(3)]
        code, payload, _, written = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertEqual([r['entry'] for r in payload['failed']], ['s1'])
        landed = [r['number'] for r in payload['applied'] if r['number']]
        self.assertEqual(len(landed), 2)
        # The two that landed are numbered in the spec, so a re-run updates them.
        self.assertEqual([e.get('number') for e in written['issues']],
                         [landed[0], None, landed[1]])

    def test_re_running_after_a_partial_failure_completes_the_remainder(self):
        hub = _FakeHub(fail_create={'Story 1'})
        entries = [self._full(key='s%d' % n, title='Story %d' % n) for n in range(3)]
        code, first, _, written = self._run(entries, hub)
        self.assertEqual(code, wf.EXIT_PARTIAL)

        hub.fail_create = set()
        code, second, _, _ = self._run(written['issues'], hub)
        self.assertEqual(code, wf.EXIT_OK)
        # Three issues in total, not six: the two that landed were updated.
        self.assertEqual(len(hub.issues), 3)
        self.assertEqual([r['action'] for r in second['applied']],
                         ['create', 'update', 'update'])


class TestIssueAudit(_ApplyCase):
    """The audit reads and proposes. It must never issue a mutation."""

    def _issue(self, number, **over):
        issue = {'number': number, 'title': 'Story %d' % number, 'body': '',
                 'issueType': {'name': 'User Story'},
                 'labels': {'nodes': []}, 'blockedBy': {'nodes': []},
                 'parent': None, 'issueFieldValues': {'nodes': []}}
        issue.update(over)
        return issue

    def _run(self, issues, extra_argv=(), pages=None, caps=None, cfg=None):
        """Run the audit against a canned issue list. Returns (code, payload, sent)."""
        out = os.path.join(self.dir, 'audit.json')
        args = wf.build_parser().parse_args(
            ['issue-audit', '--out', out, *extra_argv])
        sent = []
        remaining = list(pages if pages is not None else [issues])

        def gh_graphql(query, **fields):
            sent.append(('query', fields))
            page = remaining.pop(0)
            return True, {'repository': {'issues': {
                'pageInfo': {'hasNextPage': bool(remaining),
                             'endCursor': 'c%d' % len(sent)},
                'nodes': page}}}, ''

        def no_mutations(*a, **k):
            raise AssertionError('the audit must not write')

        with mock.patch.object(wf, 'load_config',
                               lambda: (True, cfg or _cfg(), '')), \
                mock.patch.object(wf, 'resolve_org_capabilities',
                                  lambda cfg, refresh=False, root=None:
                                  (True, caps or _APPLY_CAPS, '')), \
                mock.patch.object(wf, 'gh_graphql', gh_graphql), \
                mock.patch.object(wf, '_graphql_json', no_mutations), \
                mock.patch.object(wf, 'run', no_mutations), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(wf.cmd_issue_audit, args)
        spec = None
        if os.path.isfile(out):
            with open(out, encoding='utf-8') as fh:
                spec = json.load(fh)
        return code, payload, sent, spec

    def _classified(self, number, **over):
        return self._issue(number, issueFieldValues={'nodes': [
            {'field': {'name': 'Priority'}, 'name': 'High'},
            {'field': {'name': 'Effort'}, 'name': 'Medium'},
            {'field': {'name': 'Classification'},
             'options': [{'name': 'New Feature'}]},
            {'field': {'name': 'Origin'}, 'name': 'Development'},
            {'field': {'name': 'Ownership'}, 'name': 'Code agent'}]}, **over)

    def test_a_clean_backlog_exits_zero_and_writes_no_spec(self):
        code, payload, _, spec = self._run([self._classified(1)])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIsNone(spec)
        self.assertEqual(payload['summary']['issues_with_gaps'], 0)

    def test_gaps_exit_non_zero_so_it_can_run_as_a_check(self):
        code, payload, _, _ = self._run([self._issue(1)])
        self.assertEqual(code, wf.EXIT_GAPS)
        self.assertEqual(payload['status'], 'gaps')

    def test_the_spec_it_writes_is_what_issue_apply_consumes(self):
        code, payload, _, spec = self._run([self._issue(1)])
        self.assertEqual(code, wf.EXIT_GAPS)
        self.assertEqual(spec['issues'][0]['number'], 1)
        self.assertEqual(spec['issues'][0]['fields']['field-effort'],
                         wf_core.SPEC_PLACEHOLDER)
        self.assertTrue(payload['spec_written'])

    def test_it_issues_no_mutation_of_its_own(self):
        """Both transports raise if touched, so this asserts by construction."""
        issue = self._issue(1, body='Blocked by #2')
        code, _, sent, _ = self._run([issue, self._issue(2)])
        self.assertEqual(code, wf.EXIT_GAPS)
        self.assertEqual([kind for kind, _ in sent], ['query'])

    def test_a_body_dependency_is_no_longer_an_edge_the_audit_can_propose(self):
        """There is nothing to propose from: only an edge records a dependency."""
        issue = self._issue(1, body='## Dependencies\n\nBlocked by #2\n')
        _, payload, _, spec = self._run([issue, self._classified(2)])
        self.assertNotIn('blocked_by', spec['issues'][0])
        kinds = [g['kind'] for g in payload['issues'][0]['gaps']]
        self.assertNotIn('missing-edge', kinds)

    def test_quiet_keeps_the_exit_code_and_drops_the_detail(self):
        code, payload, _, _ = self._run([self._issue(1)], ['--quiet'])
        self.assertEqual(code, wf.EXIT_GAPS)
        self.assertNotIn('issues', payload)
        self.assertEqual(payload['summary']['issues_with_gaps'], 1)

    def test_limit_stops_the_scan_early(self):
        issues = [self._issue(n) for n in range(1, 6)]
        _, payload, _, _ = self._run(issues, ['--limit', '2'])
        self.assertEqual(payload['summary']['issues_scanned'], 2)

    def test_since_is_passed_to_the_query(self):
        _, _, sent, _ = self._run([self._classified(1)], ['--since', '2026-01-01'])
        self.assertEqual(sent[0][1]['since'], '2026-01-01')

    def test_pages_are_followed_to_the_end(self):
        pages = [[self._classified(1)], [self._classified(2)]]
        _, payload, sent, _ = self._run(None, pages=pages)
        self.assertEqual(len(sent), 2)
        self.assertEqual(payload['summary']['issues_scanned'], 2)

    def test_repo_targets_another_repo_without_reconfiguring(self):
        """Adoption happens one repo at a time, from a single working copy."""
        _, payload, _, _ = self._run([self._classified(1)],
                                     ['--repo', 'acme/other'])
        self.assertEqual(payload['repo'], 'acme/other')

    def test_a_denied_capability_refuses_rather_than_reporting_a_clean_repo(self):
        code, payload, _, _ = self._run(
            [self._classified(1)],
            caps=dict(_APPLY_CAPS, denied=['organization.issueFields']))
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(payload['status'], 'no-capabilities')

    # ── area labels (#391) ───────────────────────────────────────────────────

    def _labelled(self, number, *names, **over):
        return self._classified(
            number, labels={'nodes': [{'name': n} for n in names]}, **over)

    def _audit_areas(self, issues, **kwargs):
        return self._run(issues, cfg=_cfg(areas=_AREA_TABLE), **kwargs)

    def test_an_issue_with_no_area_label_is_a_gap_with_a_placeholder(self):
        code, payload, _, spec = self._audit_areas(
            [self._labelled(1, 'area: Library'), self._labelled(2, 'bug')])
        self.assertEqual(code, wf.EXIT_GAPS)
        gaps = {i['number']: [g['kind'] for g in i['gaps']]
                for i in payload['issues']}
        self.assertEqual(gaps, {2: ['no-area-label']})
        # Which area an issue belongs to is a judgement, so the entry carries
        # a placeholder `issue-apply` refuses until a person names a row.
        self.assertEqual([e['number'] for e in spec['issues']], [2])
        self.assertEqual(spec['issues'][0]['area'], wf_core.SPEC_PLACEHOLDER)
        self.assertNotIn('parent', spec['issues'][0])
        self.assertNotIn('state', spec['issues'][0])

    def test_an_issue_with_two_area_labels_is_a_gap(self):
        code, payload, _, _ = self._audit_areas(
            [self._labelled(3, 'area: Library', 'area: Listening')])
        self.assertEqual(code, wf.EXIT_GAPS)
        self.assertEqual([g['kind'] for g in payload['issues'][0]['gaps']],
                         ['many-area-labels'])

    def test_a_bug_with_no_parent_and_one_area_label_is_clean(self):
        """The acceptance criterion, against an org that has `Feature` and
        `Bug` enabled, where a parent rule would run."""
        caps = dict(_APPLY_CAPS, type_map=dict(
            _APPLY_CAPS['type_map'], Feature='IT_feat', Bug='IT_bug'))
        bug = self._labelled(4, 'area: Library', issueType={'name': 'Bug'})
        story = self._labelled(5, 'area: Listening')
        code, payload, sent, _ = self._audit_areas([bug, story], caps=caps)
        self.assertEqual(code, wf.EXIT_OK, payload)
        # The scan itself, and no read of any parent after it.
        self.assertEqual(len(sent), 1)

    def test_an_epic_still_marked_area_is_audited_like_any_other_issue(self):
        """No audit decision reads the retired `Area` stage."""
        legacy = self._issue(1, title='Reading', issueType={'name': 'Epic'},
                             issueFieldValues={'nodes': [
                                 {'field': {'name': 'Stage'}, 'name': 'Area'}]})
        code, payload, _, spec = self._run([legacy])
        self.assertEqual(code, wf.EXIT_GAPS)
        self.assertIn('missing-field',
                      [g['kind'] for g in payload['issues'][0]['gaps']])
        self.assertNotIn('state', spec['issues'][0])

    def test_a_project_with_no_areas_table_is_not_told_so_per_issue(self):
        """Areas are off with no table (#421), so no issue is flagged."""
        code, _, _, _ = self._run([self._classified(1)])
        self.assertEqual(code, wf.EXIT_OK)


class TestConfigCacheFreshness(unittest.TestCase):
    """#289: the cache carries the review-label names, so a review config
    written after it makes it stale."""

    def _root(self, cache_age, review_age):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, '.claude'))
        os.makedirs(os.path.join(root, 'docs'))
        paths = {
            'project': os.path.join(root, 'ClaudeProject.md'),
            'cache': os.path.join(root, '.claude', 'wf-config.json'),
            'review': os.path.join(root, 'docs', 'review.config.md'),
        }
        with open(paths['project'], 'w', encoding='utf-8') as fh:
            fh.write('# Project Configuration\n')
        with open(paths['cache'], 'w', encoding='utf-8') as fh:
            json.dump({'org': 'cached', 'repo': 'r',
                       'review_labels': {'approved': 'old-approved'},
                       'areas': [], 'release_targets': [], 'jev': 'on'}, fh)
        with open(paths['review'], 'w', encoding='utf-8') as fh:
            fh.write('| Purpose | Label |\n|---|---|\n| approved | `new-approved` |\n')
        now = time.time()
        for key, age in (('project', 600), ('cache', cache_age), ('review', review_age)):
            os.utime(paths[key], (now - age, now - age))
        return root

    def _load(self, root):
        with mock.patch.object(wf, 'repo_root', lambda: root):
            return wf.load_config()

    def test_a_review_config_newer_than_the_cache_is_read_again(self):
        ok, cfg, _ = self._load(self._root(cache_age=300, review_age=60))
        self.assertTrue(ok)
        self.assertNotEqual(cfg.get('org'), 'cached')
        self.assertEqual(cfg['review_labels'].get('approved'), 'new-approved')

    def test_a_cache_newer_than_both_sources_is_trusted(self):
        ok, cfg, _ = self._load(self._root(cache_age=60, review_age=300))
        self.assertTrue(ok)
        self.assertEqual(cfg['org'], 'cached')
        self.assertEqual(cfg['review_labels']['approved'], 'old-approved')


class TestHandoffAndClaims(unittest.TestCase):
    """The commands that replaced the mechanism templates."""

    def _cfg(self):
        return _cfg(board={'project_node_id': None, 'project_title': None})

    def _run(self, argv, calls, written=(True, 'Stage set to In Review'), rc=0):
        args = wf.build_parser().parse_args(argv)

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            return rc, '', ''

        with mock.patch.object(wf, 'prepare_cfg', self._cfg), \
                mock.patch.object(wf, 'run', fake_run), \
                mock.patch.object(wf, 'set_stages',
                                  lambda cfg, wanted: {int(n): written
                                                       for n in wanted}), \
                mock.patch.object(wf, 'set_stage', lambda *a: written), \
                mock.patch.object(wf, 'repo_root', lambda: tempfile.mkdtemp()), \
                contextlib.redirect_stderr(io.StringIO()):
            return _capture(args.func, args)

    def test_handoff_labels_the_pr_sets_the_stage_and_frees_the_claim(self):
        calls = []
        code, payload = self._run(['handoff', '--pr', '7', '--issue', '3'], calls)
        self.assertEqual(code, wf.EXIT_OK)
        joined = [' '.join(c) for c in calls]
        self.assertTrue(any('pr edit 7' in c and 'review-needs-review' in c
                            for c in joined))
        # The review label is the only one: no provenance marker (#275).
        self.assertFalse(any('claude-authored' in c for c in joined))
        # No `issue edit` at all: `Stage` is the state, so the write is the
        # whole hand-off and there is no label to swap.
        self.assertFalse(any('issue edit' in c for c in joined))
        self.assertTrue(any('refs/claims/issue-3' in c for c in joined))
        # Everything landed, so the result is one line with nothing to read.
        self.assertNotIn('issues', payload)
        self.assertIn('#3 In Review and released', payload['reason'])

    def test_handoff_takes_the_pr_claim_before_freeing_the_issue_claim(self):
        """#164: the PR is locked from the moment it is handed to review, so a
        scheduled review cannot claim it in the gap before Phase 8."""
        calls = []
        _, payload = self._run(['handoff', '--pr', '7', '--issue', '3'], calls)
        pushes = [' '.join(c) for c in calls if c[:2] == ['git', 'push']]
        claim = next(i for i, c in enumerate(pushes) if 'refs/claims/pr-7' in c)
        release = next(i for i, c in enumerate(pushes) if 'refs/claims/issue-3' in c)
        self.assertLess(claim, release)
        self.assertIn('PR #7 claimed', payload['reason'])

    def test_claim_keeps_a_pr_claim_this_checkout_already_holds(self):
        """After handoff took it, Phase 8's `wf claim --pr` must not read its
        own lock as a rival's."""
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, '.claude'))
        with open(os.path.join(root, '.claude', 'claim-pr-7.sha'), 'w') as fh:
            fh.write('abc123')

        def fake_run(cmd, input_text=None):
            if cmd[:2] == ['git', 'ls-remote']:
                return 0, 'abc123\trefs/claims/pr-7\n', ''
            if cmd[:2] == ['git', 'push']:
                return 1, '', 'rejected'  # a fresh object would lose
            return 0, '', ''

        def claim(*extra):
            args = wf.build_parser().parse_args(['claim', '--pr', '7', '--no-marker',
                                                 *extra])
            with mock.patch.object(wf, 'check_environment', lambda: None), \
                    mock.patch.object(wf, 'run', fake_run), \
                    mock.patch.object(wf, 'repo_root', lambda: root), \
                    contextlib.redirect_stderr(io.StringIO()):
                return _capture(args.func, args)

        code, payload = claim('--keep-held')
        self.assertEqual(code, wf.EXIT_OK)
        self.assertTrue(payload['claimed'])
        # Without the flag the same checkout is refused, so a second session
        # sharing it (a `pr-review N`) cannot take a PR another holds.
        code, _ = claim()
        self.assertEqual(code, wf.EXIT_LOST)

    def test_claim_still_loses_to_a_rival_holding_a_different_object(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, '.claude'))
        with open(os.path.join(root, '.claude', 'claim-pr-7.sha'), 'w') as fh:
            fh.write('abc123')

        def fake_run(cmd, input_text=None):
            if cmd[:2] == ['git', 'ls-remote']:
                return 0, 'fff999\trefs/claims/pr-7\n', ''
            if cmd[:2] == ['git', 'push']:
                return 1, '', 'rejected'
            return 0, '', ''

        args = wf.build_parser().parse_args(['claim', '--pr', '7', '--no-marker'])
        with mock.patch.object(wf, 'check_environment', lambda: None), \
                mock.patch.object(wf, 'run', fake_run), \
                mock.patch.object(wf, 'repo_root', lambda: root), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(args.func, args)
        self.assertEqual(code, wf.EXIT_LOST)

    def test_a_failed_gate_enters_review_as_changes_requested(self):
        """The PR is real work but not ready to approve; say so in the label."""
        calls = []
        _, payload = self._run(
            ['handoff', '--pr', '7', '--issue', '3', '--gate-failed'], calls)
        self.assertIn('labelled review-changes-requested', payload['reason'])

    def test_handoff_reports_an_unwritten_stage_without_failing(self):
        """A failed write leaves the issue in the stage it was in; the PR still
        exists and the claim is still freed, so the run reports it as
        `partial` rather than dying or reading as done."""
        code, payload = self._run(['handoff', '--pr', '7', '--issue', '3'], [],
                                  written=(False, wf.NO_STAGE_FIELD))
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertIn('#3 not set to In Review', payload['reason'])
        self.assertEqual(payload['issues'][0]['stage_set'], False)
        self.assertEqual(payload['issues'][0]['stage_message'],
                         wf.NO_STAGE_FIELD)

    @staticmethod
    def _run_missing_label(calls, label):
        """A `gh` that refuses any PR edit until `label` has been created."""
        created = []

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            if cmd[:3] == ['gh', 'label', 'create']:
                created.append(cmd[3])
                return 0, '', ''
            if cmd[:3] == ['gh', 'pr', 'edit'] and label not in created:
                return 1, '', "failed to update pull request: '%s' not found" % label
            return 0, '', ''
        return fake_run

    def test_handoff_creates_a_missing_entry_label_and_applies_it(self):
        """#290: a repo without the labels still gets a PR the picker can find."""
        calls = []
        args = wf.build_parser().parse_args(['handoff', '--pr', '7', '--issue', '3'])
        with mock.patch.object(wf, 'prepare_cfg', self._cfg), \
                mock.patch.object(wf, 'run', self._run_missing_label(calls, 'review-needs-review')), \
                mock.patch.object(wf, 'fetch_repo_state',
                                  lambda cfg, repo=None: (True, {'labels': []}, '')), \
                mock.patch.object(wf, 'set_stages',
                                  lambda cfg, wanted: {int(n): (True, 'ok') for n in wanted}), \
                mock.patch.object(wf, 'repo_root', lambda: tempfile.mkdtemp()), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(args.func, args)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('labelled review-needs-review', payload['reason'])
        joined = [' '.join(c) for c in calls]
        self.assertTrue(any(c.startswith('gh label create review-needs-review ')
                            for c in joined))
        self.assertFalse(any('--force' in c for c in joined))
        self.assertEqual(len([c for c in joined if c.startswith('gh pr edit 7')]), 2)

    def test_claim_pr_creates_a_missing_reviewing_label_and_applies_it(self):
        """#290: the same recovery for the `reviewing` marker, leaving an
        existing label alone."""
        calls = []
        with mock.patch.object(wf, 'run', self._run_missing_label(calls, 'review-reviewing')), \
                mock.patch.object(wf, 'fetch_repo_state',
                                  lambda cfg, repo=None:
                                  (True, {'labels': ['review-needs-review']}, '')), \
                contextlib.redirect_stderr(io.StringIO()):
            marker = wf.apply_claim_marker(self._cfg(), mock.Mock(issue=None, pr=7))
        self.assertEqual(marker, 'review-reviewing')
        joined = [' '.join(c) for c in calls]
        self.assertTrue(any(c.startswith('gh label create review-reviewing ')
                            for c in joined))
        self.assertFalse(any(c.startswith('gh label create review-needs-review ')
                             for c in joined))
        self.assertEqual(len([c for c in joined if c.startswith('gh pr edit 7')]), 2)

    def test_a_label_refused_for_another_reason_is_not_retried(self):
        calls = []

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            return 1, '', 'HTTP 403: Resource not accessible by integration'
        with mock.patch.object(wf, 'run', fake_run), \
                contextlib.redirect_stderr(io.StringIO()):
            ok, _ = wf.add_review_label(self._cfg(), 7, 'review-needs-review')
        self.assertFalse(ok)
        self.assertEqual(len(calls), 1)

    def test_stage_set_accepts_a_purpose_key_as_well_as_an_option_name(self):
        code, payload = self._run(['stage-set', '3', '--stage', 'stage-done'],
                                  [], written=(True, 'Stage set to Done'))
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload, {'status': 'ok', 'reason': '#3 Stage set to Done'})

    def test_stage_set_exits_non_zero_on_a_failed_write(self):
        """`Stage` is the state, so a failed write leaves the issue where it
        was. The exit code says so, so a caller reads nothing on success."""
        code, payload = self._run(['stage-set', '3', '--stage', 'In Review'],
                                  [], written=(False, wf.NO_STAGE_FIELD))
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertFalse(payload['set'])
        self.assertEqual(payload['stage'], 'In Review')
        self.assertIn(wf.NO_STAGE_FIELD, payload['reason'])

    def test_claim_release_names_everything_it_freed(self):
        calls = []
        with mock.patch.object(wf, 'check_environment', lambda: None):
            code, payload = self._run(
                ['claim-release', '--issue', '3', '--pr', '7'], calls)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['released'], ['issue-3', 'pr-7'])

    def test_claim_release_with_nothing_named_is_a_usage_error(self):
        with mock.patch.object(wf, 'check_environment', lambda: None):
            code, _ = self._run(['claim-release'], [])
        self.assertEqual(code, wf.EXIT_USAGE)


class TestClaimReap(unittest.TestCase):

    def _reap(self, refs, states, argv=()):
        args = wf.build_parser().parse_args(['claim-reap', *argv])
        released = []

        def target_state(cfg, target):
            return states[target]

        with mock.patch.object(wf, 'check_environment', lambda: None), \
                mock.patch.object(wf, 'prepare_cfg', lambda: _cfg()), \
                mock.patch.object(wf, 'list_claim_refs', lambda: (refs, '')), \
                mock.patch.object(wf, 'claim_age_hours', lambda sha: 9), \
                mock.patch.object(wf, 'claim_target_state', target_state), \
                mock.patch.object(wf, 'release_claim',
                                  lambda t, **kw: released.append(t) or True), \
                mock.patch.object(wf, 'label_claims', lambda skip=(): []), \
                mock.patch.object(wf, 'reap_session_labels',
                                  lambda dry_run=False: ([], [])), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(wf.cmd_claim_reap, args)
        return code, payload, released

    def test_an_empty_remote_is_reported_rather_than_walked(self):
        code, payload, _ = self._reap([], {})
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['reaped'], [])

    def test_a_stale_ref_is_freed_and_a_live_one_is_left_alone(self):
        refs = [('aaa', 'issue-3'), ('bbb', 'issue-4')]
        states = {'issue-3': ('issue', 3, 'CLOSED', [], False, True),
                  'issue-4': ('issue', 4, 'OPEN', [], False, True)}
        code, payload, released = self._reap(refs, states)
        self.assertEqual(released, ['issue-3'])
        self.assertEqual(payload['summary'], {'reaped': 1, 'suspect': 1, 'skipped': 0})
        self.assertEqual(payload['suspect'][0]['ref'], 'refs/claims/issue-4')

    def test_dry_run_reports_the_verdicts_without_deleting_anything(self):
        refs = [('aaa', 'issue-3')]
        states = {'issue-3': ('issue', 3, 'CLOSED', [], False, True)}
        _, payload, released = self._reap(refs, states, ['--dry-run'])
        self.assertEqual(released, [])
        self.assertEqual(payload['summary']['reaped'], 1)

    def test_a_ref_that_names_neither_an_issue_nor_a_pr_is_never_deleted(self):
        refs = [('aaa', 'sprint-lock')]
        states = {'sprint-lock': (None, None, None, [], False, False)}
        _, payload, released = self._reap(refs, states)
        self.assertEqual(released, [])
        self.assertEqual(payload['summary']['suspect'], 1)


class TestLabelsEnsure(unittest.TestCase):
    """`wf labels-ensure` creates the review labels a repo lacks (#275)."""

    def _run(self, live, create_err=''):
        calls = []

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            if cmd[:3] == ['gh', 'label', 'create'] and create_err:
                return 1, '', create_err
            return 0, '', ''

        args = wf.build_parser().parse_args(['labels-ensure'])
        with mock.patch.object(wf, 'prepare_cfg', lambda: _cfg()), \
                mock.patch.object(wf, 'run', fake_run), \
                mock.patch.object(wf, 'fetch_repo_state',
                                  lambda cfg, repo=None:
                                  (True, {'labels': live}, '')), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(args.func, args)
        return code, payload, [c for c in calls
                               if c[:3] == ['gh', 'label', 'create']]

    def test_only_the_missing_labels_are_created(self):
        live = [n for n in wf_core.REVIEW_DEFAULT_LABELS.values()
                if n != 'review-failed']
        code, payload, creates = self._run(live)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual([c[3] for c in creates], ['review-failed'])
        self.assertEqual(payload['created'], ['review-failed'])

    def test_a_create_never_forces(self):
        _, _, creates = self._run([])
        self.assertEqual(len(creates), len(wf_core.REVIEW_DEFAULT_LABELS))
        self.assertFalse(any('--force' in c for c in creates))

    def test_losing_a_race_to_another_agent_is_not_a_failure(self):
        code, payload, _ = self._run([], create_err='label already exists')
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['failed'], [])

    def test_a_create_that_fails_for_real_is_reported(self):
        code, payload, _ = self._run([], create_err='HTTP 403')
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(len(payload['failed']), len(wf_core.REVIEW_DEFAULT_LABELS))


class TestConfigAudit(unittest.TestCase):
    """Preflight's drift checks: what fails, what warns, and what it costs."""

    _SECTIONS = list(wf_core.REQUIRED_CONFIG_SECTIONS)
    # `Stage` sits beside the mandatory fields here because every transition
    # writes it, and a value on an unpinned field is invisible on the form.
    _PINNED = ['Priority', 'Effort', 'Classification', 'Origin', 'Ownership',
               'Stage']
    _REVIEW = list(wf_core.REVIEW_DEFAULT_LABELS.values())
    _LABELS = ['status-blocked', 'status-in-progress', 'type-bug'] + _REVIEW

    def test_a_missing_review_label_is_a_warning_the_fix_can_repair(self):
        code, payload, _ = self._run(labels=['status-blocked'])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('review-label', self._checks(payload))

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.scan = os.path.join(self.dir, 'plugin')
        os.makedirs(self.scan)

    def _write_config(self, sections):
        path = os.path.join(self.dir, 'ClaudeProject.md')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('# Project\n\n')
            for name in sections:
                fh.write('## %s\n\nbody\n\n' % name)

    def _write_instruction(self, name, text):
        with open(os.path.join(self.scan, name), 'w', encoding='utf-8') as fh:
            fh.write(text)

    def _run(self, sections=None, labels=None, types=None,
             cfg_over=None, argv=(), caps=None, pins_ok=True, labelled=()):
        self._write_config(self._SECTIONS if sections is None else sections)
        cfg = _cfg(**dict({'areas': _AREA_TABLE}, **(cfg_over or {})))
        args = wf.build_parser().parse_args(
            ['config-audit', '--scan', self.scan, *argv])
        sent = []

        def gh_graphql(query, **fields):
            if 'issues(states:OPEN' in query:
                # `fetch_open_issue_state` — the open issues' labels and
                # sub-issues. Nothing here asks about a board card any more.
                sent.append('open-issues')
                return True, {'repository': {'issues': {
                    'pageInfo': {'hasNextPage': False, 'endCursor': None},
                    'nodes': [{'number': n, 'title': 'issue %d' % n,
                               'state': 'OPEN', 'issueType': None,
                               'subIssues': {'nodes': []},
                               'labels': {'nodes': [{'name': name}
                                                    for name in names]}}
                              for n, names in labelled]}}}, ''
            sent.append('repo')
            return True, {'repository': {'labels': {
                'pageInfo': {'hasNextPage': False, 'endCursor': None},
                'nodes': [{'name': n} for n
                          in (self._LABELS if labels is None else labels)]}}}, ''

        def gh_graphql_partial(query, **fields):
            sent.append('pins')
            if not pins_ok:
                return None, [{'message': 'forbidden'}], 'boom'
            nodes = [{'name': t['name'], 'isEnabled': t['enabled'],
                      'pinnedFields': [{'name': n} for n in t['pinned']]}
                     for t in (types if types is not None
                               else [{'name': 'User Story', 'enabled': True,
                                      'pinned': self._PINNED}])]
            return {'organization': {'issueTypes': {'nodes': nodes}}}, [], ''

        with mock.patch.object(wf, 'load_config', lambda: (True, cfg, '')), \
                mock.patch.object(wf, 'repo_root', lambda: self.dir), \
                mock.patch.object(wf, 'resolve_org_capabilities',
                                  lambda cfg, refresh=False, root=None, **_:
                                  (True, caps or _APPLY_CAPS, '')), \
                mock.patch.object(wf, 'gh_graphql', gh_graphql), \
                mock.patch.object(wf, 'gh_graphql_partial', gh_graphql_partial), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(wf.cmd_config_audit, args)
        return code, payload, sent

    def _checks(self, payload):
        return [f['check'] for f in payload['findings']]

    # ── the clean case ───────────────────────────────────────────────────────

    def test_a_configured_project_passes(self):
        code, payload, _ = self._run()
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual(payload['findings'], [])

    def test_the_clean_case_says_what_it_compared(self):
        _, payload, _ = self._run()
        for check in ('config-section', 'label-reference', 'config-label',
                      'label-drift', 'field-unmapped', 'field-unpinned'):
            self.assertIn(check, payload['checked'])

    # ── the four failures ────────────────────────────────────────────────────

    def test_a_missing_section_fails_the_run(self):
        code, payload, _ = self._run(
            sections=[s for s in self._SECTIONS if s != 'Issue Types & Fields'])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(payload['status'], 'drift')
        self.assertEqual(self._checks(payload), ['config-section'])

    def test_a_call_site_applying_a_retired_label_fails_the_run(self):
        """The named case: `set-selection.md` still applying `status-ready`."""
        self._write_instruction(
            'set-selection.md',
            'Mark it ready:\n\n    gh issue edit $n --add-label status-ready\n')
        code, payload, _ = self._run(labels=['status-in-progress'] + self._REVIEW)
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['label-missing'])
        self.assertIn('set-selection.md', payload['findings'][0]['detail'])

    def test_a_plugin_on_another_drive_still_completes(self):
        """#374: the plugin cache on `C:`, the project on `Z:`.

        Windows `relpath` raises across drives. The fake gives every path
        under the plugin a `C:` drive and the project a `Z:` one, then asks
        `ntpath` itself, so the test raises the real error on Linux CI too.
        """
        import ntpath
        real = os.path.relpath

        def cross_drive(path, start=os.curdir):
            if os.path.abspath(path).startswith(self.scan + os.sep) \
                    and not os.path.abspath(start).startswith(self.scan):
                return ntpath.relpath('C:\\plugin\\x.md', 'Z:\\project')
            return real(path, start)

        self._write_instruction(
            'set-selection.md',
            'Mark it ready:\n\n    gh issue edit $n --add-label status-ready\n')
        with mock.patch('os.path.relpath', cross_drive):
            code, payload, _ = self._run(
                labels=['status-in-progress'] + self._REVIEW)
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['label-missing'])
        shown = os.path.join(self.scan, 'set-selection.md').replace(os.sep, '/')
        self.assertIn(shown, payload['findings'][0]['detail'])

    def test_a_configured_label_the_repo_lacks_fails_the_run(self):
        code, payload, _ = self._run(
            cfg_over={'labels': {'claude-ready': 'claude-ready'}})
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertIn('config-label', self._checks(payload))

    def test_an_unpinned_mandatory_field_fails_the_run(self):
        code, payload, _ = self._run(types=[
            {'name': 'User Story', 'enabled': True,
             'pinned': ['Priority', 'Effort', 'Classification', 'Stage']}])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['field-unpinned'])
        self.assertIn('Ownership', payload['findings'][0]['detail'])

    def test_a_mandatory_field_the_org_never_created_is_reported_once(self):
        """A field nobody has created cannot be pinned to anything, so the
        answer is one `field-absent` naming the field rather than one
        `field-unpinned` per issue type saying nothing about the org.

        This used to be a clean run. It is critical since 10.0.0, because the
        picker reads the five mandatory fields and nothing else: an org missing
        one cannot rank, size, classify or route an issue, and staying silent
        about it is how this repository ran for weeks with no `Ownership`.
        """
        caps = dict(_APPLY_CAPS, field_map={
            n: m for n, m in _APPLY_CAPS['field_map'].items() if n != 'Ownership'})
        code, payload, _ = self._run(caps=caps, types=[
            {'name': 'User Story', 'enabled': True,
             'pinned': ['Priority', 'Effort', 'Classification', 'Origin',
                        'Stage']}])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['field-absent'])
        self.assertIn('Ownership', payload['findings'][0]['detail'])

    # ── the warnings ─────────────────────────────────────────────────────────

    def test_pin_asymmetry_warns_without_failing_the_run(self):
        """A field one type carries and another does not. Soft, not an error."""
        code, payload, _ = self._run(types=[
            {'name': 'User Story', 'enabled': True,
             'pinned': self._PINNED + ['Team']},
            {'name': 'Epic', 'enabled': True, 'pinned': self._PINNED}])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(self._checks(payload), ['pin-asymmetry'])

    def test_a_status_label_the_map_still_claims_is_deprecated(self):
        """`label-unmapped` used to fail the run here, because a purpose key
        the repo carried under another name left `pick` filtering on a default
        that matched nothing.

        No label reaches a filter since 10.0.0, so a map row for a retired
        label costs nothing but confusion: it is a warning naming the row, and
        the run passes. The repo carries the label too, so this is the map
        being stale rather than the label being missing.
        """
        code, payload, _ = self._run(
            labels=self._LABELS + ['status-non-code'],
            cfg_over={'labels': {'status-non-code': 'status-non-code'}})
        self.assertEqual(self._checks(payload), ['label-deprecated'])
        self.assertIn('status-non-code', payload['findings'][0]['detail'])
        self.assertEqual(code, wf.EXIT_OK)

    def test_a_deprecation_never_asks_anyone_to_delete_a_live_label(self):
        """Deleting a label removes it from every issue that carries it, which
        is history nobody asked to lose. The fix text says to drop the map
        row."""
        _, payload, _ = self._run(
            labels=self._LABELS + ['status-non-code'],
            cfg_over={'labels': {'status-non-code': 'status-non-code'}})
        fix = payload['findings'][0]['fix'].lower()
        self.assertIn('label map', fix)
        self.assertIn('the labels themselves can stay', fix)

    def test_label_drift_warns_without_failing_the_run(self):
        code, payload, _ = self._run(
            labels=self._LABELS + ['type:bug', 'type-feature', 'type:feature'])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(set(self._checks(payload)), {'label-drift'})
        self.assertEqual(payload['summary']['warning'], 2)

    def test_an_unmapped_org_field_warns(self):
        caps = dict(_APPLY_CAPS, field_map=dict(_APPLY_CAPS['field_map'],
                                                **{'Team': {}}))
        code, payload, _ = self._run(caps=caps)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('field-unmapped', self._checks(payload))

    # ── the Stage field ──────────────────────────────────────────────────────

    def test_an_org_with_no_stage_field_fails_the_run(self):
        """Every transition writes `Stage`. With no such field nothing records
        whether an issue is in progress, blocked or done, so a second agent
        picks up work already underway."""
        caps = dict(_APPLY_CAPS, field_map={
            n: m for n, m in _APPLY_CAPS['field_map'].items() if n != 'Stage'})
        code, payload, _ = self._run(caps=caps, types=[
            {'name': 'User Story', 'enabled': True,
             'pinned': [n for n in self._PINNED if n != 'Stage']}])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['stage-absent'])
        self.assertIn('Stage', payload['findings'][0]['detail'])

    def test_a_stage_field_missing_an_option_fails_the_run(self):
        """A transition to an option the field does not have fails at GitHub,
        and the issue keeps whatever stage it had — which for a claim is the
        pool."""
        options = {n: i for n, i in _STAGE_META['options'].items()
                   if n != 'In Review'}
        caps = dict(_APPLY_CAPS, field_map=dict(
            _APPLY_CAPS['field_map'],
            **{'Stage': dict(_STAGE_META, options=options)}))
        code, payload, _ = self._run(caps=caps)
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['stage-options'])
        self.assertIn('In Review', payload['findings'][0]['detail'])

    def test_an_unpinned_stage_field_fails_the_run(self):
        """A value on an unpinned field is invisible on the issue form, so
        nobody can see the state the workflow is writing."""
        code, payload, _ = self._run(types=[
            {'name': 'User Story', 'enabled': True,
             'pinned': [n for n in self._PINNED if n != 'Stage']}])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['field-unpinned'])
        self.assertIn('Stage', payload['findings'][0]['detail'])

    def test_the_stage_checks_are_named_in_a_clean_run(self):
        _, payload, _ = self._run()
        for check in ('stage-absent', 'stage-options'):
            self.assertIn(check, payload['checked'])

    def test_unreadable_pinning_is_reported_rather_than_assumed_correct(self):
        """Not knowing is not the same as being fine."""
        code, payload, _ = self._run(pins_ok=False)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(self._checks(payload), ['pin-unknown'])
        self.assertIn('field-unpinned', payload['skipped'])

    # ── what it costs, and what it refuses ───────────────────────────────────

    def test_the_api_checks_cost_three_round_trips(self):
        """Preflight runs at the top of every session, so this is a budget.

        The repo's labels are one query, one walk of the open issues answers
        both the retired-label and the finished-container check, and the
        issue-type pins are the third.
        """
        _, _, sent = self._run()
        self.assertEqual(sent, ['repo', 'open-issues', 'pins'])

    def test_an_open_issue_still_carrying_a_retired_label_is_reported(self):
        """How an existing backlog migrates: no label decides anything any
        more, so one left on an issue only misleads the person reading it."""
        code, payload, _ = self._run(labelled=[(164, ['status-blocked'])])
        self.assertEqual(self._checks(payload), ['label-retired'])
        self.assertIn('#164', payload['findings'][0]['detail'])
        self.assertEqual(code, wf.EXIT_OK)

    def test_a_backlog_carrying_no_retired_label_is_clean(self):
        code, payload, _ = self._run()
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('label-retired', payload['checked'])

    def test_offline_runs_the_checks_that_need_no_network(self):
        def explode(*a, **k):
            raise AssertionError('--offline must not touch the network')

        with mock.patch.object(wf, 'gh_graphql', explode):
            code, payload, _ = self._run(
                sections=[s for s in self._SECTIONS if s != 'Branch Convention'],
                argv=['--offline'])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['config-section'])
        # The instruction-file scan reads local files only, so it runs too.
        self.assertEqual(payload['checked'],
                         ['config-section', 'instructions-retired'])

    def test_quiet_keeps_the_exit_code_and_drops_the_detail(self):
        code, payload, _ = self._run(sections=[], argv=['--quiet'])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertNotIn('findings', payload)
        self.assertEqual(payload['summary']['critical'], len(self._SECTIONS))

    def test_a_denied_capability_refuses_rather_than_reporting_a_clean_org(self):
        code, payload, _ = self._run(
            caps=dict(_APPLY_CAPS, denied=['organization.issueFields']))
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(payload['status'], 'no-capabilities')

    def test_a_placeholder_in_an_instruction_file_is_not_a_label(self):
        self._write_instruction(
            'claim.md', 'gh issue edit $n --add-label "{status_ready_label}"\n')
        code, payload, _ = self._run(labels=self._REVIEW)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(self._checks(payload), [])


class _StageHub(object):
    """A recording transport for the `Stage` write, and nothing else.

    Two round trips make one transition: the aliased node-id read, then the
    aliased `setIssueFieldValue`. Both are recorded, so a test can assert the
    option that was written and the issue it was written for rather than only
    the JSON the command reported.
    """

    def __init__(self, missing_field=False, fail=()):
        self.missing_field = missing_field
        self.fail = {int(n) for n in fail}
        self.writes = []      # (issue number, option name), in order
        self.comments = []    # (issue number, body), in order
        self.queries = []
        self.mutations = []

    def caps(self, cfg, refresh=False, root=None):
        field_map = dict(_APPLY_CAPS['field_map'])
        if self.missing_field:
            del field_map['Stage']
        return True, dict(_APPLY_CAPS, field_map=field_map), ''

    def gh_graphql(self, query, **fields):
        self.queries.append(query)
        numbers = re.findall(r'n(\d+): issue\(number:\d+\)', query)
        if numbers:
            return True, {'repository': {'n%s' % n: {'id': 'I_%s' % n,
                                                     'number': int(n)}
                                         for n in numbers}}, ''
        # Anything else this run happens to ask for is not what is under test
        # here, and answering it wrongly is safer than raising: the command
        # reports the failure and the assertions below stay about the write.
        return False, None, 'not stubbed'

    def graphql_json(self, query, variables):
        self.mutations.append(query)
        data, errors = {}, []
        for alias in re.findall(r'(c\d+): addComment', query):
            self.comments.append((int(alias[1:]), variables['%s_b' % alias]))
            data[alias] = {'subject': {'id': variables['%s_s' % alias]}}
        for alias in re.findall(r'(s\d+): setIssueFieldValue', query):
            number = int(alias[1:])
            spec = variables['%s_f' % alias][0]
            if spec['fieldId'] != _STAGE_META['id']:
                raise AssertionError('a Stage write named field %s'
                                     % spec['fieldId'])
            if variables['%s_i' % alias] != 'I_%d' % number:
                raise AssertionError('alias %s carried node id %s'
                                     % (alias, variables['%s_i' % alias]))
            if number in self.fail:
                data[alias] = None
                errors.append({'path': [alias], 'message': 'field is read-only'})
                continue
            self.writes.append((number, _STAGE_BY_ID[spec['singleSelectOptionId']]))
            data[alias] = {'issue': {'id': 'I_%d' % number}}
        return 0, json.dumps({'data': data, 'errors': errors}), ''

    @contextlib.contextmanager
    def wired(self, calls=None):
        """Patch every seam a transition touches, and record the `gh` calls."""
        def fake_run(cmd, input_text=None):
            if calls is not None:
                calls.append(list(cmd))
            return 0, '', ''

        with mock.patch.object(wf, 'resolve_org_capabilities', self.caps), \
                mock.patch.object(wf, 'gh_graphql', self.gh_graphql), \
                mock.patch.object(wf, '_graphql_json', self.graphql_json), \
                mock.patch.object(wf, 'run', fake_run), \
                contextlib.redirect_stderr(io.StringIO()):
            yield


class TestStageWrites(unittest.TestCase):
    """`set_stages` itself: what it sends, how it batches, and what it refuses.

    Every transition below goes through this one function, so the shape of the
    mutation is asserted once here rather than in each of them.
    """

    def test_one_write_names_the_field_the_option_and_the_issue(self):
        hub = _StageHub()
        with hub.wired():
            written, message = wf.set_stage(_cfg(), 7, 'In Review')
        self.assertTrue(written, message)
        self.assertEqual(hub.writes, [(7, 'In Review')])
        self.assertEqual(message, 'Stage set to In Review')

    def test_a_purpose_key_names_the_same_option(self):
        hub = _StageHub()
        with hub.wired():
            wf.set_stage(_cfg(), 7, 'stage-in-review')
        self.assertEqual(hub.writes, [(7, 'In Review')])

    def test_the_whole_set_is_two_round_trips_however_many_issues(self):
        """One aliased id read and one aliased mutation, not one pair each."""
        hub = _StageHub()
        wanted = {n: 'Backlog' for n in range(1, wf.STAGE_BATCH + 1)}
        with hub.wired():
            out = wf.set_stages(_cfg(), wanted)
        self.assertEqual(len(hub.queries), 1)
        self.assertEqual(len(hub.mutations), 1)
        self.assertEqual(len(out), wf.STAGE_BATCH)
        self.assertTrue(all(ok for ok, _ in out.values()))

    def test_a_set_past_the_batch_cap_is_split(self):
        hub = _StageHub()
        wanted = {n: 'Backlog' for n in range(1, wf.STAGE_BATCH + 3)}
        with hub.wired():
            wf.set_stages(_cfg(), wanted)
        self.assertEqual(len(hub.mutations), 2)
        self.assertEqual(len(hub.writes), wf.STAGE_BATCH + 2)

    def test_one_refused_write_does_not_cost_the_others_theirs(self):
        hub = _StageHub(fail=[2])
        with hub.wired():
            out = wf.set_stages(_cfg(), {1: 'Backlog', 2: 'Backlog',
                                         3: 'Backlog'})
        self.assertEqual([n for n, _ in hub.writes], [1, 3])
        self.assertFalse(out[2][0])
        self.assertIn('read-only', out[2][1])
        self.assertTrue(out[1][0])

    def test_an_org_with_no_stage_field_says_so_in_one_message(self):
        """So a caller can tell a configuration gap from a failed write
        without parsing the reason."""
        hub = _StageHub(missing_field=True)
        with hub.wired():
            written, message = wf.set_stage(_cfg(), 7, 'Done')
        self.assertFalse(written)
        self.assertEqual(message, wf.NO_STAGE_FIELD)
        self.assertEqual(hub.mutations, [])

    def test_a_value_that_is_not_a_stage_never_reaches_github(self):
        hub = _StageHub()
        with hub.wired():
            written, message = wf.set_stage(_cfg(), 7, 'Ready')
        self.assertFalse(written)
        self.assertIn("'Ready' is not a stage", message)
        self.assertEqual(hub.mutations, [])

    def test_an_issue_whose_node_id_never_came_back_is_refused_not_written(self):
        """`resolve_issue_ids` reports nothing when the id query fails or is
        refused, so this is also what an unauthorised read looks like."""
        hub = _StageHub()
        with hub.wired(), mock.patch.object(wf, 'resolve_issue_ids',
                                            lambda cfg, numbers: {1: 'I_1'}):
            out = wf.set_stages(_cfg(), {1: 'Backlog', 2: 'Backlog'})
        self.assertTrue(out[1][0])
        self.assertFalse(out[2][0])
        self.assertEqual(out[2][1], 'could not read the issue node id')
        self.assertEqual([n for n, _ in hub.writes], [1])

    def test_an_option_spelled_in_another_case_is_still_written(self):
        """`stage_findings` accepts the org's own casing, so a write must too."""
        hub = _StageHub()
        lower = {n.lower(): i for n, i in _STAGE_META['options'].items()}
        with hub.wired(), mock.patch.dict(_STAGE_META, {'options': lower},
                                          clear=False):
            written, message = wf.set_stage(_cfg(), 7, 'Backlog')
        self.assertTrue(written, message)
        self.assertEqual(hub.writes, [(7, 'Backlog')])


class TestStageTransitions(unittest.TestCase):
    """Every transition the workflow makes, against the recorded transport.

    One issue's state is one field value, so each of these is one mutation
    naming one option — and the test asserts the mutation, not only the JSON
    the command reported afterwards.
    """

    def test_a_claim_sets_the_issue_to_in_progress(self):
        hub, calls = _StageHub(), []
        with hub.wired(calls):
            wf.apply_in_progress(_cfg(), {'number': 7, 'labels': []})
        self.assertEqual(hub.writes, [(7, 'In Progress')])
        # The other half of taking ownership, and the only `gh` call.
        joined = ' '.join(' '.join(c) for c in calls)
        self.assertIn('--add-assignee @me', joined)
        self.assertNotIn('--add-label', joined)

    def test_a_claim_reuses_the_node_id_the_pool_read(self):
        """The pool read already holds the node id, so the claim writes the
        `Stage` without reading it again, and leaves the result on the issue
        so `finish_pick` does not write it a second time."""
        hub, calls = _StageHub(), []
        issue = {'number': 7, 'id': 'I_7', 'labels': []}
        with hub.wired(calls):
            wf.apply_in_progress(_cfg(), issue)
        self.assertEqual(hub.writes, [(7, 'In Progress')])
        self.assertFalse([q for q in hub.queries if 'issue(number:' in q])
        self.assertTrue(issue['_stage_result'][0], issue['_stage_result'])

    def test_giving_a_claim_back_returns_the_issue_to_the_pool(self):
        hub, calls = _StageHub(), []
        with hub.wired(calls):
            restored, _ = wf.revert_in_progress(_cfg(), 7)
        self.assertTrue(restored)
        self.assertEqual(hub.writes, [(7, 'Backlog')])
        self.assertIn('--remove-assignee @me',
                      ' '.join(' '.join(c) for c in calls))

    def test_an_open_blocked_by_edge_sets_the_issue_to_blocked(self):
        hub, calls = _StageHub(), []
        with hub.wired(calls):
            written, _ = wf.mark_blocked(_cfg(), {'number': 7}, '#9')
        self.assertTrue(written)
        self.assertEqual(hub.writes, [(7, 'Blocked')])
        body = [c for c in calls if 'comment' in c][0][-1]
        self.assertIn('#9', body)

    def test_a_pull_request_hands_its_issues_to_in_review(self):
        hub, calls = _StageHub(), []
        args = wf.build_parser().parse_args(['handoff', '--pr', '7',
                                             '--issue', '3'])
        with hub.wired(calls), \
                mock.patch.object(wf, 'prepare_cfg', lambda: _cfg()), \
                mock.patch.object(wf, 'repo_root', lambda: tempfile.mkdtemp()):
            code, payload = _capture(args.func, args)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.writes, [(3, 'In Review')])
        self.assertIn('#3 In Review', payload['reason'])

    def test_a_merge_settles_its_issues_as_done(self):
        hub, calls = _StageHub(), []

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            if cmd[:3] == ['gh', 'pr', 'view']:
                return 0, json.dumps({
                    'number': 50, 'state': 'MERGED',
                    'mergedAt': '2026-09-10T00:00:00Z', 'baseRefName': 'main',
                    'closingIssuesReferences': [{'number': 5}]}), ''
            return _settle_graphql(cmd, input_text) or (0, '', '')

        def graphql_json(query, variables):
            # The close goes out as its own mutation; only the `Stage` write
            # is the hub's to check.
            if 'closeIssue' in query:
                return _settle_graphql(['gh', 'api', 'graphql'],
                                       json.dumps({'query': query}))
            return hub.graphql_json(query, variables)

        args = wf.build_parser().parse_args(['post-merge', '--pr', '50',
                                             '--no-unblock'])
        with hub.wired(), \
                mock.patch.object(wf, 'run', fake_run), \
                mock.patch.object(wf, '_graphql_json', graphql_json), \
                mock.patch.object(wf, 'check_environment', lambda: None), \
                mock.patch.object(wf, 'load_config', lambda: (True, _cfg(), '')), \
                mock.patch.object(wf, 'close_finished_ancestors',
                                  lambda cfg, numbers: ([], [])):
            code, payload = _capture(args.func, args)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(hub.writes, [(5, 'Done')])
        self.assertEqual(payload['settled'], [5])

    def test_an_unblock_returns_a_released_issue_to_backlog(self):
        hub, calls = _StageHub(), []
        with hub.wired(calls):
            result = wf.release_issue(_cfg(), {'number': 1313, 'id': 'I_1313',
                                               'title': 'Device pass'}, [1311])
        self.assertEqual(hub.writes, [(1313, 'Backlog')])
        self.assertTrue(result['stage_set'])
        # The comment goes out as a mutation on the node the read held.
        self.assertEqual([n for n, _b in hub.comments], [1313])
        self.assertIn('#1311', hub.comments[0][1])
        self.assertFalse([c for c in calls if 'comment' in c])

    def test_non_code_ownership_moves_an_issue_out_of_blocked_without_releasing_it(self):
        """Non-code, never Backlog: no dependency closing will make a code
        agent able to do the work, so it must not pass through the pool."""
        hub, calls = _StageHub(), []
        with hub.wired(calls):
            result = wf.rescope_issue(_cfg(), {'number': 1368, 'id': 'I_1368',
                                               'title': 't'}, 'human')
        self.assertEqual(hub.writes, [(1368, 'Non-code')])
        self.assertEqual(result['stage'], 'Non-code')
        self.assertIn('Non-code', hub.comments[0][1])

    def test_a_resolved_issue_is_closed_and_set_to_done(self):
        hub, calls = _StageHub(), []
        with hub.wired(calls):
            written, _ = wf.close_resolved(_cfg(), {'number': 7, 'labels': []}, 42)
        self.assertTrue(written)
        self.assertEqual(hub.writes, [(7, 'Done')])
        self.assertTrue(any(c[:3] == ['gh', 'issue', 'close'] for c in calls))

    def test_a_failed_transition_is_reported_rather_than_swallowed(self):
        """`Stage` is the state, so an issue whose write failed keeps the one
        it had — for a claim, that is the pool, and the next run picks it up
        again."""
        hub, calls = _StageHub(fail=[7]), []
        with hub.wired(calls):
            written, message = wf.mark_blocked(_cfg(), {'number': 7}, '#9')
        self.assertFalse(written)
        self.assertIn('read-only', message)
        self.assertEqual(hub.writes, [])


class TestUnblockSweep(unittest.TestCase):
    """`wf unblock`: release what the edges say is free, report the rest."""

    RELEASED = (1313, 'Device pass', [{'number': 1311, 'state': 'CLOSED'}])
    HELD = (1124, 'Create the account at sign-in',
            [{'number': 979, 'state': 'OPEN'},
             {'number': 1311, 'state': 'CLOSED'}])
    NO_EDGES = (1084, 'Open a bank account', [])
    # Human work whose only blocker has closed. Under the old rule this was
    # released into the code agent's pool; it is a device pass, so no agent can
    # do it whatever its edges say.
    SCOPED = (1368, '[Manual] Device pass on iOS',
              [{'number': 1362, 'state': 'CLOSED'}])

    def _sweep(self, issues, calls, dry_run=False, deliveries=None,
               ownership=None, moves=None, queries=None):
        """Drive `unblock_scan` over `issues` with every network call stubbed.

        Each entry is `(number, title, blocked_by)`, laid out the way the
        open-issue query returns it: the sweep reads the issues whose `Stage`
        is Blocked, so a fixture that hands it a search result or a board page
        would be testing a path that no longer exists.
        """
        nodes = [_open_issue(n, stage='Blocked', edges=list(edges))
                 for n, _t, edges in issues]
        for node, (_n, title, _e) in zip(nodes, issues):
            node['title'] = title
        owned = {n: 'Code agent' for n, _t, _e in issues}
        owned.update(ownership or {})

        def fake_graphql(query, **fields):
            if queries is not None:
                queries.append(query)
            return True, _open_issue_page(nodes), ''

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            return 0, '', ''

        def fake_stages(cfg, wanted, ids=None, extra=None):
            for number in sorted(wanted):
                (moves if moves is not None else []).append((number, wanted[number]))
            return {n: (True, 'Stage set to %s' % s) for n, s in wanted.items()}

        def fake_comments(comments):
            # Recorded beside the `gh` calls, in the shape the assertions below
            # read: the word, the issue, and the body last.
            for number in sorted(comments):
                calls.append(['comment', number, comments[number][1]])
            return {n: (True, 'commented') for n in comments}

        with mock.patch.object(wf, 'gh_graphql', fake_graphql), \
                mock.patch.object(wf, 'run', fake_run), \
                mock.patch.object(wf, 'fetch_issue_facets',
                                  lambda *a, **k: (True, _facets(
                                      ownership=owned), '')), \
                mock.patch.object(wf, 'blocker_deliveries',
                                  lambda *a, **k: deliveries or {}), \
                mock.patch.object(wf, 'set_stages', fake_stages), \
                mock.patch.object(wf, 'add_comments', fake_comments):
            return wf.unblock_scan(_cfg(), dry_run=dry_run)

    def test_the_sweep_reads_the_stage_field_not_a_label_and_not_a_board(self):
        """The reason the sweep can be trusted at all.

        It searched for `status-blocked` until 10.0.0 and read a board column
        until 12.0.0, and either could disagree with the other record of the
        same fact. One field holds one value per issue, so there is one answer.
        """
        queries = []
        self._sweep([self.RELEASED], [], queries=queries)
        self.assertTrue(queries)
        self.assertFalse([q for q in queries if 'search(' in q])
        self.assertFalse([q for q in queries if 'ProjectV2' in q])
        self.assertIn('states:OPEN', queries[0])
        self.assertIn('blockedBy', queries[0])

    def test_an_issue_whose_blockers_all_closed_is_released(self):
        moves = []
        report = self._sweep([self.RELEASED], [], moves=moves)
        self.assertEqual([r['issue'] for r in report['released']], [1313])
        self.assertEqual(report['released'][0]['closed_blockers'], [1311])
        self.assertTrue(report['released'][0]['stage_set'])
        self.assertEqual(moves, [(1313, 'Backlog')])

    def test_the_release_is_the_write_into_the_pool(self):
        """Backlog is the pick pool, so arriving there *is* being released.

        There is no second write for the two to disagree about, which is what
        the label version could never promise: an issue could carry no
        `status-blocked` label and still be out of the pool, with nothing to
        notice it.
        """
        moves = []
        self._sweep([self.RELEASED], [], moves=moves)
        self.assertEqual(moves, [(1313, 'Backlog')])

    def test_a_release_says_on_the_issue_why_the_card_moved(self):
        """A bare move reads to the next agent as damage to repair, and one
        repaired it two minutes later. The comment is what stops that."""
        calls = []
        self._sweep([self.RELEASED], calls)
        comments = [c for c in calls if 'comment' in c]
        self.assertEqual(len(comments), 1)
        body = comments[0][-1]
        self.assertIn('#1311', body)
        self.assertIn('on purpose', body)

    def test_an_issue_with_one_open_blocker_is_held_and_untouched(self):
        calls, moves = [], []
        report = self._sweep([self.HELD], calls, moves=moves)
        self.assertEqual(report['released'], [])
        self.assertEqual(report['held'][0]['open_blockers'], [979])
        self.assertEqual(report['held'][0]['closed_blockers'], [1311])
        self.assertEqual(moves, [])
        self.assertFalse([c for c in calls if 'edit' in c or 'comment' in c])

    def test_an_issue_with_no_edges_is_never_released(self):
        """The safety rule, at the level that matters: the manual backlog is
        blocked on bank accounts and device passes, not on issues."""
        calls, moves = [], []
        report = self._sweep([self.NO_EDGES], calls, moves=moves)
        self.assertEqual(report['released'], [])
        self.assertEqual(report['held'], [])
        self.assertEqual(report['no_edges'], {'count': 1, 'issues': [1084]})
        self.assertEqual(calls, [])
        self.assertEqual(moves, [])

    def test_an_issue_nobody_owns_is_held_and_named(self):
        """The sweep will not decide an unowned issue is safe for a code agent.

        Same rule the picker follows, and the same reason: `Ownership` is the
        only thing that says whether a job needs a phone in someone's hand.
        Held rather than dropped, because a repository with unowned issues has
        a configuration problem the report should name.
        """
        moves = []
        report = self._sweep([self.RELEASED], [], ownership={1313: None},
                             moves=moves)
        self.assertEqual(report['released'], [])
        self.assertEqual(report['unowned'],
                         [{'issue': 1313, 'title': 'Device pass'}])
        self.assertEqual(moves, [])

    def test_scoped_work_is_set_to_the_non_code_stage_not_released(self):
        """The bug this stage exists to close. Both issues the first real sweep
        would have released were `[Manual]` device-pass work whose blockers
        happened to close."""
        moves = []
        report = self._sweep([self.SCOPED], [], ownership={1368: 'Human'},
                             moves=moves)
        self.assertEqual(report['released'], [])
        self.assertEqual([r['issue'] for r in report['rescoped']], [1368])
        self.assertEqual(report['rescoped'][0]['scope'], 'human')
        self.assertEqual(report['rescoped'][0]['stage'], 'Non-code')
        self.assertEqual(moves, [(1368, 'Non-code')])

    def test_a_rescope_says_on_the_issue_what_changed_and_what_did_not(self):
        calls = []
        self._sweep([self.SCOPED], calls, ownership={1368: 'Human'})
        body = [c for c in calls if 'comment' in c][0][-1]
        self.assertIn('Non-code', body)
        self.assertIn('Nothing about the work has changed', body)

    def test_a_dry_run_reports_a_rescope_without_writing_it(self):
        calls, moves = [], []
        report = self._sweep([self.SCOPED], calls, dry_run=True,
                             ownership={1368: 'Human'}, moves=moves)
        self.assertTrue(report['rescoped'][0]['dry_run'])
        self.assertEqual(calls, [])
        self.assertEqual(moves, [])

    def test_a_dry_run_reports_the_same_release_and_writes_nothing(self):
        calls, moves = [], []
        report = self._sweep([self.RELEASED], calls, dry_run=True, moves=moves)
        self.assertEqual([r['issue'] for r in report['released']], [1313])
        self.assertTrue(report['released'][0]['dry_run'])
        self.assertEqual(calls, [])
        self.assertEqual(moves, [])

    def test_a_held_issue_whose_blocker_just_shipped_is_reported_as_partial(self):
        report = self._sweep(
            [self.HELD], [],
            deliveries={979: {'number': 1372, 'merged_at': '2026-09-09T09:31:43Z'}})
        self.assertEqual(report['partials'],
                         [{'issue': 1124, 'title': 'Create the account at sign-in',
                           'deliveries': [{'blocker': 979, 'merged_pr': 1372,
                                           'merged_at': '2026-09-09T09:31:43Z'}]}])

    def test_a_held_issue_with_no_recent_delivery_is_not_a_partial(self):
        report = self._sweep([self.HELD], [])
        self.assertEqual(report['partials'], [])

    def test_the_scan_reports_everything_it_looked_at(self):
        report = self._sweep(
            [self.RELEASED, self.HELD, self.NO_EDGES, self.SCOPED], [],
            ownership={1368: 'Human'})
        self.assertEqual(report['scanned'], 4)
        self.assertEqual(len(report['released']), 1)
        self.assertEqual(len(report['held']), 1)
        self.assertEqual(len(report['rescoped']), 1)
        self.assertEqual(report['no_edges']['count'], 1)


class TestMarkBlocked(unittest.TestCase):
    """Returning an issue to blocked writes its `Stage`, and that is the act.

    The state of an issue is one field value, and until 10.0.0 it was also
    given a `status-blocked` label to agree with. Two records of one fact is
    one record too many: an issue In Progress carrying a blocked label is two
    answers, and the one a human reads is the wrong one.
    """

    def _mark(self):
        calls, moves = [], []
        with mock.patch.object(wf, 'run',
                               lambda c, input_text=None:
                               (calls.append(list(c)), (0, '', ''))[1]), \
                mock.patch.object(wf, 'set_stage',
                                  lambda cfg, number, stage, node_id=None:
                                  (moves.append((number, stage)), (True, ''))[1]):
            wf.mark_blocked(_cfg(), {'number': 7}, '#9')
        return calls, moves

    def test_the_stage_is_set_to_blocked(self):
        _calls, moves = self._mark()
        self.assertEqual(moves, [(7, 'Blocked')])

    def test_the_claim_is_given_back(self):
        """The issue is nobody's again, which is what puts it back in reach of
        the sweep that releases it when its dependency closes."""
        calls, _moves = self._mark()
        joined = ' '.join(' '.join(c) for c in calls)
        self.assertIn('--remove-assignee @me', joined)

    def test_no_label_is_written(self):
        calls, _moves = self._mark()
        joined = ' '.join(' '.join(c) for c in calls)
        self.assertNotIn('--add-label', joined)

    def test_the_issue_says_what_it_is_waiting_for(self):
        calls, _moves = self._mark()
        body = [c for c in calls if 'comment' in c][0][-1]
        self.assertIn('#9', body)


# An open area epic, as a version before 19.0.0 left one: an `Epic` whose
# `Stage` is `Area`. Only the tests about moving off them put it in a
# repository.
_AREA_EPIC_NODE = {'number': 900, 'title': 'Area: Reading', 'state': 'OPEN',
                   'issueType': {'name': 'Epic'}, 'subIssues': {'nodes': []},
                   'labels': {'nodes': []},
                   'issueFieldValues': {'nodes': [
                       {'field': {'name': 'Stage'}, 'name': 'Area'}]}}


class TestPreflight(unittest.TestCase):
    """The one gate every workflow command runs first.

    It used to be shell blocks inside `skills/preflight/SKILL.md` plus a
    separate `config-audit`, which is two implementations of one question and
    they disagreed about what counted as critical. These tests pin the answer.
    """

    _CONFIG = '\n'.join([
        '# Project', '',
        '## Identity', '', '| org | acme |', '| repo | widgets |', '',
        '## Package Manager', '', 'pnpm', '',
        '## Quality Gate', '', '```bash', 'pnpm test', '```', '',
        '## Branch Convention', '', '```', 'feature/{number}/{short-desc}', '```', '',
        '## Label Map', '', '| Purpose | Label |', '| --- | --- |',
        '| claude-authored | `claude-authored` |', '',
        '## Issue Types & Fields', '', '| type-capable | yes |', '',
        # What is left of the board section since 12.0.0: the project's own id,
        # and no Status field or column table, because nothing writes to a card.
        '## Project Board', '', '| project-node-id | PVT_1 |',
        '| project-title | Board |', ''])

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.scan = os.path.join(self.dir, 'plugin')
        os.makedirs(self.scan)
        self._write('ClaudeProject.md', self._CONFIG)
        self._write('CLAUDE.md', '# Repo\n\nSee ClaudeProject.md.\n')

    def _write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        return path

    def _read(self, name):
        with open(os.path.join(self.dir, name), encoding='utf-8') as fh:
            return fh.read()

    # ── finished containers (#240) ───────────────────────────────────────────

    def test_a_finished_container_is_a_warning_the_fix_can_repair(self):
        _, payload, _ = self._run(finished=[40])
        found = [f for f in payload['findings'] if f['check'] == 'container-finished']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['level'], wf_core.WARNING)
        self.assertIn('#40', found[0]['detail'])
        self.assertTrue(found[0]['auto'])

    def test_fix_closes_a_finished_container_as_completed(self):
        _, payload, calls = self._run(['--fix'], finished=[40])
        closes = [c for c in calls if c[:3] == ['gh', 'issue', 'close']]
        self.assertEqual(len(closes), 1)
        self.assertIn('40', closes[0])
        self.assertIn('completed', closes[0])
        self.assertTrue(any('#40' in line for line in payload['fixed']))

    # ── the areas table (#391) ───────────────────────────────────────────────

    def _areas_finding(self, payload):
        found = [f for f in payload['findings'] if f['check'] == 'areas-table']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['level'], wf_core.WARNING)
        self.assertFalse(found[0]['auto'])
        return found[0]

    def test_no_table_and_area_epics_warns_and_names_the_move_command(self):
        code, payload, _ = self._run(areas=False, legacy_epics=True)
        self.assertEqual(code, wf.EXIT_OK)
        found = self._areas_finding(payload)
        self.assertIn('#900', found['detail'])
        self.assertIn('wf area-backfill', found['fix'])
        self.assertIn('references/area-epics.md', found['fix'])
        self.assertIn('areas-table', payload['checked'])

    def test_no_table_and_no_area_epics_passes_with_areas_off(self):
        """#421: areas are opt-in, so no table on its own blocks nothing."""
        code, payload, _ = self._run(areas=False)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertNotIn('areas-table', [f['check'] for f in payload['findings']])
        self.assertIn('areas-table', payload['checked'])

    def test_fix_does_not_write_the_table(self):
        """Which areas exist is the project's decision, so `--fix` leaves it."""
        before = self._read('ClaudeProject.md')
        code, payload, _ = self._run(['--fix'], areas=False, legacy_epics=True)
        self.assertEqual(code, wf.EXIT_OK)
        self._areas_finding(payload)
        self.assertEqual(self._read('ClaudeProject.md'), before)

    def test_a_table_answers_the_check_with_area_epics_still_open(self):
        """Mid-move: the table is written and the epics are not closed yet."""
        code, payload, _ = self._run(legacy_epics=True)
        self.assertEqual(code, wf.EXIT_OK)
        self.assertNotIn('areas-table', [f['check'] for f in payload['findings']])

    def test_offline_skips_the_areas_check(self):
        _, payload, _ = self._run(['--offline'], areas=False)
        self.assertIn('areas-table', payload['skipped'])

    def test_the_fix_sweep_does_not_close_an_epic_still_marked_area(self):
        """Closing it writes `Done` over `Area`, and the move finds an area
        epic by that stage, so the sweep leaves it for `area-backfill`."""
        legacy = dict(_AREA_EPIC_NODE,
                      subIssues={'nodes': [{'number': 901, 'state': 'CLOSED'}]})
        with mock.patch.dict(globals(), {'_AREA_EPIC_NODE': legacy}):
            _, payload, calls = self._run(['--fix'], legacy_epics=True)
        self.assertEqual([f for f in payload['findings']
                          if f['check'] == 'container-finished'], [])
        self.assertEqual([c for c in calls
                          if c[:3] == ['gh', 'issue', 'close']], [])

    def test_the_container_reads_carry_the_stage(self):
        self.assertIn('issueFieldValues', wf._chain_selection(1))
        node = wf._container_node({'number': 1, 'issueFieldValues': {'nodes': [
            {'field': {'name': 'Stage'}, 'name': 'Backlog'}]}})
        self.assertEqual(node['stage'], 'Backlog')

    def test_fix_walks_up_to_an_epic_the_closed_container_finished(self):
        """The same rule as post-merge, so one `--fix` is enough."""
        epic = {'number': 1, 'title': 'e', 'state': 'OPEN', 'type': 'Epic',
                'repo': None, 'children': [{'number': 40, 'state': 'OPEN'}]}
        with mock.patch.object(wf, 'fetch_parent_chains',
                               lambda cfg, numbers: {int(n): (True, [epic], '')
                                                     for n in numbers}):
            _, payload, calls = self._run(['--fix'], finished=[40])
        closed = [c[3] for c in calls if c[:3] == ['gh', 'issue', 'close']]
        self.assertEqual(closed, ['40', '1'])
        self.assertTrue(any('#1' in line for line in payload['fixed']))

    def test_fix_says_when_it_could_not_read_a_parent(self):
        with mock.patch.object(wf, 'fetch_parent_chains',
                               lambda cfg, numbers: {int(n): (False, [], 'HTTP 502')
                                                     for n in numbers}):
            _, payload, _ = self._run(['--fix'], finished=[40])
        self.assertTrue(any('#40' in line for line in payload['fixed']))
        self.assertTrue(any('could not read the parents of #40' in line
                            for line in payload['unfixed']))
        self.assertFalse(any('could not close' in line for line in payload['unfixed']))

    def _run(self, argv=(), env_err=None, finished=(), labelled=(), caps=None,
             drifted=(), stages=None, live_labels=None, areas=True,
             legacy_epics=False):
        args = wf.build_parser().parse_args(
            ['preflight', '--scan', self.scan, *argv])
        if live_labels is None:
            live_labels = list(wf_core.REVIEW_DEFAULT_LABELS.values())
        cfg = _cfg(board={'project_node_id': 'PVT_1', 'project_title': 'Board'},
                   areas=_AREA_TABLE if areas else [])

        def gh_graphql(query, **fields):
            if 'issues(states:OPEN' in query:
                nodes = ([{'number': n, 'title': 't', 'state': 'OPEN',
                           'issueType': None, 'subIssues': {'nodes': []},
                           'labels': {'nodes': [{'name': name}
                                                for name in names]}}
                          for n, names in labelled]
                         # An Epic whose only sub-issue is closed, so it is
                         # finished and nothing else (#240).
                         + [{'number': n, 'title': 'container %d' % n,
                             'state': 'OPEN', 'issueType': {'name': 'Epic'},
                             'subIssues': {'nodes': [
                                 {'number': n + 1, 'state': 'CLOSED'}]},
                             'labels': {'nodes': []}}
                            for n in finished]
                         # An issue reading `Backlog` with somebody on it:
                         # `(number, assigned, [isDraft of each open PR])`.
                         + [{'number': n, 'title': 'drifted %d' % n,
                             'state': 'OPEN', 'issueType': None,
                             'subIssues': {'nodes': []},
                             'labels': {'nodes': []},
                             'assignees': {'nodes': [{'login': 'me'}]
                                           if assigned else []},
                             'closedByPullRequestsReferences': {'nodes': [
                                 {'state': 'OPEN', 'isDraft': d} for d in drafts]},
                             'issueFieldValues': {'nodes': [
                                 {'field': {'name': 'Stage'}, 'name': 'Backlog'}]}}
                            for n, assigned, drafts in drifted]
                         + ([_AREA_EPIC_NODE] if legacy_epics else []))
                return True, {'repository': {'issues': {
                    'pageInfo': {'hasNextPage': False, 'endCursor': None},
                    'nodes': nodes}}}, ''
            return True, {'repository': {'labels': {
                'pageInfo': {'hasNextPage': False, 'endCursor': None},
                'nodes': [{'name': n} for n in live_labels]}}}, ''

        def gh_graphql_partial(query, **fields):
            return {'organization': {'issueTypes': {'nodes': [
                {'name': 'User Story', 'isEnabled': True,
                 'pinnedFields': [{'name': n} for n
                                  in ('Priority', 'Effort', 'Ownership',
                                      'Stage')]}]}}}, [], ''

        calls = []

        def fake_run(cmd, input_text=None):
            calls.append(list(cmd))
            return 0, '{}', ''

        with mock.patch.object(wf, 'load_config',
                               lambda: (True, copy.deepcopy(cfg), '')), \
                mock.patch.object(wf, 'repo_root', lambda: self.dir), \
                mock.patch.object(wf, 'check_environment', lambda: env_err), \
                mock.patch.object(wf, 'resolve_org_capabilities',
                                  lambda cfg, refresh=False, root=None, **_:
                                  (True, caps or _APPLY_CAPS, '')), \
                mock.patch.object(wf, 'gh_graphql', gh_graphql), \
                mock.patch.object(wf, 'gh_graphql_partial', gh_graphql_partial), \
                mock.patch.object(wf, 'set_stage',
                                  return_value=(True, 'Stage set to Done')), \
                mock.patch.object(wf, 'set_stages',
                                  lambda cfg, wanted: (
                                      (stages if stages is not None else []).append(dict(wanted)),
                                      {int(n): (True, '') for n in wanted})[1]), \
                mock.patch.object(wf, 'run', fake_run), \
                contextlib.redirect_stderr(io.StringIO()):
            code, payload = _capture(wf.cmd_preflight, args)
        return code, payload, calls

    # ── stage drift ──────────────────────────────────────────────────────────

    def test_a_backlog_issue_with_an_open_pull_request_is_a_fixable_warning(self):
        code, payload, _ = self._run(drifted=[(12, True, [False])])
        self.assertEqual(code, wf.EXIT_OK)
        found = [f for f in payload['findings'] if f['check'] == 'stage-drift']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['level'], wf_core.WARNING)
        self.assertIn('#12 (should be In Review)', found[0]['detail'])
        self.assertTrue(found[0]['auto'])
        self.assertIn('stage-drift', payload['checked'])

    def test_fix_writes_the_stage_each_issue_belongs_in(self):
        writes = []
        _, payload, _ = self._run(['--fix'], stages=writes,
                                  drifted=[(12, False, [False]),
                                           (13, True, []),
                                           (14, False, [True])])
        self.assertEqual(writes, [{12: 'stage-in-review',
                                   13: 'stage-in-progress',
                                   14: 'stage-in-progress'}])
        self.assertTrue(any('#12 to In Review' in line for line in payload['fixed']))
        self.assertTrue(any('#13 to In Progress' in line for line in payload['fixed']))

    # ── review labels (#275) ─────────────────────────────────────────────────

    def test_fix_creates_a_missing_review_label_without_forcing(self):
        live = [n for n in wf_core.REVIEW_DEFAULT_LABELS.values()
                if n != 'review-failed']
        _, payload, calls = self._run(['--fix'], live_labels=live)
        creates = [c for c in calls if c[:3] == ['gh', 'label', 'create']]
        self.assertEqual([c[3] for c in creates], ['review-failed'])
        self.assertFalse(any('--force' in c for c in creates))
        self.assertTrue(any('review-failed' in line for line in payload['fixed']))

    def test_fix_leaves_a_healthy_backlog_alone(self):
        writes = []
        self._run(['--fix'], stages=writes, finished=[40])
        self.assertEqual(writes, [])

    def _checks(self, payload):
        return [f['check'] for f in payload['findings']]

    # ── the clean case ───────────────────────────────────────────────────────

    def test_a_healthy_project_reports_nothing_and_exits_zero(self):
        code, payload, _ = self._run()
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual(payload['summary']['critical'], 0)
        self.assertEqual(payload['findings'], [])

    def test_the_checks_that_ran_are_named_so_silence_can_be_read(self):
        _, payload, _ = self._run()
        for check in ('gh-auth', 'file-config', 'config-section', 'stage-absent',
                      'stage-options', 'quality-gate', 'claude-md-ref'):
            self.assertIn(check, payload['checked'], check)

    # ── the critical cases ───────────────────────────────────────────────────

    def test_an_unauthenticated_cli_is_critical(self):
        code, payload, _ = self._run(env_err='gh not available')
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(payload['status'], 'blocked')
        self.assertIn('gh-auth', self._checks(payload))

    def test_a_missing_config_file_stops_before_the_network(self):
        os.remove(os.path.join(self.dir, 'ClaudeProject.md'))
        code, payload, calls = self._run()
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertEqual(self._checks(payload), ['file-config'])
        self.assertEqual(calls, [])

    def test_an_org_with_no_stage_field_blocks_every_command(self):
        """No field, nowhere for an issue to record that it is in progress —
        so two agents can take the same story."""
        caps = dict(_APPLY_CAPS, field_map={
            n: m for n, m in _APPLY_CAPS['field_map'].items() if n != 'Stage'})
        code, payload, _ = self._run(caps=caps)
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertIn('stage-absent', self._checks(payload))

    # ── the warning cases ────────────────────────────────────────────────────

    def test_a_surviving_ready_gate_warns_without_blocking(self):
        self._write('ClaudeProject.md',
                    self._CONFIG + '\n## Ready Gate\n\nmode: strict\n')
        code, payload, _ = self._run()
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('config-retired', self._checks(payload))

    def test_an_unfilled_quality_gate_warns(self):
        self._write('ClaudeProject.md',
                    self._CONFIG.replace('pnpm test', '{quality_gate_command}'))
        code, payload, _ = self._run()
        self.assertEqual(code, wf.EXIT_OK)
        self.assertIn('quality-gate', self._checks(payload))

    def test_a_claude_md_that_never_mentions_the_config_warns(self):
        self._write('CLAUDE.md', '# Repo\n\nNothing here.\n')
        _, payload, _ = self._run()
        self.assertIn('claude-md-ref', self._checks(payload))

    def test_a_named_review_config_that_is_missing_warns(self):
        self._write('ClaudeProject.md',
                    self._CONFIG + '\nSee docs/review.config.md.\n')
        _, payload, _ = self._run()
        self.assertIn('review-config', self._checks(payload))

    # ── every finding says whether --fix would touch it ──────────────────────

    def test_each_finding_says_whether_it_can_be_repaired_automatically(self):
        self._write('CLAUDE.md', '# Repo\n')
        _, payload, _ = self._run()
        found = {f['check']: f for f in payload['findings']}
        self.assertTrue(found['claude-md-ref']['auto'])
        self.assertIn('CLAUDE.md', found['claude-md-ref']['fixable'])

    def test_something_no_run_should_decide_says_why_not(self):
        self._write('ClaudeProject.md',
                    self._CONFIG.replace('pnpm test', '{quality_gate_command}'))
        _, payload, _ = self._run()
        gate = [f for f in payload['findings'] if f['check'] == 'quality-gate'][0]
        self.assertFalse(gate['auto'])
        self.assertIn('project', gate['fixable'])

    # ── --fix ────────────────────────────────────────────────────────────────

    def test_fix_deletes_a_retired_section_and_says_so(self):
        self._write('ClaudeProject.md',
                    self._CONFIG + '\n## Agent Gating\n\n| agent-gating | on |\n')
        code, payload, _ = self._run(['--fix'])
        self.assertEqual(code, wf.EXIT_OK)
        self.assertNotIn('Agent Gating', self._read('ClaudeProject.md'))
        self.assertTrue(any('Agent Gating' in line for line in payload['fixed']))

    def test_fix_reports_the_state_it_leaves_not_the_state_it_found(self):
        """A second run of an idempotent command must look like a clean run."""
        self._write('ClaudeProject.md', self._CONFIG + '\n## Ready Gate\n\nx\n')
        _, first, _ = self._run(['--fix'])
        self.assertNotIn('config-retired', self._checks(first))
        _, second, _ = self._run(['--fix'])
        self.assertEqual(second['fixed'], [])
        self.assertEqual(second['findings'], [])

    def test_fix_adds_the_config_pointer_to_an_existing_claude_md(self):
        self._write('CLAUDE.md', '# Repo\n')
        _, payload, _ = self._run(['--fix'])
        self.assertIn('ClaudeProject.md', self._read('CLAUDE.md'))
        self.assertTrue(any('CLAUDE.md' in line for line in payload['fixed']))

    def test_fix_never_writes_a_claude_md_that_does_not_exist(self):
        os.remove(os.path.join(self.dir, 'CLAUDE.md'))
        _, payload, _ = self._run(['--fix'])
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'CLAUDE.md')))
        self.assertIn('file-claude-md', self._checks(payload))

    def test_fix_takes_a_retired_label_off_the_issues_carrying_it(self):
        """The one write this command makes to an issue's own content, and it
        is safe because the labels decide nothing: `pick` and `unblock` read
        fields."""
        _, payload, calls = self._run(['--fix'],
                                      labelled=[(41, ['status-blocked'])])
        edits = [c for c in calls if c[:3] == ['gh', 'issue', 'edit']]
        self.assertEqual(len(edits), 1)
        self.assertIn('41', edits[0])
        self.assertIn('--remove-label', edits[0])
        self.assertIn('status-blocked', edits[0])
        self.assertTrue(any('status-blocked' in line for line in payload['fixed']))

    def test_fix_leaves_a_critical_it_must_not_decide_alone(self):
        """A missing `## Identity` is a project nobody configured, not drift."""
        self._write('ClaudeProject.md',
                    self._CONFIG.replace('## Identity', '## Who We Are'))
        code, payload, _ = self._run(['--fix'])
        self.assertEqual(code, wf.EXIT_DRIFT)
        self.assertIn('config-section', self._checks(payload))
        self.assertEqual(payload['fixed'], [])


# ── candidates --parent (#239) ───────────────────────────────────────────────

def _node(number, kind, *children, title=None):
    return {'number': number, 'title': title or 'issue %d' % number,
            'state': 'OPEN', 'type': kind, 'repo': None,
            'children': list(children)}


def _tree_leaf(number, stage=None, blockers=(), parent=50, kind='User Story'):
    """One open issue as the pool read returns it, under a container."""
    return {'number': number, 'id': 'I_%d' % number, 'title': 'issue %d' % number,
            'body': _CLEAR_BODY, 'labels': [], 'milestone': None, 'url': '',
            'stage': stage, 'assigned': False, 'assignees': [], 'type': kind,
            'parent': parent, 'sub_issues': {'total': 0, 'open': []},
            'blockedBy': {'totalCount': len(blockers),
                          'nodes': [{'number': b, 'state': 'OPEN'} for b in blockers]},
            'open_prs': []}


class TestCandidatesUnderParent(WfCommandTestCase):
    """`wf candidates --parent N`: the one set a container's tree offers.

    The choice is `plan-set`'s, limited to N's leaves, so the pool read is the
    only read of the leaves: a Blocked leaf is judged from the same issues as
    a Backlog one.
    """

    def setUp(self):
        super().setUp()
        self._use_cfg(_cfg())
        edges = mock.patch.object(wf, 'issue_edges_map', return_value=({}, set()))
        edges.start()
        self.addCleanup(edges.stop)

    def _run(self, tree, pool, ownership=None, argv=(), types=None, priority=None):
        facets = (_facets(types=types, priority=priority, ownership=ownership)
                  if ownership else _facets(types=types, priority=priority))
        with mock.patch.object(wf, 'fetch_container_tree', return_value=(True, tree, '')), \
                mock.patch.object(wf, 'assemble_candidates', return_value=(True, pool, '')), \
                mock.patch.object(wf, 'load_issue_facets', return_value=facets):
            return _capture(wf.cmd_candidates,
                            _candidates_args('--parent', str(tree['number']), *argv))

    @staticmethod
    def _reason(payload, number):
        return next(e['reason'] for e in payload['excluded'] if e['number'] == number)

    def test_backlog_leaves_and_a_leaf_waiting_on_them_are_offered(self):
        tree = _node(50, 'Feature', _node(51, 'User Story'), _node(52, 'User Story'),
                     _node(53, 'User Story'))
        code, payload = self._run(
            tree, [_tree_leaf(51, 'Backlog'), _tree_leaf(52, 'Blocked', [51]),
                   _tree_leaf(53, 'Non-code')],
            ownership={51: 'Code agent', 52: 'Code agent', 53: 'Human'})
        self.assertEqual(code, wf.EXIT_OK)
        self.assertEqual([c['number'] for c in payload['candidates']], [51, 52])
        self.assertEqual([c['stage'] for c in payload['candidates']],
                         ['Backlog', 'Blocked'])
        self.assertEqual([c['wave'] for c in payload['candidates']], [0, 1])
        self.assertEqual(payload['candidates'][1]['blocked_by'], [51])
        self.assertEqual(payload['groups'][0]['waves'], [[51], [52]])
        self.assertEqual(payload['feature'], 50)
        self.assertIn('Non-code', self._reason(payload, 53))

    def test_a_blocked_leaf_waiting_on_other_work_is_not_offered(self):
        tree = _node(50, 'Feature', _node(51, 'User Story'), _node(52, 'User Story'))
        _, payload = self._run(tree, [_tree_leaf(51), _tree_leaf(52, 'Blocked', [99])])
        self.assertEqual([c['number'] for c in payload['candidates']], [51])
        self.assertIn('#99', self._reason(payload, 52))

    def test_a_blocked_leaf_outside_the_mode_is_not_offered(self):
        """`--mode` holds for a Blocked leaf as it does for the pool, because
        a set never mixes modes: a waiting story does not join a bug's set."""
        tree = _node(50, 'Feature', _node(51, 'Bug'), _node(52, 'User Story'))
        with mock.patch.object(wf, 'load_config',
                               return_value=(True, _cfg(type_capable=True), '')):
            _, payload = self._run(tree, [_tree_leaf(51, kind='Bug'),
                                          _tree_leaf(52, 'Blocked', [51])],
                                   types={51: 'Bug', 52: 'User Story'},
                                   argv=('--mode', 'maintenance'))
        self.assertEqual([c['number'] for c in payload['candidates']], [51])
        self.assertIn('--mode maintenance', self._reason(payload, 52))

    def test_a_blocked_leaf_waiting_on_no_issue_is_not_offered(self):
        """Blocked on a person or a decision, so no edge: it must neither be
        offered nor lead the run, however high its priority."""
        tree = _node(40, 'Epic', _node(50, 'Feature', _node(51, 'User Story')),
                     _node(60, 'Feature', _node(61, 'User Story')))
        _, payload = self._run(tree, [_tree_leaf(51), _tree_leaf(61, 'Blocked', parent=60)],
                               priority={51: 'Low', 61: 'High'})
        self.assertEqual(payload['feature'], 50)
        self.assertEqual([c['number'] for c in payload['candidates']], [51])
        self.assertIn('no open blocker', self._reason(payload, 61))

    def test_a_blocked_leaf_keeps_its_priority_against_the_pool(self):
        """A High leaf waiting on a Medium one is built next, and the Medium
        blocker carries its High. A Low leaf that was ready all along is two
        levels below, and still joins the set because it fits the budget."""
        tree = _node(50, 'Feature', _node(51, 'User Story'), _node(52, 'User Story'),
                     _node(53, 'User Story'))
        priority = {51: 'Low', 52: 'Medium', 53: 'High'}
        pool = [_tree_leaf(52), _tree_leaf(51), _tree_leaf(53, 'Blocked', [52])]
        _, payload = self._run(tree, pool, priority=priority)
        self.assertEqual([c['number'] for c in payload['candidates']], [52, 53, 51])

    def test_a_prerequisite_outside_the_tree_is_taken_and_says_why(self):
        """`within` holds for everything but a leaf's own prerequisite."""
        tree = _node(50, 'Feature', _node(51, 'User Story'), _node(52, 'User Story'))
        _, payload = self._run(tree, [_tree_leaf(51, 'Blocked', [70]), _tree_leaf(52),
                                      _tree_leaf(70, parent=None),
                                      _tree_leaf(71, parent=50)])
        numbers = [c['number'] for c in payload['candidates']]
        self.assertIn(70, numbers)
        self.assertLess(numbers.index(70), numbers.index(51))
        self.assertNotIn(71, numbers)
        why = next(c['why'] for c in payload['candidates'] if c['number'] == 70)
        self.assertIn('#51', why)

    def test_sub_issues_past_the_page_size_are_reported(self):
        tree = _node(50, 'Feature', _node(51, 'User Story'))
        tree['unread'] = 3
        _, payload = self._run(tree, [_tree_leaf(51)])
        self.assertEqual(payload['unread'], [{'number': 50, 'unread': 3}])
        self.assertIn('#50', payload['reason'])

    def test_a_tree_read_in_full_reports_nothing_unread(self):
        tree = _node(50, 'Feature', _node(51, 'User Story'))
        _, payload = self._run(tree, [_tree_leaf(51)])
        self.assertEqual(payload['unread'], [])

    def test_a_story_is_not_a_parent(self):
        code, payload = self._run(_node(51, 'User Story'), [_tree_leaf(51)])
        self.assertEqual(code, wf.EXIT_USAGE)
        self.assertIn('not an Epic or Feature', payload['reason'])

    def test_nothing_available_still_says_why(self):
        tree = _node(50, 'Feature', _node(51, 'User Story'))
        code, payload = self._run(tree, [_tree_leaf(51, 'Parked')])
        self.assertEqual(code, wf.EXIT_NO_CANDIDATES)
        self.assertIn('Parked', payload['excluded'][0]['reason'])


class TestContainerTreeRead(unittest.TestCase):
    """How much of the tree one read covers, and what it says it missed."""

    def test_the_deepest_level_reads_how_many_sub_issues_there_are(self):
        self.assertIn('subIssues { totalCount }', wf._tree_selection(0))
        self.assertIn('subIssues(first:50){ totalCount', wf._tree_selection(1))

    def test_unread_is_reported_for_containers_and_never_for_a_story(self):
        """A Feature at the deepest level has stories nobody read; a story's
        own sub-issues are never walked for leaves, so they are not missed."""
        raw = {'number': 1, 'issueType': {'name': 'Epic'},
               'subIssues': {'totalCount': 2, 'nodes': [
                   {'number': 2, 'issueType': {'name': 'Feature'},
                    'subIssues': {'totalCount': 3}},
                   {'number': 3, 'issueType': {'name': 'User Story'},
                    'subIssues': {'totalCount': 2}}]}}
        tree = wf._tree_node(raw)
        self.assertEqual(wf._tree_unread(tree), [{'number': 2, 'unread': 3}])


class TestPickBlockedSibling(unittest.TestCase):
    """`pick --issue N --sibling M` claims a Blocked leaf whose only open
    blocker is M, which is how `--parent`'s Blocked leaves get claimed.

    Blocked is a stage an explicitly named issue may be picked from: the edge
    check runs anyway, and an issue whose blockers have all closed is workable.
    """

    def test_a_blocked_card_is_accepted_and_a_sibling_does_not_block_it(self):
        data = {'number': 52, 'title': 't', 'labels': [], 'body': '',
                'milestone': None, 'url': '', 'state': 'OPEN', 'assignees': []}
        cfg = _cfg()
        with mock.patch.object(wf, 'gh_json', return_value=(True, data, '')), \
                mock.patch.object(wf, 'issue_dependency_facts', return_value={}), \
                mock.patch.object(wf, 'load_issue_facets',
                                  return_value=_facets(stage={52: 'Blocked'})):
            self.assertEqual(wf.fetch_issue_candidate(cfg, 52)['number'], 52)
        with mock.patch.object(wf, 'issue_edges',
                               return_value=[{'number': 51, 'state': 'OPEN'}]), \
                mock.patch.object(wf, 'merged_pr_closing', return_value=None):
            self.assertEqual(wf.validate_issue(cfg, {'number': 52}, siblings=[51])[0],
                             'valid')
            self.assertEqual(wf.validate_issue(cfg, {'number': 52})[0], 'blocked')



_NOW_ISH = '2099-01-01T00:00:00Z'
_LONG_AGO = '2000-01-01T00:00:00Z'


def _sync_issue(open_=True, stage='', blockers=(), prs=(), assignee=False,
                cards=(), updated=_NOW_ISH, more_blockers=False):
    """`blockers` holds each edge's state, or None for one the token cannot
    read; `more_blockers` says the edge list runs past the page read."""
    return dict(open=open_, stage=stage, blockers=list(blockers),
                prs=list(prs), assignee=assignee, cards=list(cards),
                updated=updated, more_blockers=more_blockers)


class _SyncHub(object):
    """A small org for `board-sync`, recorded at every seam it writes through.

    `widgets` has a linked board and one issue for each rule, `gadgets` has no
    board, and `attic` is archived. Writes are applied back to the issues, so
    running the command twice shows whether the second run has anything left.
    """

    def __init__(self, claims_fail=False, fail_stage=(), page_size=100,
                 fail_repo=None, fail_cards=False, fail_repos=False,
                 no_stage=False):
        self.claims_fail = claims_fail
        self.fail_stage = set(fail_stage)
        self.page_size = page_size
        self.fail_repo = fail_repo
        self.fail_cards = fail_cards
        self.fail_repos = fail_repos
        self.no_stage = no_stage
        self.repos = [
            {'name': 'attic', 'isArchived': True, 'hasIssuesEnabled': True,
             'projectsV2': {'nodes': [{'id': 'PVT_2', 'closed': False}]}},
            {'name': 'gadgets', 'isArchived': False, 'hasIssuesEnabled': True,
             'projectsV2': {'nodes': []}},
            {'name': 'widgets', 'isArchived': False, 'hasIssuesEnabled': True,
             'projectsV2': {'nodes': [{'id': 'PVT_1', 'closed': False},
                                      {'id': 'PVT_old', 'closed': True}]}},
        ]
        self.issues = {
            'attic': {1: _sync_issue(stage='In Progress')},
            'gadgets': {
                1: _sync_issue(open_=False, stage='Backlog', updated=_LONG_AGO),
                2: _sync_issue(),
            },
            'widgets': {
                1: _sync_issue(blockers=['OPEN']),
                2: _sync_issue(stage='Blocked', blockers=['CLOSED'],
                               cards=['PVT_1']),
                3: _sync_issue(stage='Blocked', cards=['PVT_1']),
                4: _sync_issue(stage='In Progress', cards=['PVT_1']),
                5: _sync_issue(stage='In Progress', cards=['PVT_1']),
                6: _sync_issue(stage='Backlog', prs=['OPEN'], assignee=True,
                               cards=['PVT_1']),
                7: _sync_issue(stage='Parked', blockers=['OPEN'],
                               prs=['OPEN'], cards=['PVT_1']),
                8: _sync_issue(open_=False, stage='In Review',
                               cards=['PVT_1']),
                9: _sync_issue(stage='Backlog', assignee=True,
                               cards=['PVT_1']),
                10: _sync_issue(prs=['DRAFT'], cards=['PVT_1']),
                11: _sync_issue(stage='Blocked', blockers=[None, 'CLOSED'],
                                cards=['PVT_1']),
                12: _sync_issue(stage='Blocked', blockers=['CLOSED'],
                                more_blockers=True, cards=['PVT_1']),
            },
        }
        self.claims = {'gadgets': set(), 'widgets': {5}}
        self.card_writes = []
        self.stage_writes = []
        self.mutations = []

    def _node(self, repo, number, facts):
        return {
            'id': 'I_%s_%d' % (repo, number), 'number': number,
            'updatedAt': facts['updated'],
            'assignees': {'nodes': [{'login': 'someone'}]
                          if facts['assignee'] else []},
            'blockedBy': {
                'pageInfo': {'hasNextPage': facts['more_blockers']},
                'nodes': [{'state': s} if s else None
                          for s in facts['blockers']]},
            # 'DRAFT' stands for an open draft pull request.
            'closedByPullRequestsReferences': {
                'nodes': [{'state': 'OPEN' if s == 'DRAFT' else s,
                           'isDraft': s == 'DRAFT'} for s in facts['prs']]},
            'projectItems': {'nodes': [{'project': {'id': p}}
                                       for p in facts['cards']]},
            'issueFieldValues': {'nodes': [
                {'field': {'name': 'Stage'}, 'name': facts['stage']}]
                if facts['stage'] else []},
        }

    def gh_graphql(self, query, **fields):
        # Failure text names the repository on purpose, so the output test can
        # prove none of it reaches the log.
        if 'repositories(' in query:
            if self.fail_repos:
                return False, None, 'HTTP 502 listing widgets'
            return True, {'organization': {'repositories': {
                'pageInfo': {'hasNextPage': False}, 'nodes': self.repos}}}, ''
        if 'issues(first' in query:
            repo = fields['repo']
            if repo == self.fail_repo:
                return False, None, 'Could not resolve %s' % repo
            want_open = 'states:OPEN' in query
            nodes = [self._node(repo, n, f)
                     for n, f in sorted(self.issues[repo].items())
                     if f['open'] == want_open]
            nodes.sort(key=lambda node: node['updatedAt'], reverse=True)
            start = int(fields.get('cursor') or 0)
            end = start + self.page_size
            return True, {'repository': {'issues': {
                'pageInfo': {'hasNextPage': end < len(nodes),
                             'endCursor': str(end)},
                'nodes': nodes[start:end]}}}, ''
        return False, None, 'not stubbed'

    def run(self, cmd, input_text=None):
        path = cmd[-1] if cmd else ''
        match = re.match(r'/repos/[^/]+/([^/]+)/git/matching-refs/', path)
        if not match:
            return 1, '', 'not stubbed'
        if self.claims_fail:
            return 1, '', 'HTTP 403'
        repo = match.group(1)
        refs = [{'ref': 'refs/claims/issue-%d' % n}
                for n in sorted(self.claims.get(repo, ()))]
        return 0, json.dumps(refs), ''

    def graphql_json(self, query, variables):
        self.mutations.append(query)
        data, errors = {}, []
        for alias in re.findall(r'(c\d+): addProjectV2ItemById', query):
            project = variables['%s_p' % alias]
            _, repo, number = variables['%s_c' % alias].split('_')
            if self.fail_cards:
                data[alias] = None
                errors.append({'path': [alias],
                               'message': 'no access to %s' % repo})
                continue
            self.issues[repo][int(number)]['cards'].append(project)
            self.card_writes.append((repo, int(number), project))
            data[alias] = {'item': {'id': 'PVTI_x'}}
        for alias in re.findall(r'(s\d+): setIssueFieldValue', query):
            _, repo, number = variables['%s_i' % alias].split('_')
            number = int(number)
            name = _STAGE_BY_ID[variables['%s_f' % alias][0]
                                ['singleSelectOptionId']]
            if (repo, number) in self.fail_stage:
                data[alias] = None
                errors.append({'path': [alias], 'message': 'denied'})
                continue
            self.issues[repo][number]['stage'] = name
            self.stage_writes.append((repo, number, name))
            data[alias] = {'issue': {'id': 'x'}}
        return 0, json.dumps({'data': data, 'errors': errors}), ''

    def sync(self, *argv):
        err = io.StringIO()
        args = wf.build_parser().parse_args(['board-sync'] + list(argv))
        caps = dict(_APPLY_CAPS, field_map={
            name: meta for name, meta in _APPLY_CAPS['field_map'].items()
            if not (self.no_stage and name == 'Stage')})
        with mock.patch.object(wf, 'prepare_cfg', lambda: _cfg()), \
                mock.patch.object(wf, 'resolve_org_capabilities',
                                  lambda cfg, refresh=False, root=None:
                                  (True, caps, '')), \
                mock.patch.object(wf, 'gh_graphql', self.gh_graphql), \
                mock.patch.object(wf, '_graphql_json', self.graphql_json), \
                mock.patch.object(wf, 'run', self.run), \
                contextlib.redirect_stderr(err):
            code, payload = _capture(wf.cmd_board_sync, args)
        return code, payload, err.getvalue()


class TestBoardSync(unittest.TestCase):
    """`wf board-sync` against a recorded org: cards, stages, and silence."""

    def test_cards_are_added_only_where_a_linked_open_board_lacks_one(self):
        hub = _SyncHub()
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.card_writes, [('widgets', 1, 'PVT_1')])
        self.assertEqual(payload['totals']['cards_added'], 1)

    def test_each_stage_the_rules_name_is_written_and_nothing_else(self):
        hub = _SyncHub()
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(sorted(hub.stage_writes), [
            ('gadgets', 2, 'Backlog'),
            ('widgets', 1, 'Blocked'),
            ('widgets', 2, 'Backlog'),
            ('widgets', 4, 'Backlog'),
            ('widgets', 6, 'In Review'),
            ('widgets', 8, 'Done'),
            ('widgets', 9, 'In Progress'),
            ('widgets', 10, 'In Progress'),
        ])
        totals = payload['totals']
        self.assertEqual(totals['stages_set'], 8)
        self.assertEqual(totals['stages_by_value'],
                         {'Blocked': 1, 'Backlog': 3, 'In Review': 1,
                          'Done': 1, 'In Progress': 2})
        # The archived repository is skipped outright.
        self.assertEqual(totals['repos'], 2)
        self.assertEqual(totals['repos_with_boards'], 1)

    def test_a_closed_issue_outside_the_window_is_not_read(self):
        hub = _SyncHub()
        hub.sync()
        self.assertEqual(hub.issues['gadgets'][1]['stage'], 'Backlog')

    def test_a_second_run_writes_nothing(self):
        hub = _SyncHub()
        hub.sync()
        hub.mutations = []
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.mutations, [])
        self.assertEqual(payload['totals']['cards_added'], 0)
        self.assertEqual(payload['totals']['stages_set'], 0)

    def test_a_dry_run_counts_the_changes_and_writes_none(self):
        hub = _SyncHub()
        code, payload, _ = hub.sync('--dry-run')
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(hub.mutations, [])
        self.assertTrue(payload['dry_run'])
        self.assertEqual(payload['totals']['cards_added'], 1)
        self.assertEqual(payload['totals']['stages_set'], 8)

    def test_unreadable_claim_refs_never_release_work_in_progress(self):
        hub = _SyncHub(claims_fail=True)
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_OK, payload)
        written = {(r, n) for r, n, _ in hub.stage_writes}
        self.assertNotIn(('widgets', 4), written)
        self.assertNotIn(('widgets', 5), written)
        self.assertEqual(payload['totals']['claims_unread'], 2)

    def test_a_failed_write_makes_the_run_partial(self):
        hub = _SyncHub(fail_stage=[('widgets', 8)])
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertEqual(payload['status'], 'partial')
        self.assertEqual(payload['totals']['stages_failed'], 1)

    def test_an_edge_the_token_cannot_read_never_releases_a_block(self):
        hub = _SyncHub()
        hub.sync()
        written = {(r, n) for r, n, _ in hub.stage_writes}
        self.assertNotIn(('widgets', 11), written)

    def test_an_edge_list_past_one_page_with_none_open_is_not_judged(self):
        hub = _SyncHub()
        hub.sync()
        written = {(r, n) for r, n, _ in hub.stage_writes}
        self.assertNotIn(('widgets', 12), written)

    def test_paging_reads_every_issue_and_writes_the_same_changes(self):
        whole, paged = _SyncHub(), _SyncHub(page_size=1)
        whole.sync()
        code, payload, _ = paged.sync()
        self.assertEqual(code, wf.EXIT_OK, payload)
        self.assertEqual(sorted(paged.stage_writes), sorted(whole.stage_writes))
        self.assertEqual(paged.card_writes, whole.card_writes)

    def test_the_closed_read_stops_at_the_first_issue_outside_the_window(self):
        hub = _SyncHub(page_size=1)
        hub.issues['gadgets'][3] = _sync_issue(open_=False)
        hub.issues['gadgets'][4] = _sync_issue(open_=False, updated=_LONG_AGO)
        hub.sync()
        written = {(r, n) for r, n, _ in hub.stage_writes}
        self.assertIn(('gadgets', 3), written)
        self.assertNotIn(('gadgets', 1), written)
        self.assertNotIn(('gadgets', 4), written)

    def test_the_closed_read_asks_only_for_the_stage(self):
        closed = wf._sync_issues_query('CLOSED', False)
        self.assertIn('issueFieldValues', closed)
        for heavy in ('blockedBy', 'closedByPullRequestsReferences',
                      'projectItems', 'assignees'):
            self.assertNotIn(heavy, closed)
            self.assertIn(heavy, wf._sync_issues_query('OPEN', False))

    def test_the_default_page_cap_reads_a_repository_of_3000_closed_issues(self):
        self.assertGreaterEqual(wf.SYNC_MAX_PAGES * wf.SYNC_ISSUE_PAGE, 10000)

    def test_a_repository_past_the_page_cap_is_failed_and_left_untouched(self):
        hub = _SyncHub(page_size=1)
        with mock.patch.object(wf, 'SYNC_MAX_PAGES', 2):
            code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertEqual(payload['totals']['repos_failed'], 1)
        self.assertEqual([w for w in hub.stage_writes if w[0] == 'widgets'], [])
        self.assertEqual(hub.card_writes, [])

    def test_a_repository_whose_read_fails_is_left_untouched(self):
        hub = _SyncHub(fail_repo='widgets')
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertEqual(payload['totals']['repos_failed'], 1)
        self.assertEqual([w for w in hub.stage_writes if w[0] == 'widgets'], [])
        self.assertEqual(hub.card_writes, [])

    def test_a_failed_card_write_makes_the_run_partial(self):
        hub = _SyncHub(fail_cards=True)
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_PARTIAL)
        self.assertEqual(payload['totals']['cards_failed'], 1)
        self.assertEqual(payload['totals']['cards_added'], 0)

    def test_an_org_that_cannot_be_listed_is_an_environment_error(self):
        hub = _SyncHub(fail_repos=True)
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_ENV)
        self.assertEqual(hub.mutations, [])

    def test_an_org_with_no_stage_field_writes_nothing(self):
        hub = _SyncHub(no_stage=True)
        code, payload, _ = hub.sync()
        self.assertEqual(code, wf.EXIT_CAPABILITY)
        self.assertEqual(hub.mutations, [])

    def test_the_output_names_no_repository_board_or_issue(self):
        """The workflow's logs are public, on every path out of the command."""
        hubs = {
            'stage write failed': _SyncHub(fail_stage=[('widgets', 8)]),
            'card write failed': _SyncHub(fail_cards=True),
            'repository unreadable': _SyncHub(fail_repo='widgets'),
            'claims unreadable': _SyncHub(claims_fail=True),
            'org unlisted': _SyncHub(fail_repos=True),
            'no Stage field': _SyncHub(no_stage=True),
            'clean': _SyncHub(),
        }
        for path, hub in hubs.items():
            _, payload, stderr = hub.sync()
            text = json.dumps(payload) + stderr
            for identifier in ('widgets', 'gadgets', 'attic', 'I_', 'PVT_',
                               'denied', 'no access', 'Could not resolve',
                               'HTTP', '#'):
                self.assertNotIn(identifier, text, path)


class TestBoardSyncWorkflow(unittest.TestCase):
    """The workflow file itself: what may start it, and what it runs."""

    PATH = os.path.join(os.path.dirname(__file__), '..', '.github',
                        'workflows', 'board-sync.yml')

    def setUp(self):
        with open(self.PATH, encoding='utf-8') as fh:
            text = fh.read()
        self.code = '\n'.join(l for l in text.splitlines()
                              if l.strip() and not l.lstrip().startswith('#'))

    def test_only_a_schedule_or_a_manual_dispatch_starts_it(self):
        self.assertIn('schedule:', self.code)
        self.assertIn("cron: '17 * * * *'", self.code)
        self.assertIn('workflow_dispatch:', self.code)
        self.assertNotIn('pull_request', self.code)
        self.assertNotIn('push:', self.code)

    def test_it_runs_board_sync_with_the_app_token(self):
        self.assertIn('secrets.BOARD_SYNC_APP_ID', self.code)
        self.assertIn('secrets.BOARD_SYNC_PRIVATE_KEY', self.code)
        self.assertIn('GH_TOKEN: ${{ steps.app-token.outputs.token }}',
                      self.code)
        self.assertIn('wf.py board-sync', self.code)

    def test_the_daily_sweep_reads_60_days_and_a_manual_run_reads_all(self):
        self.assertIn("cron: '47 3 * * *'", self.code)
        self.assertIn('elif [ "$SCHEDULE" = \'47 3 * * *\' ]', self.code)
        self.assertIn('board-sync --closed-days 60', self.code)
        self.assertIn('board-sync --closed-days 0', self.code)


if __name__ == '__main__':
    unittest.main(verbosity=2)
