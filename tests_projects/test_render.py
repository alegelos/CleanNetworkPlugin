import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from project_tools.render import render_feature, render_project


class RenderTests(unittest.TestCase):
    def test_project_is_deterministic_without_writing_files(self):
        with patch.object(Path, 'write_text', side_effect=AssertionError('renderer wrote a file')), \
             patch.object(Path, 'write_bytes', side_effect=AssertionError('renderer wrote a file')), \
             patch.object(Path, 'mkdir', side_effect=AssertionError('renderer made a directory')):
            first = render_project('UsersDemo', 'com.example.UsersDemo')
            second = render_project('UsersDemo', 'com.example.UsersDemo')
        self.assertEqual(first, second)
        self.assertEqual(list(first), sorted(first))
        first['README.md'] = 'consumer edit'
        self.assertNotEqual(first, second)
        self.assertEqual(second, render_project('UsersDemo', 'com.example.UsersDemo'))

    def test_every_artifact_is_portable_utf8_relative_text(self):
        files = render_project('UsersDemo', 'com.example.UsersDemo')
        self.assertGreater(len(files), 20)
        for name, text in files.items():
            with self.subTest(path=name):
                self.assertIsInstance(name, str)
                self.assertFalse(PurePosixPath(name).is_absolute())
                self.assertNotIn('..', PurePosixPath(name).parts)
                self.assertNotIn('\\', name)
                self.assertEqual(text.encode('utf-8').decode('utf-8'), text)
                self.assertNotRegex(text, r'\{\{[A-Z_]+\}\}')
                self.assertNotIn('/Users/', text)
                self.assertTrue(text.endswith('\n'))

    def test_project_uses_the_same_feature_as_existing_integration(self):
        app = render_project('UsersDemo', 'com.example.UsersDemo')
        feature = render_feature('UsersDemo', 'UsersDemo/Domain', 'UsersDemo/Data', 'UsersDemoTests')
        self.assertEqual(feature, {path: app[path] for path in feature})

    def test_app_names_can_match_synthetic_project_labels(self):
        for app_name in ('products', 'Products', 'README', 'project', 'app', 'tests',
                         'sdk', 'sources', 'frameworks', 'resources', 'Debug', 'Release'):
            with self.subTest(app_name=app_name):
                files = render_project(app_name, 'com.example.Demo')
                self.assertIn(f'{app_name}/App/{app_name}App.swift', files)
                scheme = ET.fromstring(files[f'{app_name}.xcodeproj/xcshareddata/xcschemes/{app_name}.xcscheme'])
                app = scheme.find('./LaunchAction/BuildableProductRunnable/BuildableReference')
                self.assertEqual(app.attrib['BlueprintName'], app_name)

    def test_feature_respects_selected_layout_and_has_no_app_or_presentation(self):
        files = render_feature('ExistingApp', 'Sources/Business', 'Sources/Services', 'Tests/Unit')
        expected = {
            'Sources/Business/Models/User.swift',
            'Sources/Business/Providers/UserProviderProtocol.swift',
            'Sources/Services/APIs/UserAPI/UserAPISetup.swift',
            'Sources/Services/APIs/UserAPI/UserAPIProvider.swift',
            'Sources/Services/APIs/UserAPI/Responses/UserResponse.swift',
            'Tests/Unit/UserAPISetupTests.swift',
            'Tests/Unit/UserAPIProviderTests.swift',
            'Tests/Unit/Support/UserAPISetup+Fixtures.swift',
            'Tests/Unit/Support/StubNetworkSession.swift',
            'Tests/Unit/Support/UserProviderSpy.swift',
            'Tests/Unit/Support/UserProviderStub.swift',
            'Tests/Unit/Resources/Users.json',
        }
        self.assertEqual(set(files), expected)
        combined = '\n'.join(files.values())
        self.assertNotIn('import SwiftUI', combined)
        self.assertNotIn('UsersViewModel', combined)
        self.assertNotIn('AppDependencies', combined)
        self.assertNotIn('FixtureUserProvider', combined)
        self.assertNotIn('@main', combined)
        self.assertIn('@testable import ExistingApp', combined)

    def test_domain_is_independent_and_provider_uses_real_sdk_contract(self):
        files = render_feature('Example', 'Domain', 'Data', 'Tests')
        for path in ('Domain/Models/User.swift', 'Domain/Providers/UserProviderProtocol.swift'):
            self.assertNotIn('import ', files[path])
            self.assertNotIn('Response', files[path])
            self.assertNotIn('DTO', files[path])
        protocol = files['Domain/Providers/UserProviderProtocol.swift']
        self.assertIn('func getUsers() async throws -> [User]', protocol)
        provider = files['Data/APIs/UserAPI/UserAPIProvider.swift']
        self.assertIn('any NetworkSessionProtocol', provider)
        self.assertIn('try await session.data(for: setup)', provider)
        self.assertIn(r'decode([UserResponse].self, from: data).map(\.domain)', provider)
        setup = files['Data/APIs/UserAPI/UserAPISetup.swift']
        for member in ('var path:', 'var method:', 'var headers:', 'var body:', 'var queryItems:', 'var request:'):
            self.assertIn(member, setup)
        self.assertIn('ApiSetupProtocol', setup)
        self.assertIn('HttpMethod { .get }', setup)
        self.assertNotIn('try?', provider)
        self.assertFalse(any('DTO' in path for path in files))

    def test_offline_demo_and_test_resources_are_separate(self):
        files = render_project('Example', 'com.example.Demo')
        demo = json.loads(files['Example/Resources/Users.json'])
        test = json.loads(files['ExampleTests/Resources/Users.json'])
        self.assertEqual(demo, test)
        self.assertGreaterEqual(len(demo), 3)
        self.assertEqual(len(demo), len({user['id'] for user in demo}))
        self.assertTrue(all(isinstance(user['id'], int) and user['name'] for user in demo))
        self.assertIn('guard let value = environment["USER_API_BASE_URL"] else { return .demo }',
                      files['Example/App/AppConfiguration.swift'])
        self.assertIn('case .demo:', files['Example/App/AppDependencies.swift'])
        self.assertIn('FixtureUserProvider()', files['Example/App/AppDependencies.swift'])
        self.assertIn('case .remote(let baseURL):', files['Example/App/AppDependencies.swift'])
        self.assertIn('UserAPIProvider(baseURL: baseURL)', files['Example/App/AppDependencies.swift'])
        self.assertNotIn('iOSCleanNetworkTesting', files['Example/Data/Demo/FixtureUserProvider.swift'])
        support = files['ExampleTests/Support/UserAPISetup+Fixtures.swift']
        self.assertIn('public var jsonFileName:', support)
        self.assertIn('public var jsonBundle:', support)
        self.assertIn('Bundle(for: FixtureBundleMarker.self)', support)
        self.assertNotIn('var jsonBundle: Bundle { .main }', support)

    def test_shared_scheme_runs_app_and_hosted_tests_without_inheriting_remote_run_environment(self):
        files = render_project('Example', 'com.example.Demo')
        scheme = ET.fromstring(files['Example.xcodeproj/xcshareddata/xcschemes/Example.xcscheme'])
        app = scheme.find('./LaunchAction/BuildableProductRunnable/BuildableReference')
        tests = scheme.find('./TestAction/Testables/TestableReference/BuildableReference')
        self.assertEqual(app.attrib['BuildableName'], 'Example.app')
        self.assertEqual(tests.attrib['BuildableName'], 'ExampleTests.xctest')
        self.assertNotEqual(app.attrib['BlueprintIdentifier'], tests.attrib['BlueprintIdentifier'])
        self.assertEqual(scheme.find('TestAction').attrib['shouldUseLaunchSchemeArgsEnv'], 'NO')
        workspace = ET.fromstring(files['Example.xcodeproj/project.xcworkspace/contents.xcworkspacedata'])
        self.assertEqual(workspace.find('FileRef').attrib['location'], 'self:')

    def test_documented_resource_links_and_backend_profile_match_artifact(self):
        files = render_project('Example', 'com.example.Demo')
        readme = files['README.md']
        for link in re.findall(r'\[[^\]]+\]\(([^)]+)\)', readme):
            self.assertIn(link, files)
        self.assertIn('GET https://api.example.com/users', readme)
        self.assertIn('USER_API_BASE_URL', readme)
        self.assertIn('exact public', readme)
        self.assertIn('**1.0.4**', readme)
        self.assertIn('xcodebuild test -project Example.xcodeproj -scheme Example', readme)

    def test_swift_identifiers_cannot_inject_source_or_shadow_imports(self):
        for invalid in ('', 'A B', '../App', 'App;exit', '9App', 'Ápp', 'class', 'Foundation',
                        'Swift', 'SwiftUI', 'Combine', 'Testing', 'iOSCleanNetwork',
                        'iOSCleanNetworkTesting', 'X' * 65, '_'):
            with self.subTest(name=invalid):
                with self.assertRaises(ValueError):
                    render_project(invalid, 'com.example.App')
                with self.assertRaises(ValueError):
                    render_feature(invalid, 'Domain', 'Data', 'Tests')

    def test_bundle_identifier_is_valid_for_app_and_test_suffix(self):
        for invalid in ('', 'App', '.com.example', 'com..example', 'com.example.',
                        'com.example/a', 'com.example;exit', 'com.exámple', 'x.' + 'a' * 248):
            with self.subTest(bundle_id=invalid), self.assertRaises(ValueError):
                render_project('Example', invalid)
        render_project('Example', 'com.example.demo-app')

    def test_feature_rejects_traversal_and_noncanonical_paths(self):
        for invalid in ('', '/', '/tmp/Domain', '../Domain', 'Sources/../Domain', './Domain',
                        'Sources//Domain', 'Sources/Domain/', 'Sources\\Domain', 'C:Domain',
                        'Domain\nOther', 'Domain;exit'):
            for position in range(3):
                directories = ['Domain', 'Data', 'Tests']
                directories[position] = invalid
                with self.subTest(path=invalid, position=position), self.assertRaises(ValueError):
                    render_feature('Example', *directories)
        self.assertIn('App Sources/Models/User.swift',
                      render_feature('Example', 'App Sources', 'Data', 'Tests'))
        self.assertIn('Café/Domain/Models/User.swift',
                      render_feature('_ExistingApp2', 'Café/Domain', 'Café/Data+Support', 'Tests'))

    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('plutil'),
                         'Native macOS OpenStep parser unavailable')
    def test_native_project_has_all_files_memberships_products_and_references(self):
        # This name previously collided with the synthetic Products group.
        app_name = 'products'
        files = render_project(app_name, 'com.example.Demo')
        with tempfile.TemporaryDirectory(prefix='cleannetwork-pbx-test-') as temporary:
            project = Path(temporary) / 'project.pbxproj'
            project.write_text(files[f'{app_name}.xcodeproj/project.pbxproj'], encoding='utf-8')
            result = subprocess.run(['plutil', '-convert', 'json', '-o', '-', str(project)],
                                    check=True, capture_output=True, text=True)
        project = json.loads(result.stdout)
        objects = project['objects']
        root = objects[project['rootObject']]
        self.assertEqual(root['isa'], 'PBXProject')

        def validate_references(value):
            if isinstance(value, dict):
                for item in value.values():
                    validate_references(item)
            elif isinstance(value, list):
                for item in value:
                    validate_references(item)
            elif isinstance(value, str) and re.fullmatch('[A-F0-9]{24}', value):
                self.assertIn(value, objects, f'Dangling project reference: {value}')
        validate_references(project)

        file_paths = {}

        def walk_group(reference, prefix=''):
            obj = objects[reference]
            path = '/'.join(part for part in (prefix, obj.get('path', '')) if part)
            if obj['isa'] == 'PBXGroup':
                for child in obj['children']:
                    walk_group(child, path)
            elif obj['sourceTree'] == '<group>':
                file_paths[reference] = path
        walk_group(root['mainGroup'])
        targets = {objects[ref]['name']: objects[ref] for ref in root['targets']}
        self.assertEqual(set(targets), {app_name, f'{app_name}Tests'})
        app_group = next(ref for ref in objects[root['mainGroup']]['children']
                         if objects[ref].get('path') == app_name)
        self.assertNotEqual(app_group, root['productRefGroup'])
        products = objects[root['productRefGroup']]
        self.assertEqual(products['name'], 'Products')
        self.assertEqual(set(products['children']),
                         {target['productReference'] for target in targets.values()})

        for name, target in targets.items():
            memberships = {}
            for ref in target['buildPhases']:
                phase = objects[ref]
                if phase['isa'] in ('PBXSourcesBuildPhase', 'PBXResourcesBuildPhase'):
                    memberships[phase['isa']] = [file_paths[objects[build]['fileRef']]
                                                for build in phase['files']]
            expected_sources = {path for path in files if path.startswith(name + '/') and path.endswith('.swift')}
            self.assertEqual(set(memberships['PBXSourcesBuildPhase']), expected_sources)
            self.assertEqual(len(memberships['PBXSourcesBuildPhase']), len(expected_sources))
            self.assertEqual(memberships['PBXResourcesBuildPhase'], [f'{name}/Resources/Users.json'])
            dependencies = {objects[ref]['productName'] for ref in target['packageProductDependencies']}
            expected = {'iOSCleanNetwork'} if name == app_name else {'iOSCleanNetworkTesting'}
            self.assertEqual(dependencies, expected)
            configs = objects[target['buildConfigurationList']]['buildConfigurations']
            for ref in configs:
                bundle_id = objects[ref]['buildSettings']['PRODUCT_BUNDLE_IDENTIFIER']
                self.assertEqual(bundle_id, 'com.example.Demo' + ('.tests' if name == f'{app_name}Tests' else ''))

        package = objects[root['packageReferences'][0]]
        self.assertEqual(package['repositoryURL'], 'https://github.com/alegelos/iOSCleanNetwork.git')
        self.assertEqual(package['requirement'], {'kind': 'exactVersion', 'version': '1.0.4'})
        test_dependency = objects[targets[f'{app_name}Tests']['dependencies'][0]]
        self.assertEqual(objects[test_dependency['target']]['name'], app_name)


if __name__ == '__main__':
    unittest.main()
