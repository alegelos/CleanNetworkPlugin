import hashlib
import json
import subprocess
import sys
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest

from project_tools.cli import apply_plan, local_path


def entry(path, content, status='create'):
    result = {'path':path, 'sha256':hashlib.sha256(content.encode()).hexdigest(), 'status':status}
    if status == 'create':
        result['contents'] = content
    return result


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_create_and_repeat(self):
        plan = {'files':[entry('App/File.swift','Swift text')]}
        self.assertEqual(apply_plan(self.root,plan),1)
        self.assertEqual(apply_plan(self.root,plan),0)
        self.assertEqual((self.root/'App/File.swift').read_text(),'Swift text')

    def test_conflict_or_stale_preflight_never_overwrites_original(self):
        (self.root/'Keep.swift').write_text('User edits')
        for last in (entry('Keep.swift','generated'), entry('Keep.swift','same','conflict'),
                     entry('Disappeared.swift','gone','unchanged')):
            with self.subTest(last=last), self.assertRaises(ValueError):
                apply_plan(self.root, {'files':[entry('New.swift','new'), last]})
            self.assertFalse((self.root/'New.swift').exists())
            self.assertEqual((self.root/'Keep.swift').read_text(),'User edits')

    def test_filesystem_aliases_and_links(self):
        (self.root/'Actual').mkdir()
        (self.root/'Alias').symlink_to(self.root/'Actual')
        for name in ('Alias/Data.swift','actual/Data.swift','../Outside.swift','/Bad.swift','.git/config'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                local_path(self.root,name)

    def test_publish_into_opened_directories_and_preserve_a_concurrent_edit_on_failure(self):
        original_link = os.link
        def publish(source, leaf, **kwargs):
            self.assertIsInstance(kwargs['dst_dir_fd'], int)
            if leaf == 'Last.swift':
                (self.root / 'App/First.swift').write_text('Edited while applying')
                raise FileExistsError('Concurrent creation')
            original_link(source, leaf, **kwargs)
        plan = {'files': [entry('App/First.swift', 'first'), entry('App/Last.swift', 'last')]}
        with patch('project_tools.cli.os.link', side_effect=publish), self.assertRaises(FileExistsError):
            apply_plan(self.root, plan)
        self.assertEqual((self.root / 'App/First.swift').read_text(), 'Edited while applying')
        self.assertFalse((self.root / 'App/Last.swift').exists())

    def test_rerecording_without_watches_keeps_wiring_coverage(self):
        (self.root / 'App').mkdir()
        (self.root / 'App/UsersViewModel.swift').write_text('// Existing model')
        wiring = self.root / 'App/Composition.swift'
        wiring.write_text('// Reviewed wiring')
        adopt = ['adopt', '--app-module', 'Catalog', '--domain-dir', 'App/Domain',
                 '--data-dir', 'App/Data', '--test-dir', 'CatalogTests', '--sdk-version', '1.0.4',
                 '--view-model', 'App/UsersViewModel.swift']

        def run(options=(), extra=()):
            result = subprocess.run(
                [sys.executable, '-m', 'project_tools.cli', '--root', str(self.root), *options, *adopt, *extra],
                check=True, text=True, capture_output=True,
            )
            return json.loads(result.stdout)

        run(['--apply'])
        run(['--record-adoption'], ['--watch', 'App/Composition.swift'])
        rerecorded = run(['--record-adoption'])
        self.assertEqual(rerecorded['adoption']['watch_paths'], ['App/Composition.swift'])
        wiring.write_text('// Updated wiring')
        self.assertEqual(run()['adoption']['status'], 'review_required')

    def test_missing_integration_input_blocks_new_files(self):
        plan = {'files': [entry('App/New.swift', 'new')], 'has_conflicts': True,
                'adoption': {'status': 'unrecorded', 'issues': [{'code': 'missing_file'}]}}
        with self.assertRaisesRegex(ValueError, 'review'):
            apply_plan(self.root, plan)
        self.assertFalse((self.root / 'App').exists())
