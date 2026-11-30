"""Preview or materialize a Projects plan in a local checkout (macOS or Linux)."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import secrets
import unicodedata

from .inputs import relative_path
from .planner import plan_migration, plan_project


def digest(path):
    with path.open('rb') as source:
        return stream_digest(source)


def stream_digest(source):
    hasher = hashlib.sha256()
    for block in iter(lambda: source.read(65536), b''):
        hasher.update(block)
    return hasher.hexdigest()


def folded(name):
    return unicodedata.normalize('NFC', name).casefold()


def local_path(root, relative):
    parts = relative_path(relative, 'output path').split('/')
    current = root
    for part in parts:
        if current.exists():
            if not current.is_dir():
                raise ValueError(f'File blocks target directory: {current}')
            for entry in current.iterdir():
                if entry.name != part and folded(entry.name) == folded(part):
                    raise ValueError(f'Case or Unicode collision: {entry.name} / {part}')
        current = current / part
        if current.is_symlink():
            raise ValueError(f'Symbolic link in output path: {relative}')
    if current.exists() and not stat.S_ISREG(current.stat().st_mode):
        raise ValueError(f'Expected a regular file: {relative}')
    return current


def plan_at(root, args):
    inventory = {}
    if args.mode == 'new':
        def render():
            return plan_project(app_name=args.app_name, bundle_id=args.bundle_id, inventory=inventory)
    else:
        inventory[args.view_model] = digest(local_path(root, args.view_model))

        def render():
            return plan_migration(app_module=args.app_module, domain_dir=args.domain_dir,
                                  data_dir=args.data_dir, test_dir=args.test_dir, inventory=inventory,
                                  view_model_path=args.view_model, sdk_version=args.sdk_version)
    first = render()
    for item in first['files']:
        path = local_path(root, item['path'])
        if path.exists():
            inventory[item['path']] = digest(path)
    return render()


def destination_parent(stack, root_fd, relative, created_dirs):
    """Keep each destination parent anchored to the chosen filesystem directory."""
    directory = root_fd
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parts = relative.split('/')
    for name in parts[:-1]:
        try:
            child = os.open(name, flags, dir_fd=directory)
        except FileNotFoundError:
            try:
                os.mkdir(name, dir_fd=directory)
                created_dirs.append((directory, name, os.stat(name, dir_fd=directory, follow_symlinks=False)))
            except FileExistsError:
                pass
            child = os.open(name, flags, dir_fd=directory)
        stack.callback(os.close, child)
        directory = child
    return directory, parts[-1]


def apply_plan(root, plan):
    """Create new files only. A preflight conflict stops the whole plan."""
    adoption = plan.get('adoption', {})
    if adoption.get('issues') or adoption.get('status') in ('review_required', 'invalid_receipt'):
        raise ValueError('The integration needs review. Check the paths reported in the preview.')
    files = plan['files']
    conflicts = [item['path'] for item in files if item['status'] == 'conflict']
    if conflicts:
        raise ValueError('Existing files differ: ' + ', '.join(conflicts))
    if plan.get('has_conflicts'):
        raise ValueError('Resolve the conflicts reported in the preview before applying.')
    pending = []
    for item in files:
        target = local_path(root, item['path'])
        if target.exists():
            expected = item['adopted_sha256'] if item['status'] == 'retained' else item['sha256']
            if digest(target) != expected:
                raise ValueError(f'File changed after planning: {item["path"]}')
        elif item['status'] == 'create':
            content = item['contents'].encode('utf-8')
            if hashlib.sha256(content).hexdigest() != item['sha256']:
                raise ValueError(f'Unexpected content hash: {item["path"]}')
            pending.append((item, content))
        else:
            raise ValueError(f'File disappeared after planning: {item["path"]}')
    if not pending:
        return 0
    root.mkdir(parents=True, exist_ok=True)
    # Keep the staging and destination directories open until rollback has finished.
    # link() publishes complete files atomically and cannot overwrite another writer.
    with ExitStack() as stack:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        root_fd = os.open(root, flags)
        stack.callback(os.close, root_fd)
        temporary = '.cleannetwork-' + secrets.token_hex(12)
        os.mkdir(temporary, 0o700, dir_fd=root_fd)
        stack.callback(os.rmdir, temporary, dir_fd=root_fd)
        staging = os.open(temporary, flags, dir_fd=root_fd)
        stack.callback(os.close, staging)
        committed, created_dirs = [], []
        try:
            for n, (_, content) in enumerate(pending):
                name = str(n)
                fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666, dir_fd=staging)
                stack.callback(os.unlink, name, dir_fd=staging)
                with os.fdopen(fd, 'wb') as target:
                    target.write(content)
            for n, (item, _) in enumerate(pending):
                local_path(root, item['path'])
                parent, leaf = destination_parent(stack, root_fd, item['path'], created_dirs)
                os.link(str(n), leaf, src_dir_fd=staging, dst_dir_fd=parent, follow_symlinks=False)
                committed.append((parent, leaf, os.stat(str(n), dir_fd=staging), item['sha256']))
            for (item, _), (_, _, original, _) in zip(pending, committed):
                if not os.path.samestat(local_path(root, item['path']).stat(), original):
                    raise ValueError(f'Destination changed during application: {item["path"]}')
        except (OSError, ValueError):
            for directory, leaf, original, expected in reversed(committed):
                try:
                    current = os.stat(leaf, dir_fd=directory, follow_symlinks=False)
                    if not os.path.samestat(current, original):
                        continue
                    fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                    with os.fdopen(fd, 'rb') as recorded:
                        if (os.path.samestat(os.fstat(fd), original)
                                and stream_digest(recorded) == expected
                                and os.path.samestat(os.stat(leaf, dir_fd=directory, follow_symlinks=False), original)):
                            os.unlink(leaf, dir_fd=directory)
                except OSError:
                    pass
            for directory, name, original in reversed(created_dirs):
                try:
                    current = os.stat(name, dir_fd=directory, follow_symlinks=False)
                    if os.path.samestat(current, original):
                        os.rmdir(name, dir_fd=directory)
                except OSError:
                    pass  # A concurrent writer can legitimately populate the directory.
            raise
    return len(committed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='Consumer directory')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--record-adoption', action='store_true',
                        help='Record the existing files after locally reviewing and testing an adoption')
    action.add_argument('--apply', action='store_true', help='Create missing template files after checking for conflicts')
    modes = parser.add_subparsers(dest='mode', required=True)
    new = modes.add_parser('new', help='Generate a SwiftUI starter')
    new.add_argument('app_name')
    new.add_argument('bundle_id')
    adopt = modes.add_parser('adopt', help='Prepare the Users files and local integration steps')
    for flag in ('app-module', 'domain-dir', 'data-dir', 'test-dir', 'view-model', 'sdk-version'):
        adopt.add_argument('--' + flag, required=True)
    adopt.add_argument('--watch', action='append', default=None, metavar='PATH',
                       help='Also track this reviewed project, composition or test file when recording')
    args = parser.parse_args()
    if args.record_adoption and args.mode != 'adopt':
        parser.error('--record-adoption requires adopt')
    if getattr(args, 'watch', []) and not args.record_adoption:
        parser.error('--watch requires --record-adoption')
    try:
        if args.root.is_symlink():
            raise ValueError('Choose the actual workspace directory instead of a symbolic link.')
        root = args.root.resolve()
        plan = plan_at(root, args)
        if args.mode == 'adopt':
            from .adoption import record_adoption, reconcile_adoption
            if args.record_adoption:
                receipt = record_adoption(root, plan, watch_paths=args.watch)
                print(f'Recorded reviewed integration in {receipt}', file=sys.stderr)
            plan = reconcile_adoption(root, plan)
        if args.apply:
            count = apply_plan(root, plan)
            print(f'Created {count} files.', file=sys.stderr)
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
