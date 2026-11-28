import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sources.planning_tools import PlanningTools


class PlanningToolsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.tools = PlanningTools(self.root, {'coder': SimpleNamespace(tools={'python': object()})})

    def test_preflight_observes_actual_project_but_skips_local_scan_for_chat(self):
        (self.root / 'pom.xml').write_text('<project>Java</project>', encoding='utf-8')
        observations = self.tools.preflight('修复这个项目')
        self.assertTrue(any('Java' in item.get('content', '') for item in observations))
        self.assertEqual([item['tool'] for item in self.tools.preflight('hello')], ['list_capabilities'])
        self.assertIn('python', observations[0]['content'])

    def test_read_has_line_numbers_source_version_and_size_bound(self):
        (self.root / 'large.py').write_text('x' * 100_000, encoding='utf-8')
        observation = self.tools.observe('read_file', {'path': 'large.py'})
        self.assertEqual(observation['status'], 'ok')
        self.assertTrue(observation['truncated'])
        self.assertLessEqual(len(observation['content']), 6000)
        self.assertTrue(observation['content'].startswith('1: '))
        self.assertEqual(observation['version']['path'], 'large.py')
        self.assertEqual(len(observation['content_hash']), 64)

    def test_traversal_excluded_files_and_mutating_tools_are_rejected(self):
        (self.root / '.env').write_text('secret', encoding='utf-8')
        for tool, args in [('read_file', {'path': '../outside.txt'}),
                           ('read_file', {'path': '.env'}), ('bash', {'command': 'echo hi'}),
                           ('read_file', {'path': '.', 'start_line': False})]:
            with self.subTest(tool=tool, args=args):
                self.assertEqual(self.tools.observe(tool, args)['status'], 'error')
        self.assertEqual(list(self.root.iterdir()), [self.root / '.env'])

    def test_symlink_outside_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / 'outside.txt'
            target.write_text('private', encoding='utf-8')
            try:
                (self.root / 'linked.txt').symlink_to(target)
            except OSError:
                self.skipTest('OS does not permit creating symlinks')
            self.assertEqual(self.tools.observe('read_file', {'path': 'linked.txt'})['status'], 'error')

    def test_search_is_bounded_and_excludes_dependency_directories(self):
        (self.root / 'main.py').write_text('def login():\n    return 1\n', encoding='utf-8')
        (self.root / 'node_modules').mkdir()
        (self.root / 'node_modules' / 'bad.py').write_text('login', encoding='utf-8')
        observation = self.tools.observe('search_code', {'query': 'login'})
        self.assertIn('main.py:1:', observation['content'])
        self.assertNotIn('bad.py', observation['content'])
        self.assertIn('absence is not proof', observation['scope'])

    def test_refresh_invalidates_changed_files_without_overwriting_observation(self):
        target = self.root / 'main.py'
        target.write_text('old', encoding='utf-8')
        observation = self.tools.observe('read_file', {'path': 'main.py'})
        self.tools.refresh([observation])
        self.assertFalse(observation['stale'])
        target.write_text('new content', encoding='utf-8')
        self.tools.refresh([observation])
        self.assertTrue(observation['stale'])
        self.assertIn('old', observation['content'])

    def test_network_tools_reuse_search_and_strip_page_scripts(self):
        search = MagicMock()
        search.execute.return_value = 'Title: Documentation\nLink:https://example.com/docs'
        search.execution_failure_check.return_value = False
        tools = PlanningTools(self.root, {'web': SimpleNamespace(tools={'web_search': search})})
        self.assertEqual(tools.observe('web_search', {'query': 'documentation'})['status'], 'ok')
        search.execute.assert_called_once_with(['documentation'], False)
        response = MagicMock()
        response.url = 'https://example.com/docs'
        response.encoding = 'utf-8'
        response.iter_content.return_value = [b'<h1>Public API</h1><script>bad()</script><p>Version 2</p>']
        with patch('requests.get') as get:
            get.return_value.__enter__.return_value = response
            page = tools.observe('read_web_page', {'url': response.url})
        self.assertIn('Public API', page['content'])
        self.assertNotIn('bad()', page['content'])
        self.assertEqual(tools.observe('read_web_page', {'url': 'file:///private'})['status'], 'error')
