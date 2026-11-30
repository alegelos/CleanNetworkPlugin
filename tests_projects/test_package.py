import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from project_tools.package_plugin import build, service_url


class ProjectPackageTests(unittest.TestCase):
    def test_portable_package_and_marketplace_use_the_same_mcp(self):
        with tempfile.TemporaryDirectory() as temp:
            archive, market = build('http://127.0.0.1:8000/mcp', temp, development=True)
            with zipfile.ZipFile(archive) as package, zipfile.ZipFile(market) as catalog:
                manifest = json.loads(package.read('plugin.json'))
                self.assertEqual(manifest['name'], 'cleannetwork-projects')
                settings = manifest['extensions']['com.openai']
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
