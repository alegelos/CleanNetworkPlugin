"""Deterministic, metadata-only plans for the supported iOS reference feature.

This module neither reads a checkout nor applies edits. Hash equality only proves
that selected bytes match the template; it cannot prove a host integration works.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from . import render
from .inputs import MAX_PATH_BYTES, PlanError, identifier, bundle_identifier, relative_path


SCHEMA_VERSION = 1
PROFILE_VERSION = 1
SUPPORTED_SDK_VERSION = "1.0.4"
MAX_INVENTORY_FILES = 2_000
MAX_RENDERED_FILES = 128
MAX_FILE_BYTES = 256 * 1024
MAX_RENDERED_BYTES = 1024 * 1024

_SHA256 = re.compile(r"[A-Fa-f0-9]{64}\Z", re.ASCII)


def _key(path: str) -> tuple[str, ...]:
    return tuple(unicodedata.normalize("NFC", part.casefold()) for part in path.split("/"))


def _path_index(paths: list[str]) -> dict[tuple[str, ...], tuple[str, bool]]:
    """Index files and implicit directories, rejecting aliases and file/dir clashes."""
    index: dict[tuple[str, ...], tuple[str, bool]] = {}
    for path in sorted(paths):
        parts = path.split("/")
        key = _key(path)
        for length in range(1, len(parts) + 1):
            prefix = "/".join(parts[:length])
            entry = (prefix, length == len(parts))
            previous = index.get(key[:length])
            if previous is not None and previous != entry:
                raise PlanError(
                    "path_collision",
                    "Paths contain a case/Unicode alias or a file that is also used as a directory.",
                )
            index[key[:length]] = entry
    return index


def _inventory(value: dict[str, str] | None, *, optional: bool = False) -> dict[str, str]:
    if value is None and optional:
        return {}
    if not isinstance(value, dict):
        raise PlanError("invalid_inventory", "inventory must map relative file paths to SHA-256 strings.")
    if len(value) > MAX_INVENTORY_FILES:
        raise PlanError("limit_exceeded", "inventory may contain at most 2000 selected files.")
    result = {}
    for path, digest in value.items():
        relative_path(path, "inventory path")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise PlanError("invalid_hash", "Every inventory hash must contain exactly 64 hexadecimal characters.")
        result[path] = digest.lower()
    _path_index(list(result))
    return result


def _roots(domain_dir: str, data_dir: str, test_dir: str) -> None:
    roots = [domain_dir, data_dir, test_dir]
    for field, root in zip(("domain_dir", "data_dir", "test_dir"), roots):
        relative_path(root, field)
    keys = [_key(root) for root in roots]
    for position, left in enumerate(keys):
        for right in keys[position + 1:]:
            if left[:len(right)] == right or right[:len(left)] == left:
                raise PlanError("path_collision", "Domain, Data and test directories must be distinct and nonoverlapping.")
    # Disjoint roots must not spell a shared ancestor differently either.
    _path_index([root + "/__root_boundary__" for root in roots])


def _files(generated: dict[str, str], inventory: dict[str, str]) -> list[dict]:
    if not isinstance(generated, dict) or not generated:
        raise PlanError("invalid_rendered_files", "The renderer must return a nonempty file mapping.")
    if len(generated) > MAX_RENDERED_FILES:
        raise PlanError("limit_exceeded", "The rendered plan exceeds 128 files.")
    encoded: dict[str, bytes] = {}
    total = 0
    for path, contents in generated.items():
        relative_path(path, "rendered path")
        if not isinstance(contents, str):
            raise PlanError("invalid_rendered_files", "Rendered file contents must be UTF-8 strings.")
        if len(contents) > MAX_FILE_BYTES:
            raise PlanError("limit_exceeded", "Rendered contents exceed the file byte limit.")
        try:
            data = contents.encode("utf-8")
        except UnicodeEncodeError:
            raise PlanError("invalid_rendered_files", "Rendered file contents must be valid UTF-8.") from None
        total += len(data)
        if len(data) > MAX_FILE_BYTES or total > MAX_RENDERED_BYTES:
            raise PlanError("limit_exceeded", "Rendered contents exceed the file or total byte limit.")
        encoded[path] = data
    _path_index(list(generated))
    existing = _path_index(list(inventory))
    files = []
    for path in sorted(generated):
        key = _key(path)
        parts = path.split("/")
        status = "create"
        for length in range(1, len(parts) + 1):
            previous = existing.get(key[:length])
            if previous is None:
                continue
            previous_path, is_file = previous
            if (previous_path != "/".join(parts[:length])
                    or is_file != (length == len(parts))):
                status = "conflict"
                break
        digest = hashlib.sha256(encoded[path]).hexdigest()
        if status != "conflict" and path in inventory:
            status = "unchanged" if inventory[path] == digest else "conflict"
        entry = {"path": path, "status": status, "sha256": digest}
        if path in inventory:
            entry["existing_sha256"] = inventory[path]
        if status == "create":
            entry["contents"] = generated[path]
        files.append(entry)
    return files


def _step(identifier: str, title: str, condition: str, action: str,
          paths: list[str], verification: str) -> dict:
    return {
        "id": identifier,
        "title": title,
        "status": "local_review_required",
        "condition": condition,
        "action": action,
        "paths": paths,
        "verification": verification,
    }


def _plan(kind: str, context: dict, generated: dict[str, str],
          inventory: dict[str, str], steps: list[dict]) -> dict:
    files = _files(generated, inventory)
    return {
        "schema_version": SCHEMA_VERSION,
        "profile": "ios-users",
        "profile_version": PROFILE_VERSION,
        "kind": kind,
        "context": context,
        "sdk": {
            "version": SUPPORTED_SDK_VERSION,
            "package_url": "https://github.com/alegelos/iOSCleanNetwork.git",
            "runtime_product": "iOSCleanNetwork",
            "testing_product": "iOSCleanNetworkTesting",
        },
        "example": {
            "method": "GET", "path": "/users",
            "response": "JSON array of objects with id: Int and name: String",
            "domain_method": "UserProviderProtocol.getUsers() async throws -> [User]",
            "scope": "Fictional reference contract; adapt other APIs in the local checkout.",
        },
        "files": files,
        "has_conflicts": any(file["status"] == "conflict" for file in files),
        "summary": {
            status: sum(file["status"] == status for file in files)
            for status in ("create", "unchanged", "conflict")
        },
        "application": {
            "policy": "create_only",
            "preconditions": [
                "Resolve every path under the chosen local project root; reject symlinks and directory aliases before writing.",
                "Recheck current files and directories immediately before applying. An unlisted path is unknown, not proven absent.",
                "Create only absent paths marked create. Do not overwrite conflict or unchanged entries; resolve conflicts locally.",
                "Inspect each manual step locally and skip it when already applied; hashes do not establish semantic completion.",
            ],
        },
        "steps": steps,
        "verification": {
            "performed": ["input_validation", "rendered_path_validation", "sha256_comparison"],
            "not_performed": [
                "local_filesystem_and_symlink_inspection", "source_semantic_review",
                "xcode_target_membership", "swift_build", "tests", "live_backend_requests",
            ],
            "inventory_scope": "Only supplied file hashes were compared; contents and unlisted files were not inspected.",
        },
    }


def plan_project(*, app_name: str, bundle_id: str,
                 inventory: dict[str, str] | None = None) -> dict:
    """Plan a complete reference app without accessing or changing a checkout."""
    app_name = identifier(app_name, "app_name")
    bundle_id = bundle_identifier(bundle_id)
    inventory = _inventory(inventory, optional=True)
    steps = [
        _step(
            "project_configuration", "Review the generated Xcode app and test targets",
            "Run when project settings or package products have not already been reviewed locally.",
            "Open the generated Xcode project with a Swift 6.2+ Apple toolchain. Resolve iOSCleanNetwork 1.0.4, retain the app/test target wiring and select signing only if the chosen destination requires it.",
            [app_name + ".xcodeproj"],
            "Build the application and its tests on an available iOS simulator; check package resolution and target membership.",
        ),
        _step(
            "reference_backend", "Choose fixture demo or an explicitly configured backend",
            "Run when choosing how to execute this reference app; skip configuration already applied.",
            "The new app starts with fictional fixtures. Set USER_API_BASE_URL in the Run scheme only for a backend matching GET /users and its documented JSON contract. For a different API, adapt local Domain/Data code, request construction, authentication and tests before enabling it.",
            [],
            "Exercise loading, success and failure states locally. Fixture success does not validate a live backend.",
        ),
        _step(
            "project_validation", "Validate the generated application",
            "Run after applying or adapting files, or when no current local validation evidence exists.",
            "Execute the generated request, provider and presentation tests and the host project's required checks. Do not use a production API for deterministic tests.",
            [app_name + ".xcodeproj"],
            "Record the exact code state, toolchain, simulator, commands and test results; report unvalidated live behavior.",
        ),
    ]
    return _plan("project", {"app_name": app_name, "bundle_id": bundle_id},
                 render.render_project(app_name, bundle_id), inventory, steps)


def plan_migration(*, app_module: str, domain_dir: str, data_dir: str,
                   test_dir: str, inventory: dict[str, str],
                   view_model_path: str, sdk_version: str) -> dict:
    """Plan a bounded feature adaptation, preserving the existing presentation."""
    app_module = identifier(app_module, "app_module")
    _roots(domain_dir, data_dir, test_dir)
    inventory = _inventory(inventory)
    view_model_path = relative_path(view_model_path, "view_model_path")
    if not view_model_path.endswith(".swift") or view_model_path not in inventory:
        raise PlanError("invalid_view_model", "view_model_path must name an existing .swift file in the supplied inventory.")
    if sdk_version not in (SUPPORTED_SDK_VERSION, "v" + SUPPORTED_SDK_VERSION):
        raise PlanError("unsupported_sdk_version", "This profile supports only iOSCleanNetwork 1.0.4; inspect other SDK versions locally.")
    generated = render.render_feature(app_module, domain_dir, data_dir, test_dir)
    if isinstance(generated, dict) and view_model_path in generated:
        raise PlanError("path_collision", "The existing ViewModel cannot also be a generated feature file.")
    if isinstance(generated, dict):
        for path in generated:
            relative_path(path, "rendered path")
            if not any(path.startswith(root + "/") for root in (domain_dir, data_dir, test_dir)):
                raise PlanError("invalid_rendered_files", "Feature files must stay within the selected Domain, Data and test directories.")
    steps = [
        _step(
            "api_contract", "Adapt the reference contract to the existing feature",
            "Run before integration unless the actual API, Domain contract and local adaptations have already been reviewed.",
            "This artifact implements fictional GET /users returning [{id: Int, name: String}]. Inspect the real endpoint/schema and existing types locally. Reuse compatible Domain contracts; adapt setup/provider/response mapping and tests for other APIs, request DTOs, authentication or pagination. Preserve public API and the existing backend. These adaptations are not performed by this plan.",
            [domain_dir, data_dir, test_dir],
            "Compare the local request/response mapping with the real API evidence and ensure Domain imports neither Data nor the SDK.",
        ),
        _step(
            "sdk_and_targets", "Reuse the SDK dependency and host targets",
            "Apply only missing package-product or target membership changes; skip wiring already present.",
            "Inspect the local project and resolved package. Reuse iOSCleanNetwork 1.0.4 and the existing app/test targets; add iOSCleanNetwork to the target compiling Data and iOSCleanNetworkTesting only to the test target when absent. Keep Domain/Data as folders in the supplied app module; if the host separates modules, adapt imports/access control locally instead of introducing duplicate modules. Add generated production sources to the app target and test sources only to its test target.",
            [domain_dir, data_dir, test_dir],
            "Build the affected targets with Swift 6.2+ and confirm package products and access control resolve without duplicate dependencies.",
        ),
        _step(
            "view_model_injection", "Inject the Domain provider into the existing ViewModel",
            "Apply only if the existing ViewModel does not already use the equivalent Domain provider and data flow.",
            "Inspect the ViewModel locally and retain its public interface, state and isolation conventions. Inject any UserProviderProtocol through its existing initializer or DI mechanism, call try await provider.getUsers() from its current loading action, and map [User] into its established loading/success/error states. Keep transport DTOs and SDK imports out of presentation. Reuse equivalent existing contracts instead of adding a second ViewModel.",
            [view_model_path, domain_dir],
            "Run focused ViewModel tests with a Domain provider stub or spy for success and failure; preserve existing cancellation and actor behavior.",
        ),
        _step(
            "composition", "Connect the existing composition root to the real provider",
            "Apply only if the existing DI registration does not already provide the intended live implementation.",
            "Locate the current composition root locally. Construct UserAPIProvider(baseURL: existingBaseURL, session: existingNetworkSession) or adapt the host's equivalent factory, then inject it into the existing ViewModel. Preserve the current backend, authentication, session configuration and environment selection. Use URLSession.shared only when it matches the host's transport policy. Keep MockedURLSession and fixtures in tests or an explicit demo mode; never switch the existing app's default to fixtures.",
            [data_dir, view_model_path],
            "Inspect the actual DI registration and exercise the affected screen using the intended environment; hashes cannot prove that the ViewModel uses the provider.",
        ),
        _step(
            "test_resources", "Wire deterministic tests and fixture resources",
            "Apply only missing test memberships, imports and resource settings; skip equivalent settings already present.",
            f"Add {test_dir}/Resources/Users.json to the Xcode test bundle's resources. Keep the setup fixture conformance and spies in that test target; tests use @testable import {app_module} and Bundle(for: FixtureBundleMarker.self). For a SwiftPM host, adapt resource processing and Bundle.module locally. Preserve the real provider under test and inject deterministic sessions for failures.",
            [test_dir],
            "Execute request construction, provider decoding/mapping/error and existing ViewModel tests, confirming fixtures load from the test bundle.",
        ),
        _step(
            "migration_validation", "Validate the existing app after local integration",
            "Run after any generated or manual edit, or when current local validation evidence is missing.",
            "Build the affected app and test targets, run the host's mandatory checks and test the existing screen's loading/success/error flow on an available iOS simulator. Re-run only affected checks after corrections. Report actual local results separately from this generated plan.",
            [view_model_path, domain_dir, data_dir, test_dir],
            "Record the code state, commands, simulator and results. This service has not compiled the host, verified manual integration or contacted its backend.",
        ),
    ]
    return _plan(
        "migration",
        {"app_module": app_module, "domain_dir": domain_dir, "data_dir": data_dir,
         "test_dir": test_dir, "view_model_path": view_model_path},
        generated, inventory, steps,
    )
