"""Stage a self-contained Projects directory for Claude's Git marketplace."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from .package_plugin import ROOT, project_files, service_url
from claude_upload import create_upload
from plugin_tools import read_json


def build_claude(destination):
    # Marketplace installs copy only the plugin directory. Include every guide,
    # license, example and local helper before applying Claude's path limits.
    with tempfile.TemporaryDirectory(prefix='projects-claude-') as temp:
        stage = Path(temp)
        for name, source in project_files().items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, path)

        shared = read_json(stage / 'plugin.json')
        interface = shared['extensions']['com.openai']['interface']
        fields = ('name', 'version', 'description', 'author', 'license', 'homepage', 'repository')
        manifest = {key: shared[key] for key in fields}
        manifest.update(displayName=interface['displayName'], icon=interface['logo'],
                        mcpServers='./.mcp.json', privacyPolicyUrl=interface['privacyPolicyURL'])
        (stage / '.claude-plugin').mkdir()
        (stage / '.claude-plugin/plugin.json').write_text(json.dumps(manifest, indent=2) + '\n')
        server = {'type': 'http', 'url': service_url('https://cleannetwork.vapai.me/mcp')}
        config = {'mcpServers': {'cleannetwork_projects': server}}
        (stage / '.mcp.json').write_text(json.dumps(config, indent=2) + '\n')
        shutil.copy2(ROOT / 'docs/PROJECTS_CLAUDE.md', stage / 'README.md')

        projects = stage / 'skills/ios-projects/SKILL.md'
        projects.write_text(projects.read_text().replace('$cleannetwork-projects:', '/cleannetwork-projects:'))
        optional = stage / 'skills/ub-mode/SKILL.md'
        header, body = optional.read_text().split('\n---\n', 1)
        optional.write_text(header + '\ndisable-model-invocation: true\n---\n' + body)
        return create_upload(stage, destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='New directory for the marketplace plugin')
    print(build_claude(parser.parse_args().destination))
