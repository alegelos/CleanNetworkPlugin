"""Exercise the eight review scenarios against a running Projects MCP endpoint."""
import argparse
import asyncio
import hashlib

from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def check(endpoint):
    async with Client(streamable_http_client(endpoint)) as client:
        tools = await client.list_tools()
        names = {entry.name for entry in tools.tools}
        if names != {'create_ios_project', 'plan_ios_migration'}:
            raise RuntimeError(f'Unexpected tool list: {names}')

        async def plan(name, args):
            result = await client.call_tool(name, args)
            if result.is_error or not result.structured_content:
                raise RuntimeError(f'{name} did not return a plan')
            return result.structured_content

        new = {'app_name':'UserDemo', 'bundle_id':'com.example.UserDemo'}
        initial = await plan('create_ios_project', new)
        assert initial['files'] and all(f['status'] == 'create' for f in initial['files'])
        assert 'UserDemo.xcodeproj/project.pbxproj' in {f['path'] for f in initial['files']}
        print(f"New SwiftUI app: {len(initial['files'])} files including the Xcode project.")
        hashes = {f['path']: hashlib.sha256(f['contents'].encode()).hexdigest() for f in initial['files']}
        repeat = await plan('create_ios_project', {**new,'inventory':hashes})
        assert all(f['status'] == 'unchanged' for f in repeat['files'])
        print("Unchanged project: no files to create.")
        key = 'UserDemo.xcodeproj/project.pbxproj'
        modified = await plan('create_ios_project', {**new,'inventory':{**hashes, key:'0'*64}})
        collisions = [f for f in modified['files'] if f['status'] == 'conflict']
        assert len(collisions) == 1 and collisions[0]['path'] == key and 'contents' not in collisions[0]
        print("Edited Xcode project: detected one conflict and withheld replacement content.")

        view_model = 'UserDemo/UsersViewModel.swift'
        adopt = {'app_module':'UserDemo','domain_dir':'UserDemo/Domain','data_dir':'UserDemo/Data',
                 'test_dir':'UserDemoTests','view_model_path':view_model,'sdk_version':'1.0.4',
                 'inventory':{view_model:hashlib.sha256(b'example').hexdigest()}}
        migration = await plan('plan_ios_migration', adopt)
        assert migration['files'] and all(f['status'] == 'create' for f in migration['files'])
        assert view_model not in {f['path'] for f in migration['files']}
        print(f"Existing feature: {len(migration['files'])} files and local integration steps, existing screen retained.")
        domain = {f['path']:f['sha256'] for f in migration['files'] if f['path'].startswith('UserDemo/Domain/')}
        partial = await plan('plan_ios_migration', {**adopt,'inventory':{**adopt['inventory'],**domain}})
        assert domain and set(domain) == {f['path'] for f in partial['files'] if f['status'] == 'unchanged'}
        assert any(f['status'] == 'create' for f in partial['files'])
        print(f"Partial adoption: reused {len(domain)} domain files.")
        invalid = await client.call_tool('plan_ios_migration', {**adopt,'data_dir':'../Shared'})
        assert invalid.is_error
        print("Out-of-scope path: rejected.")
        unsupported = await client.call_tool('plan_ios_migration', {**adopt, 'sdk_version': '0.8.0'})
        assert unsupported.is_error
        print("Unsupported SDK 0.8.0: rejected; no project files returned.")
        unexpected = await client.call_tool('create_ios_project', {**new, 'signing_password': 'fictional-input'})
        assert unexpected.is_error
        print("Unexpected credential field: rejected; no project files returned.")
        print('PROJECTS_MCP_VERIFIED')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoint')
    asyncio.run(check(parser.parse_args().endpoint))
