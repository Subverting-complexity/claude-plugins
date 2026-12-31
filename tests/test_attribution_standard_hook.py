"""hooks/attribution-standard.sh tells a session not to add AI attribution,
unless the project's ClaudeProject.md sets `ai-attribution` to `allowed`.

It must agree with scripts/attribution_guard.py on every value, and it must
use bash built-ins only, because it runs at every session start.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_attribution_guard import project  # noqa: E402
from attribution_guard import project_setting  # noqa: E402

BASH = shutil.which('bash')
HOOK = os.path.join(os.path.dirname(__file__), '..', 'synergy', 'hooks',
                    'attribution-standard.sh').replace('\\', '/')
SENTENCE = 'Never add AI attribution to a commit, PR or comment.'


@unittest.skipIf(not BASH or 'system32' in (BASH or '').lower(),
                 'needs a POSIX bash')
class TestAttributionStandard(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)

    def run_hook(self, cwd, without_path=False):
        event = json.dumps({'hook_event_name': 'SessionStart',
                            'cwd': cwd.replace('\\', '/')})
        if without_path:
            # PATH is emptied inside bash, so any external command the hook
            # tried to start would fail; Git for Windows' bash.exe wrapper
            # resets PATH on the way in.
            args = [BASH, '-c', 'PATH=/nonexistent; source "$0"', HOOK]
        else:
            args = [BASH, HOOK]
        out = subprocess.run(args, input=event, capture_output=True,
                             text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def test_allowed_prints_nothing(self):
        for value in ('allowed', '`allowed`', 'Allowed'):
            with self.subTest(value=value):
                project(self.root, value)
                self.assertEqual(self.run_hook(self.root), '')

    def test_blocked_missing_and_bad_values_print_the_sentence(self):
        cases = (
            ('blocked', dict(value='`blocked`')),
            ('no row', dict(value=None)),
            ('no section', dict(value='allowed', heading='## Jev (optional)')),
            ('no file', dict(heading=None)),
            ('bad value', dict(value='`alowed`')),
            ('allowed as a longer word', dict(value='allowed-ish')),
        )
        for name, kwargs in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as root:
                project(root, **kwargs)
                self.assertEqual(self.run_hook(root), SENTENCE + '\n')

    def test_a_directory_in_no_repository_prints_the_sentence(self):
        self.assertEqual(self.run_hook(self.root), SENTENCE + '\n')

    def test_the_setting_is_found_from_a_subdirectory_and_a_worktree(self):
        project(self.root, 'allowed', git='file')
        sub = os.path.join(self.root, 'src', 'deep')
        os.makedirs(sub)
        self.assertEqual(self.run_hook(sub), '')

    def test_a_deeper_heading_stays_in_the_section(self):
        # derived: a `###` heading under `## AI Attribution` does not end it,
        # and a `##` heading before the row does.
        os.makedirs(os.path.join(self.root, '.git'))
        path = os.path.join(self.root, 'ClaudeProject.md')
        for text, expected in (
            ('## AI Attribution\n\n### Note\n\n| ai-attribution | allowed |\n', ''),
            ('## AI Attribution\n\n## Other\n\n| ai-attribution | allowed |\n',
             SENTENCE + '\n'),
        ):
            with self.subTest(text=text):
                with open(path, 'w', newline='\n') as f:
                    f.write(text)
                self.assertEqual(self.run_hook(self.root), expected)
                setting = project_setting(self.root)[0]
                self.assertEqual(setting == 'allowed', expected == '')

    def test_it_starts_no_external_command(self):
        project(self.root, 'allowed')
        self.assertEqual(self.run_hook(self.root, without_path=True), '')
        project(self.root, 'blocked')
        self.assertEqual(self.run_hook(self.root, without_path=True),
                         SENTENCE + '\n')

    def test_the_hook_and_the_guard_agree(self):
        for value in ('allowed', 'blocked', 'Allowed', 'nope', '', None,
                      'al lowed', '` allowed `', 'allowed now'):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as root:
                project(root, value)
                allowed = project_setting(root)[0] == 'allowed'
                self.assertEqual(self.run_hook(root) == '', allowed)

    def test_the_hook_and_the_guard_agree_on_the_row_layout(self):
        rows = {
            'indented with spaces': ('  | ai-attribution | allowed |', True),
            'indented with a tab': ('\t| ai-attribution | allowed |', True),
            'no spaces': ('|ai-attribution|allowed|', True),
            'a non-breaking space after the value':
                ('| ai-attribution | allowed\u00a0|', False),
        }
        for name, (row, expected) in rows.items():
            with self.subTest(layout=name), tempfile.TemporaryDirectory() as root:
                project(root)
                with open(os.path.join(root, 'ClaudeProject.md'), 'w',
                          encoding='utf-8', newline='\n') as f:
                    f.write('# Project\n\n## AI Attribution\n\n'
                            '| Setting | Value |\n| --- | --- |\n%s\n' % row)
                allowed = project_setting(root)[0] == 'allowed'
                self.assertEqual(allowed, expected)
                self.assertEqual(self.run_hook(root) == '', expected)


if __name__ == '__main__':
    unittest.main()
