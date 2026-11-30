"""Record/check explicitly reviewed local adoptions using only file hashes.

This standalone, stdlib-only helper never edits consumer source files. Call
``record`` only after reviewing the integration and passing its local checks.
The receipt records that caller-selected snapshot; it is not proof of semantic
correctness or evidence that tests were run. ``check`` never creates a receipt.
"""

from __future__ import annotations

import argparse
import copy
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata


RECEIPT_VERSION = 1
MAX_PLAN_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_ADOPTED_FILE_BYTES = 16 * 1024 * 1024
MAX_FILES = 128
MAX_WATCH_FILES = 64
_HEX = re.compile(r"[a-fA-F0-9]{64}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z", re.ASCII)
_STATUSES = {"create", "unchanged", "conflict", "retained"}
_RECEIPT_DIR = ".cleannetwork"


class AdoptionError(ValueError):
    """A bounded validation or local-filesystem failure, without source data."""

    def __init__(self, code: str, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.path = path


def _canonical(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise AdoptionError("invalid_json", "Expected finite, valid UTF-8 JSON data.") from None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash(value: object) -> str:
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise AdoptionError("invalid_hash", "Expected a 64-character SHA-256 hexadecimal digest.")
    return value.lower()


def _fold(value: str) -> str:
    return unicodedata.normalize("NFC", value.casefold())


def _relative(value: object) -> str:
    if not isinstance(value, str) or not value or len(value) > 512:
        raise AdoptionError("invalid_path", "Expected a bounded repository-relative file path.")
    try:
        if len(value.encode("utf-8")) > 512 or unicodedata.normalize("NFC", value) != value:
            raise AdoptionError("invalid_path", "Paths must be bounded, NFC-normalized UTF-8.")
        parts = value.split("/")
        if len(parts) > 16:
            raise AdoptionError("invalid_path", "Path nesting exceeds the supported limit.")
        for part in parts:
            if (not part or part in {".", ".."} or part != part.strip() or part.endswith(".")
                    or _fold(part) in {".git", ".hg", ".svn", _RECEIPT_DIR}
                    or len(part.encode("utf-8")) > 128
                    or any(char not in "._-+ " and unicodedata.category(char)[0] not in "LMN"
                           for char in part)):
                raise AdoptionError("invalid_path", "A path contains an unsafe component.")
    except UnicodeEncodeError:
        raise AdoptionError("invalid_path", "Paths must be valid UTF-8.") from None
    return value


def _path_index(paths: list[str]) -> None:
    index = {}
    for path in sorted(paths):
        parts = path.split("/")
        for length in range(1, len(parts) + 1):
            key = tuple(_fold(part) for part in parts[:length])
            entry = ("/".join(parts[:length]), length == len(parts))
            if key in index and index[key] != entry:
                raise AdoptionError("path_collision", "Paths alias each other or use a file as a directory.")
            index[key] = entry


def _model(plan: dict) -> dict:
    if not isinstance(plan, dict) or len(_canonical(plan)) > MAX_PLAN_BYTES:
        raise AdoptionError("invalid_plan", "Expected a plan JSON object of at most 2 MiB.")
    if (type(plan.get("schema_version")) is not int or plan["schema_version"] != 1
            or plan.get("profile") != "ios-users"
            or type(plan.get("profile_version")) is not int
            or not 1 <= plan["profile_version"] <= 1000
            or plan.get("kind") not in ("project", "migration")):
        raise AdoptionError("invalid_plan", "Unsupported plan schema, profile or kind.")
    context = plan.get("context")
    migration = plan["kind"] == "migration"
    keys = ({"app_module", "domain_dir", "data_dir", "test_dir", "view_model_path"}
            if migration else {"app_name", "bundle_id"})
    if not isinstance(context, dict) or set(context) != keys:
        raise AdoptionError("invalid_plan", "The plan context does not match its profile.")
    module = context["app_module" if migration else "app_name"]
    if not isinstance(module, str) or not _IDENTIFIER.fullmatch(module):
        raise AdoptionError("invalid_plan", "The app/module name must be a bounded Swift identifier.")
    if migration:
        roots = [_relative(context[key]) for key in ("domain_dir", "data_dir", "test_dir")]
        _path_index([root + "/__boundary__" for root in roots])
        for offset, left in enumerate(roots):
            for right in roots[offset + 1:]:
                if (_fold(left) == _fold(right) or _fold(left).startswith(_fold(right) + "/")
                        or _fold(right).startswith(_fold(left) + "/")):
                    raise AdoptionError("invalid_plan", "Migration roots must be distinct and nonoverlapping.")
        view_model = _relative(context["view_model_path"])
        if not view_model.endswith(".swift"):
            raise AdoptionError("invalid_plan", "The selected ViewModel must be a Swift file.")
    else:
        bundle = context["bundle_id"]
        if not isinstance(bundle, str) or len(bundle) > 249 or not re.fullmatch(r"[A-Za-z0-9.-]+", bundle):
            raise AdoptionError("invalid_plan", "The bundle identifier is invalid.")
        roots = [module, module + "Tests", module + ".xcodeproj"]
        view_model = None
    sdk = plan.get("sdk")
    if (not isinstance(sdk, dict) or not isinstance(sdk.get("version"), str)
            or not re.fullmatch(r"[A-Za-z0-9.+-]{1,64}", sdk["version"])):
        raise AdoptionError("invalid_plan", "The plan must identify its SDK version.")
    raw_files = plan.get("files")
    if not isinstance(raw_files, list) or not 1 <= len(raw_files) <= MAX_FILES:
        raise AdoptionError("invalid_plan", "A plan must contain between 1 and 128 files.")
    files = {}
    for item in raw_files:
        if not isinstance(item, dict):
            raise AdoptionError("invalid_plan", "Each planned file must be an object.")
        path = _relative(item.get("path"))
        digest = _hash(item.get("sha256"))
        if not isinstance(item.get("status"), str) or item["status"] not in _STATUSES:
            raise AdoptionError("invalid_plan", "A planned file has an unsupported status.")
        if path in files or path == view_model:
            raise AdoptionError("path_collision", "Planned file paths must be unique and separate from the selected ViewModel.")
        if not any(path.startswith(root + "/") for root in roots):
            if migration or path not in {"README.md", ".gitignore"}:
                raise AdoptionError("invalid_plan", "A generated file is outside the profile's selected roots.")
        if "contents" in item:
            if not isinstance(item["contents"], str):
                raise AdoptionError("invalid_plan", "Planned contents must be UTF-8 text.")
            try:
                content_digest = _sha(item["contents"].encode("utf-8"))
            except UnicodeEncodeError:
                raise AdoptionError("invalid_plan", "Planned contents must be valid UTF-8.") from None
            if content_digest != digest:
                raise AdoptionError("invalid_plan", "Planned contents do not match their template digest.")
        elif item["status"] == "create":
            raise AdoptionError("invalid_plan", "A create entry must contain its template contents.")
        files[path] = digest
    _path_index(list(files) + ([view_model] if view_model else []))
    identity = {
        "schema_version": plan["schema_version"], "profile": plan["profile"],
        "profile_version": plan["profile_version"], "kind": plan["kind"],
        "context": copy.deepcopy(context), "sdk_version": sdk["version"],
    }
    identity_hash = _sha(_canonical(identity))
    return {
        "identity": identity, "identity_sha256": identity_hash,
        "receipt_path": f"{_RECEIPT_DIR}/adoption-{identity_hash}.json",
        "files": dict(sorted(files.items())), "view_model": view_model,
        "template_set_sha256": _sha(_canonical(dict(sorted(files.items())))),
    }


def _aliases(directory: int, name: str, relative: str) -> None:
    for existing in os.listdir(directory):
        if existing != name and _fold(existing) == _fold(name):
            raise AdoptionError("path_collision", "A local path has a case or Unicode alias.", relative)


def _open_directory(parent: int, name: str, relative: str) -> int:
    _aliases(parent, name, relative)
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode):
            raise AdoptionError("symlink", "Symbolic links are not allowed in recorded paths.", relative)
        if not stat.S_ISDIR(info.st_mode):
            raise AdoptionError("path_collision", "A file blocks a required directory.", relative)
        return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    except FileNotFoundError:
        raise AdoptionError("missing_file", "A required local path is missing.", relative) from None
    except OSError:
        raise AdoptionError("unsafe_path", "A directory cannot be safely opened.", relative) from None


@contextmanager
def _root(root: Path, *, allow_missing: bool = False):
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise AdoptionError("unsupported_platform", "This helper requires macOS or a POSIX system with no-follow file access.")
    try:
        absolute = Path(os.path.abspath(os.fspath(root)))
    except (TypeError, ValueError):
        raise AdoptionError("invalid_root", "Expected a local project directory.") from None
    if absolute == Path(absolute.anchor):
        raise AdoptionError("invalid_root", "Select a project directory instead of the filesystem root.")
    descriptor = os.open(absolute.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in absolute.parts[1:]:
            try:
                child = _open_directory(descriptor, part, str(absolute))
            except AdoptionError as exc:
                if allow_missing and exc.code == "missing_file":
                    os.close(descriptor)
                    descriptor = None
                    break
                raise
            os.close(descriptor)
            descriptor = child
        yield absolute, descriptor
    finally:
        if descriptor is not None:
            os.close(descriptor)


@contextmanager
def _parent(root: int | None, relative: str):
    if root is None:
        raise AdoptionError("missing_file", "The local project directory is missing.", relative)
    current = os.dup(root)
    try:
        parts = relative.split("/")
        for part in parts[:-1]:
            child = _open_directory(current, part, relative)
            os.close(current)
            current = child
        _aliases(current, parts[-1], relative)
        yield current, parts[-1]
    finally:
        os.close(current)


def _read(root: int | None, relative: str, limit: int, *, contents: bool = False) -> tuple[str, bytes]:
    with _parent(root, relative) as (parent, name):
        try:
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                raise AdoptionError("symlink", "Symbolic links are not allowed in recorded files.", relative)
            if not stat.S_ISREG(info.st_mode):
                raise AdoptionError("path_collision", "A recorded path must be a regular file.", relative)
            descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except FileNotFoundError:
            raise AdoptionError("missing_file", "A required local file is missing.", relative) from None
        except OSError:
            raise AdoptionError("unsafe_path", "A file cannot be safely opened.", relative) from None
        with os.fdopen(descriptor, "rb") as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise AdoptionError("path_collision", "A recorded path must be a regular file.", relative)
            if before.st_size > limit:
                raise AdoptionError("size_limit", "A local file exceeds the supported byte limit.", relative)
            digest = hashlib.sha256()
            chunks = []
            length = 0
            for chunk in iter(lambda: source.read(65536), b""):
                length += len(chunk)
                if length > limit:
                    raise AdoptionError("size_limit", "A local file exceeds the supported byte limit.", relative)
                digest.update(chunk)
                if contents:
                    chunks.append(chunk)
            after = os.fstat(source.fileno())
            fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
            if any(getattr(before, field) != getattr(after, field) for field in fields):
                raise AdoptionError("file_changed", "A local file changed while its hash was being read.", relative)
            return digest.hexdigest(), b"".join(chunks)


def _digest(root: int | None, relative: str) -> str:
    return _read(root, relative, MAX_ADOPTED_FILE_BYTES)[0]


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AdoptionError("invalid_json", "Duplicate JSON keys are not allowed.")
        result[key] = value
    return result


def _json(data: bytes) -> dict:
    def reject_constant(_value):
        raise ValueError("Non-finite JSON numbers are not allowed")

    try:
        result = json.loads(data.decode("utf-8"), object_pairs_hook=_object,
                            parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise AdoptionError("invalid_json", "The JSON document is invalid or ambiguous.") from None
    if not isinstance(result, dict):
        raise AdoptionError("invalid_json", "Expected a JSON object.")
    return result


def _watches(value: object, model: dict) -> list[str]:
    if not isinstance(value, list) or len(value) > MAX_WATCH_FILES:
        raise AdoptionError("invalid_watch_paths", "watch_paths must be a list of at most 64 relative files.")
    paths = [_relative(path) for path in value]
    if len(set(paths)) != len(paths):
        raise AdoptionError("invalid_watch_paths", "Watch paths must be unique.")
    _path_index(list(model["files"]) + paths + ([model["view_model"]] if model["view_model"] else []))
    return sorted(paths)


def _receipt(root: int | None, model: dict) -> dict | None:
    try:
        _, data = _read(root, model["receipt_path"], MAX_RECEIPT_BYTES, contents=True)
    except AdoptionError as exc:
        if exc.code == "missing_file":
            return None
        raise
    result = _json(data)
    if (set(result) != {"receipt_version", "identity", "template_set_sha256", "files", "view_model", "watched_files"}
            or type(result["receipt_version"]) is not int or result["receipt_version"] != RECEIPT_VERSION
            or _canonical(result["identity"]) != _canonical(model["identity"])):
        raise AdoptionError("invalid_receipt", "The receipt identity or schema does not match this plan.")
    records = result["files"]
    if not isinstance(records, list) or not 1 <= len(records) <= MAX_FILES:
        raise AdoptionError("invalid_receipt", "The receipt file list is invalid.")
    templates = {}
    for item in records:
        if not isinstance(item, dict) or set(item) != {"path", "template_sha256", "adopted_sha256"}:
            raise AdoptionError("invalid_receipt", "A receipt file record is invalid.")
        path = _relative(item["path"])
        if path in templates:
            raise AdoptionError("invalid_receipt", "Receipt paths must be unique.")
        templates[path] = _hash(item["template_sha256"])
        item["template_sha256"] = templates[path]
        item["adopted_sha256"] = _hash(item["adopted_sha256"])
    _path_index(list(templates))
    if _hash(result["template_set_sha256"]) != _sha(_canonical(dict(sorted(templates.items())))):
        raise AdoptionError("invalid_receipt", "The receipt's template-set digest is inconsistent.")
    vm = result["view_model"]
    if model["view_model"] is None:
        if vm is not None:
            raise AdoptionError("invalid_receipt", "This profile context has no selected ViewModel.")
    elif (not isinstance(vm, dict) or set(vm) != {"path", "sha256"}
          or vm["path"] != model["view_model"]):
        raise AdoptionError("invalid_receipt", "The recorded ViewModel does not match this plan.")
    else:
        vm["sha256"] = _hash(vm["sha256"])
    watched = result["watched_files"]
    if not isinstance(watched, list) or len(watched) > MAX_WATCH_FILES:
        raise AdoptionError("invalid_receipt", "The receipt watch list is invalid.")
    for item in watched:
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise AdoptionError("invalid_receipt", "A receipt watch record is invalid.")
        item["sha256"] = _hash(item["sha256"])
    _watches([item["path"] for item in watched], model)
    return result


def _save(root: int, relative: str, data: bytes) -> None:
    if len(data) > MAX_RECEIPT_BYTES:
        raise AdoptionError("size_limit", "The adoption receipt exceeds its byte limit.")
    _aliases(root, _RECEIPT_DIR, relative)
    try:
        os.mkdir(_RECEIPT_DIR, mode=0o700, dir_fd=root)
    except FileExistsError:
        pass
    directory = _open_directory(root, _RECEIPT_DIR, relative)
    name = relative.split("/")[-1]
    temporary = ".adoption-" + os.urandom(16).hex() + ".tmp"
    created = False
    try:
        _aliases(directory, name, relative)
        try:
            info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise AdoptionError("unsafe_path", "An existing receipt must be a regular file.", relative)
        except FileNotFoundError:
            pass
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             mode=0o600, dir_fd=directory)
        created = True
        with os.fdopen(descriptor, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        # replace() replaces the directory entry itself; it never follows a
        # destination symlink introduced between the check above and the rename.
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        created = False
    finally:
        if created:
            os.unlink(temporary, dir_fd=directory)
        os.close(directory)


def record_adoption(root: Path, plan: dict, *, watch_paths: list[str] | None = None) -> Path:
    """Explicitly record current bytes after caller review and successful tests.

    All expected generated files and the selected ViewModel must already exist.
    ``None`` preserves an existing receipt's watch list; an explicit list replaces
    it. Watch the actual project/DI files to include their bytes in later checks.
    No receipt can verify the user's review, test execution or complete wiring.
    """
    model = _model(plan)
    with _root(root) as (absolute, descriptor):
        previous = _receipt(descriptor, model)
        if watch_paths is None:
            watch_paths = [item["path"] for item in previous["watched_files"]] if previous else []
        watched = _watches(watch_paths, model)
        receipt = {
            "receipt_version": RECEIPT_VERSION,
            "identity": model["identity"],
            "template_set_sha256": model["template_set_sha256"],
            "files": [{"path": path, "template_sha256": digest,
                       "adopted_sha256": _digest(descriptor, path)}
                      for path, digest in model["files"].items()],
            "view_model": ({"path": model["view_model"], "sha256": _digest(descriptor, model["view_model"])}
                           if model["view_model"] else None),
            "watched_files": [{"path": path, "sha256": _digest(descriptor, path)} for path in watched],
        }
        _save(descriptor, model["receipt_path"], _canonical(receipt) + b"\n")
        return absolute / model["receipt_path"]


def _issue(code: str, message: str, path: str | None = None) -> dict:
    value = {"code": code, "message": message}
    if path is not None:
        value["path"] = path
    return value


def reconcile_adoption(root: Path, plan: dict) -> dict:
    """Return a copy with retained custom files only for a fully matching receipt.

    ``adoption.no_op`` is limited to recorded files, including explicit watches;
    it is never semantic verification of the whole app. Changed/missing files,
    templates, ViewModel or watch files prevent intact adoption. No writes occur.
    """
    model = _model(plan)
    result = copy.deepcopy(plan)
    issues = []
    receipt = None
    invalid_receipt = False
    current = {}
    with _root(root, allow_missing=True) as (_, descriptor):
        try:
            receipt = _receipt(descriptor, model)
        except AdoptionError:
            invalid_receipt = True
            issues.append(_issue("invalid_receipt", "The local receipt could not be safely validated.", model["receipt_path"]))
        if receipt and receipt["template_set_sha256"].lower() != model["template_set_sha256"]:
            issues.append(_issue("template_changed", "The current template files or their hashes differ from the recorded profile."))
        for item in result["files"]:
            path = item["path"]
            previous_status = item["status"]
            item["sha256"] = model["files"][path]
            item.pop("adopted_sha256", None)
            item.pop("existing_sha256", None)
            try:
                actual = _digest(descriptor, path)
            except AdoptionError as exc:
                if exc.code == "missing_file" and previous_status == "create" and receipt is None and not invalid_receipt:
                    item["status"] = "create"
                    continue
                item["status"] = "conflict"
                item.pop("contents", None)
                issues.append(_issue(exc.code, str(exc), path))
                continue
            current[path] = actual
            item["existing_sha256"] = actual
            item["status"] = "unchanged" if actual == model["files"][path] else "conflict"
            item.pop("contents", None)
        if model["view_model"]:
            path = model["view_model"]
            try:
                actual = _digest(descriptor, path)
                if receipt and actual != receipt["view_model"]["sha256"]:
                    issues.append(_issue("view_model_changed", "The selected ViewModel changed after local adoption was recorded.", path))
            except AdoptionError as exc:
                issues.append(_issue(exc.code, str(exc), path))
        if receipt:
            for item in receipt["files"]:
                path = item["path"]
                if path in current and current[path] != item["adopted_sha256"]:
                    issues.append(_issue("adopted_file_changed", "An adopted file changed after the local snapshot was recorded.", path))
            for item in receipt["watched_files"]:
                path = item["path"]
                try:
                    if _digest(descriptor, path) != item["sha256"]:
                        issues.append(_issue("watched_file_changed", "A watched project or DI file changed after local adoption was recorded.", path))
                except AdoptionError as exc:
                    issues.append(_issue(exc.code, str(exc), path))
    intact = receipt is not None and not issues and len(current) == len(model["files"])
    if intact:
        for item in result["files"]:
            if current[item["path"]] != model["files"][item["path"]]:
                item["status"] = "retained"
                item["adopted_sha256"] = current[item["path"]]
    status = ("invalid_receipt" if invalid_receipt else "intact" if intact
              else "review_required" if receipt else "unrecorded")
    result["summary"] = {
        state: sum(item["status"] == state for item in result["files"])
        for state in ("create", "unchanged", "conflict", "retained")
    }
    result["has_conflicts"] = bool(result["summary"]["conflict"] or issues)
    watched = sorted(item["path"] for item in receipt["watched_files"]) if receipt else []
    result["adoption"] = {
        "receipt_version": RECEIPT_VERSION,
        "receipt_path": model["receipt_path"],
        "identity_sha256": model["identity_sha256"],
        "template_set_sha256": model["template_set_sha256"],
        "status": status,
        "no_op": intact,
        "no_op_scope": "recorded_files_only",
        "manual_review_required": not intact,
        "watch_paths": watched,
        "wiring_coverage": "explicit_watch_paths" if watched else "not_recorded",
        "issues": issues,
        "verification": "Local byte hashes match a caller-recorded snapshot only. Review, tests and complete wiring are not semantically verified or re-run.",
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("record", "check"):
        command = commands.add_parser(name)
        command.add_argument("--root", type=Path, required=True, help="Local consumer project directory")
        command.add_argument("--plan", type=Path, required=True, help="Saved JSON plan; no request is sent to a service")
        if name == "record":
            command.add_argument("--watch", action="append", default=None, metavar="RELATIVE_FILE",
                                 help="Also record project/DI file bytes; repeat for multiple files. Existing watches are kept when omitted.")
    args = parser.parse_args(argv)
    try:
        # The user selects the input document's directory; resolve its location
        # so normal macOS aliases such as /tmp and /var work. The document itself
        # still uses O_NOFOLLOW. Consumer paths and receipts never follow links.
        plan_file = Path(os.path.abspath(args.plan))
        plan_directory = plan_file.parent.resolve(strict=True)
        with _root(plan_directory) as (_, descriptor):
            _, payload = _read(descriptor, plan_file.name, MAX_PLAN_BYTES, contents=True)
        plan = _json(payload)
        if args.command == "record":
            path = record_adoption(args.root, plan, watch_paths=args.watch)
            result = {"status": "recorded", "receipt_path": str(path)}
        else:
            result = reconcile_adoption(args.root, plan)
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    except (AdoptionError, OSError) as exc:
        code = exc.code if isinstance(exc, AdoptionError) else "filesystem_error"
        print(f"adoption: {code}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
