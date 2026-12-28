#!/usr/bin/env python3
"""Build the CleanNetwork Projects plugin and an importable Codex marketplace."""
import argparse
import ipaddress
import json
from pathlib import Path
import tempfile
import sys
from urllib.parse import urlsplit

from .origins import https_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plugin_tools import ROOT, files_under, validate, write_zip


def service_url(value, *, development=False):
    parsed = urlsplit(value)
    if any(char.isspace() for char in value) or not value.isascii():
        raise ValueError('Use an ASCII endpoint URL without whitespace.')
    host = parsed.hostname or ''
    https_origin('https://' + parsed.netloc)
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    local = host == 'localhost' or bool(address and address.is_loopback)
    if not host or parsed.username is not None or parsed.password is not None or parsed.fragment or parsed.query:
        raise ValueError('Use an endpoint URL with a host and without credentials, query or fragment.')
    if development:
        if not local or parsed.scheme not in ('http', 'https'):
            raise ValueError('A development package must target a loopback HTTP(S) URL.')
    elif (parsed.scheme != 'https' or local or (address and not address.is_global)
          or '.' not in host or host.endswith(('.localhost', '.local', '.test', '.invalid', '.example'))
          or any(host == domain or host.endswith('.' + domain)
                 for domain in ('example.com', 'example.net', 'example.org'))):
        raise ValueError('A release requires your own public HTTPS endpoint.')
    if parsed.path != '/mcp':
        raise ValueError('The Projects service exposes /mcp.')
    return value


def project_files():
    """Collect the complete plugin before applying client-specific metadata."""
    source = ROOT / 'plugins' / 'cleannetwork-projects'
    legacy = ROOT / 'plugins' / 'cleannetwork'
    files = files_under(source)
    for folder in ('skills', 'assets'):
        for name, path in files_under(legacy / folder).items():
            files[f'{folder}/{name}'] = path
    for name in ('LICENSE', 'sources.lock.json'):
        files[name] = legacy / name
    files['skills/ios-projects/scripts/adoption.py'] = ROOT / 'project_tools' / 'adoption.py'
    return files


def build(endpoint, output_dir, *, development=False, demo_url=None):
    service_url(endpoint, development=development)
    validate()
    files = project_files()
    manifest = json.loads(files['plugin.json'].read_bytes())
    if demo_url:
        url = urlsplit(demo_url)
        if url.scheme != 'https' or not url.hostname or url.username is not None or url.password is not None:
            raise ValueError('The review recording needs a public HTTPS URL.')
        manifest['extensions']['com.openai']['review']['demo_recording_url'] = demo_url
    slug = manifest['name']
    version = manifest['version']
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    plugin = output / f'{slug}-{version}.zip'
    marketplace = output / f'{slug}-marketplace-{version}.zip'

    with tempfile.TemporaryDirectory(prefix='cleannetwork-package-') as staging:
        staging = Path(staging)

        def asset(name, body):
            path = staging / name
            path.write_text(json.dumps(body, indent=2) + '\n', encoding='utf-8')
            return path

        files['plugin.json'] = asset('plugin.json', manifest)
        files['mcp.json'] = asset('mcp.json', {
            '$schema': 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',
            'mcpServers': {'cleannetwork_projects': {'type': 'streamable-http', 'url': endpoint}}
        })
        write_zip(plugin, files)
        prefix = f'plugins/{slug}'
        catalog = {'name': 'cleannetwork-project-tools',
                   'interface': {'displayName': 'CleanNetwork Projects'},
                   'plugins': [{'name': slug, 'source': {'source':'local','path':f'./{prefix}'},
                                'policy': {'installation':'AVAILABLE','authentication':'ON_INSTALL'},
                                'category': 'Productivity'}]}
        market_files = {f'{prefix}/{name}': path for name, path in files.items()}
        market_files['.agents/plugins/marketplace.json'] = asset('marketplace.json', catalog)
        write_zip(marketplace, market_files)
    return plugin, marketplace


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', required=True)
    parser.add_argument('--development', action='store_true', help='Build a local-only package for a loopback server')
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--demo-url', help='Public video URL for the OpenAI review team')
    args = parser.parse_args()
    destination = args.output_dir or ROOT / 'dist' / ('projects-local' if args.development else 'projects')
    try:
        for path in build(args.endpoint, destination, development=args.development, demo_url=args.demo_url):
            print(path)
    except ValueError as error:
        parser.error(str(error))
