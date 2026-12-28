import hashlib
import json
import posixpath
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from project_tools.claude_marketplace import build_claude
from project_tools.package_plugin import build, service_url
from plugin_tools import ROOT, inventory, read_json


class ProjectPackageTests(unittest.TestCase):
    def test_claude_marketplace_installs_the_complete_current_projects_bundle(self):
        catalog = read_json(ROOT / '.claude-plugin/marketplace.json')
        entry = next(item for item in catalog['plugins'] if item['name'] == 'cleannetwork-projects')
        plugin = ROOT / entry['source']
        with tempfile.TemporaryDirectory() as temp:
            expected = build_claude(Path(temp) / 'plugin')
            self.assertEqual(inventory(expected), inventory(plugin))
        shared = read_json(ROOT / 'plugins/cleannetwork-projects/plugin.json')
        manifest = read_json(plugin / '.claude-plugin/plugin.json')
        for field in ('name', 'version', 'description'):
            self.assertEqual(shared[field], manifest[field])
        config = read_json(plugin / manifest['mcpServers'])
        self.assertEqual(config['mcpServers'], {
            'cleannetwork_projects': {'type': 'http', 'url': 'https://cleannetwork.vapai.me/mcp'}
        })
        self.assertEqual((plugin / 'skills/ios-projects/scripts/adoption.py').read_bytes(),
                         (ROOT / 'project_tools/adoption.py').read_bytes())
        optional = (plugin / 'skills/ub-mode/SKILL.md').read_text()
        self.assertIn('disable-model-invocation: true', optional.split('\n---\n', 1)[0])

    def test_installed_project_workflows_have_their_references_and_upstream_notice(self):
        with tempfile.TemporaryDirectory() as temp:
            archive, _ = build('http://127.0.0.1:8000/mcp', temp, development=True)
            with zipfile.ZipFile(archive) as package:
                entries = set(package.namelist())
                onboarding = 'skills/ios-projects/SKILL.md'
                maintenance = 'skills/ios-projects/references/maintenance.md'
                optional = 'skills/ub-mode/SKILL.md'
                linked = {}
                for entry in (onboarding, maintenance, optional):
                    body = package.read(entry).decode()
                    targets = re.findall(r'\[[^\]]+\]\(([^)]+)\)', body)
                    linked[entry] = set()
                    for target in targets:
                        if target.startswith(('https://', '#')):
                            continue
                        relative = target.split('#', 1)[0]
                        member = posixpath.normpath(posixpath.join(posixpath.dirname(entry), relative))
                        self.assertIn(member, entries, f'{entry} links to missing {member}')
                        linked[entry].add(member)
                self.assertIn(maintenance, linked[onboarding])
                self.assertIn(optional, linked[onboarding])
                self.assertIn('skills/ioscleannetwork/references/integration.md', linked[maintenance])
                self.assertIn('skills/ub-mode/agents/openai.yaml', entries)
                provenance = json.loads(package.read('skills/ub-mode/upstream.json'))
                notice = package.read('skills/ub-mode/LICENSE')
                self.assertEqual(hashlib.sha256(notice).hexdigest(),
                                 provenance['upstream_files']['LICENSE']['sha256'])

    def test_portable_package_and_marketplace_use_the_same_mcp(self):
        with tempfile.TemporaryDirectory() as temp:
            archive, market = build('http://127.0.0.1:8000/mcp', temp, development=True)
            with zipfile.ZipFile(archive) as package, zipfile.ZipFile(market) as catalog:
                manifest = json.loads(package.read('plugin.json'))
                self.assertEqual(manifest['name'], 'cleannetwork-projects')
                settings = manifest['extensions']['com.openai']
                self.assertLessEqual(len(settings['interface']['shortDescription']), 30)
                self.assertIn(settings['onboardingSkill'][2:], package.namelist())
                self.assertIn('skills/ios-projects/scripts/adoption.py', package.namelist())
                self.assertIn('skills/ioscleannetwork/references/integration.md', package.namelist())
                self.assertEqual(json.loads(package.read('mcp.json'))['mcpServers']['cleannetwork_projects'],
                                 {'type':'streamable-http','url':'http://127.0.0.1:8000/mcp'})
                plugin = json.loads(catalog.read('.agents/plugins/marketplace.json'))['plugins'][0]
                for file in package.namelist():
                    self.assertEqual(package.read(file), catalog.read(plugin['source']['path'][2:] + '/' + file))
                cases = settings['review']['test_cases']
                self.assertEqual(len(cases['positive']),5)
                self.assertEqual(len(cases['negative']),3)

    def test_development_hosts_cannot_be_built_as_releases(self):
        for url in ('http://127.0.0.1:8000/mcp', 'https://localhost/mcp', 'https://example.com/mcp',
                    'https://host..dev/mcp', 'https://api.example.com/mcp', 'https://host.dev:abc/mcp',
                    'https://host.dev:65536/mcp', 'https://host.test/mcp', 'https://example.org/mcp?token=value'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                service_url(url)
        self.assertEqual(service_url('https://projects.my-domain.dev/mcp'), 'https://projects.my-domain.dev/mcp')
