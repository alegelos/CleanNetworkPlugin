"""Planner contracts, safety boundaries and repeat-application regressions."""

from __future__ import annotations

import hashlib
import json
import unittest
from unittest.mock import patch

from project_tools import planner


def sha(contents: str) -> str:
    return hashlib.sha256(contents.encode("utf-8")).hexdigest()


def feature_files(app_module: str, domain_dir: str, data_dir: str,
                  test_dir: str) -> dict[str, str]:
    return {
        f"{domain_dir}/Models/User.swift": "struct User {}\n",
        f"{data_dir}/APIs/UserAPI/UserAPIProvider.swift": "struct UserAPIProvider {}\n",
        f"{test_dir}/UserAPIProviderTests.swift": f"@testable import {app_module}\n",
    }


class PlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project_files = {
            "Demo/App.swift": "struct DemoApp {}\n",
            "DemoTests/ProviderTests.swift": "import Testing\n",
        }
        self.project_renderer = self.enterContext(patch(
            "project_tools.planner.render.render_project", return_value=self.project_files,
        ))
        self.feature_renderer = self.enterContext(patch(
            "project_tools.planner.render.render_feature", side_effect=feature_files,
        ))

    def project(self, **changes) -> dict:
        args = {"app_name": "Demo", "bundle_id": "com.example.demo"}
        args.update(changes)
        return planner.plan_project(**args)

    def migration(self, **changes) -> dict:
        args = {
            "app_module": "ExistingApp",
            "domain_dir": "ExistingApp/Domain",
            "data_dir": "ExistingApp/Data",
            "test_dir": "ExistingAppTests",
            "view_model_path": "ExistingApp/Presentation/UsersViewModel.swift",
            "inventory": {"ExistingApp/Presentation/UsersViewModel.swift": sha("existing VM")},
            "sdk_version": "1.0.4",
        }
        args.update(changes)
        return planner.plan_migration(**args)

    def error(self, code: str, action, **args) -> planner.PlanError:
        with self.assertRaises(planner.PlanError) as caught:
            action(**args)
        self.assertEqual(caught.exception.code, code)
        self.assertTrue(str(caught.exception))
        return caught.exception

    def test_plan_is_versioned_serializable_and_deterministic(self) -> None:
        first = self.project(inventory={"B/File.swift": sha("b"), "A/File.swift": sha("a")})
        second = self.project(inventory={"A/File.swift": sha("a"), "B/File.swift": sha("b")})
        self.assertEqual(first, second)
        self.assertEqual(json.loads(json.dumps(first)), first)
        self.assertEqual(first["schema_version"], 1)
        self.assertEqual(first["profile_version"], 1)
        self.assertEqual(first["sdk"]["version"], "1.0.4")
        self.assertEqual(first["example"]["method"], "GET")
        self.assertEqual(first["example"]["path"], "/users")
        self.assertEqual([file["path"] for file in first["files"]], sorted(self.project_files))
        self.project_renderer.assert_called_with("Demo", "com.example.demo")

    def test_first_plan_contains_only_create_contents_with_utf8_hashes(self) -> None:
        self.project_files["Demo/Café.swift"] = "// Café ☕\n"
        plan = self.project()
        self.assertFalse(plan["has_conflicts"])
        self.assertEqual(plan["summary"], {"create": 3, "unchanged": 0, "conflict": 0})
        for file in plan["files"]:
            self.assertEqual(file["status"], "create")
            self.assertEqual(file["sha256"], sha(file["contents"]))
            self.assertNotIn("existing_sha256", file)

    def test_repeated_project_plan_has_no_writable_files(self) -> None:
        first = self.project()
        inventory = {file["path"]: file["sha256"] for file in first["files"]}
        second = self.project(inventory=inventory)
        self.assertEqual(second["summary"], {"create": 0, "unchanged": 2, "conflict": 0})
        self.assertTrue(all("contents" not in file for file in second["files"]))
        self.assertFalse(second["has_conflicts"])

    def test_adapted_file_is_conflict_and_is_never_returned_for_overwrite(self) -> None:
        plan = self.project(inventory={
            "Demo/App.swift": sha("user implementation"),
            "DemoTests/ProviderTests.swift": sha(self.project_files["DemoTests/ProviderTests.swift"]),
        })
        self.assertEqual(plan["summary"], {"create": 0, "unchanged": 1, "conflict": 1})
        self.assertTrue(plan["has_conflicts"])
        conflict = plan["files"][0]
        self.assertEqual(conflict["status"], "conflict")
        self.assertEqual(conflict["existing_sha256"], sha("user implementation"))
        self.assertEqual(conflict["sha256"], sha(self.project_files["Demo/App.swift"]))
        self.assertNotIn("contents", conflict)

    def test_inventory_normalization_does_not_mutate_caller_data(self) -> None:
        digest = sha(self.project_files["Demo/App.swift"])
        inventory = {"Demo/App.swift": digest.upper()}
        plan = self.project(inventory=inventory)
        self.assertEqual(inventory["Demo/App.swift"], digest.upper())
        self.assertEqual(plan["files"][0]["existing_sha256"], digest)
        self.assertEqual(plan["files"][0]["status"], "unchanged")

    def test_generated_file_conflicts_with_file_ancestors_or_directory_descendants(self) -> None:
        for existing in ("Demo", "Demo/App.swift/Child.swift"):
            with self.subTest(existing=existing):
                plan = self.project(inventory={existing: sha("existing")})
                self.assertEqual(plan["files"][0]["status"], "conflict")
                self.assertNotIn("contents", plan["files"][0])
                self.assertEqual(plan["files"][1]["status"], "create")

    def test_generated_file_conflicts_with_case_aliases_including_shared_ancestors(self) -> None:
        for existing in ("demo/App.swift", "Demo/APP.swift", "demo/Other.swift"):
            with self.subTest(existing=existing):
                plan = self.project(inventory={existing: sha("existing")})
                self.assertEqual(plan["files"][0]["status"], "conflict")
                self.assertNotIn("contents", plan["files"][0])

    def test_generated_file_conflicts_with_unicode_case_alias(self) -> None:
        self.project_renderer.return_value = {"Straße/User.swift": "user"}
        plan = self.project(inventory={"STRASSE/Other.swift": sha("other")})
        self.assertEqual(plan["files"][0]["status"], "conflict")

    def test_inconsistent_inventory_is_rejected_before_rendering(self) -> None:
        examples = [
            {"App": sha("a"), "App/File.swift": sha("b")},
            {"App/File.swift": sha("a"), "app/File.swift": sha("b")},
            {"App/One.swift": sha("a"), "app/Two.swift": sha("b")},
            {"Café/One.swift": sha("a"), "CAFÉ/Two.swift": sha("b")},
            {"Straße/One.swift": sha("a"), "STRASSE/Two.swift": sha("b")},
        ]
        for inventory in examples:
            with self.subTest(inventory=inventory):
                self.error("path_collision", self.project, inventory=inventory)
        self.project_renderer.assert_not_called()

    def test_invalid_inventory_shapes_and_hashes_are_rejected(self) -> None:
        for value in ([], "source code", 1, True):
            with self.subTest(value=value):
                self.error("invalid_inventory", self.project, inventory=value)
        for value in (None, "a" * 63, "a" * 65, "g" * 64, "a" * 64 + "\n", 7, {"code": "secret"}):
            with self.subTest(value=value):
                self.error("invalid_hash", self.project, inventory={"App/File.swift": value})
        self.error("invalid_path", self.project, inventory={7: sha("a")})

    def test_unsafe_paths_are_rejected_without_normalizing_them(self) -> None:
        for path in (
            "", ".", "..", "../Outside.swift", "/tmp/Outside.swift",
            "App/../Outside.swift", "App/./File.swift", "App//File.swift", "App/",
            "C:/Outside.swift", "C:\\Outside.swift", "\\\\server\\file.swift",
            "~/File.swift", "App/File.swift\n", "App/File\x00.swift",
            "App/ File.swift", "App/File.swift ", "App/File.swift.",
            "App/$(touch nope).swift", "App/`pwd`.swift", 'App/"File".swift',
            ".git/config", ".GIT/config", "App/.svn/metadata",
            "App/Hidden\u200d.swift", "App/\ud800.swift", "Cafe\u0301/File.swift",
        ):
            with self.subTest(path=repr(path)):
                self.error("invalid_path", self.project, inventory={path: sha("a")})
        self.project_renderer.assert_not_called()

    def test_safe_relative_unicode_and_punctuation_paths_are_supported(self) -> None:
        inventory = {"Sources/Café Items/Provider+Support_v2.swift": sha("a"), ".github/workflows/ci.yml": sha("b")}
        self.assertFalse(self.project(inventory=inventory)["has_conflicts"])

    def test_inventory_file_count_boundary(self) -> None:
        inventory = {f"Existing/File{index}.swift": sha("") for index in range(planner.MAX_INVENTORY_FILES)}
        self.assertEqual(self.project(inventory=inventory)["summary"]["create"], 2)
        inventory["OneMore.swift"] = sha("")
        self.error("limit_exceeded", self.project, inventory=inventory)

    def test_path_byte_component_and_depth_boundaries(self) -> None:
        exact = "/".join(["a" * 100] * 4 + ["b" * 108])
        self.assertEqual(len(exact.encode("utf-8")), planner.MAX_PATH_BYTES)
        self.project(inventory={exact: sha("")})
        self.error("limit_exceeded", self.project, inventory={exact + "x": sha("")})
        self.project(inventory={"é" * 64 + "/File.swift": sha("")})
        self.error("limit_exceeded", self.project, inventory={"é" * 65 + "/File.swift": sha("")})
        self.project(inventory={"d/" * 15 + "File.swift": sha("")})
        self.error("limit_exceeded", self.project, inventory={"d/" * 16 + "File.swift": sha("")})

    def test_swift_identifiers_are_restricted_before_rendering(self) -> None:
        invalid = ("", "_", "2Demo", "Demo-App", "Demo App", "Démo", "class", "Self", "Any", "consume", "discard",
                   "actor", "await", "package", "sending", "SwiftUI", "Foundation",
                   "Testing", "Combine", "iOSCleanNetwork", "iOSCleanNetworkTesting",
                   "A" * 65, None, True)
        for value in invalid:
            with self.subTest(value=value):
                self.error("invalid_identifier", self.project, app_name=value)
                self.error("invalid_identifier", self.migration, app_module=value)
        self.project_renderer.assert_not_called()
        self.feature_renderer.assert_not_called()
        self.project(app_name="A" * 64)
        self.migration(app_module="_ExistingApp2")

    def test_bundle_identifier_uses_bounded_reverse_dns_labels(self) -> None:
        for value in ("", "demo", ".com.app", "com..app", "com.app.", "com.app_name",
                      "com.-app", "com.app-", "com.*", "com.éxample.app", "com/app",
                      "7com.example.app", "com." + "a" * 64, "a." * 125, None, 42):
            with self.subTest(value=value):
                self.error("invalid_bundle_id", self.project, bundle_id=value)
        exact = "com." + ".".join(["a" * 63] * 3 + ["b" * 53])
        self.assertEqual(len(exact), 249)
        self.project(bundle_id=exact)
        self.error("invalid_bundle_id", self.project, bundle_id=exact + "b")
        self.project(bundle_id="com.example.app-name2")

    def test_migration_requires_exact_supported_sdk_version(self) -> None:
        self.assertEqual(self.migration()["sdk"], self.migration(sdk_version="v1.0.4")["sdk"])
        for value in ("1.0.3", "1.0.5", "2.0.0", "1.0", "1.0.4 ", "1.0.4-beta", None, [], True):
            with self.subTest(value=value):
                self.error("unsupported_sdk_version", self.migration, sdk_version=value)

    def test_migration_requires_existing_swift_view_model_metadata(self) -> None:
        self.error("invalid_inventory", self.migration, inventory=None)
        self.error("invalid_view_model", self.migration, inventory={})
        self.error("invalid_view_model", self.migration, view_model_path="ExistingApp/Unknown.swift")
        self.error("invalid_view_model", self.migration, view_model_path="existingapp/Presentation/UsersViewModel.swift")
        self.error("invalid_view_model", self.migration, view_model_path="App/README.md", inventory={"App/README.md": sha("doc")})
        self.error("invalid_path", self.migration, view_model_path="../UsersViewModel.swift")
        self.feature_renderer.assert_not_called()

    def test_migration_directory_roots_cannot_overlap_or_alias(self) -> None:
        for changes in (
            {"domain_dir": "ExistingApp/Data"},
            {"domain_dir": "ExistingApp"},
            {"data_dir": "ExistingApp/Domain/Nested"},
            {"test_dir": "ExistingApp/Domain"},
            {"data_dir": "existingapp/Data"},
            {"domain_dir": "Café/Domain", "data_dir": "CAFÉ/Data"},
        ):
            with self.subTest(changes=changes):
                self.error("path_collision", self.migration, **changes)
        self.feature_renderer.assert_not_called()

    def test_sibling_prefix_names_are_distinct_roots(self) -> None:
        plan = self.migration(domain_dir="Feature", data_dir="FeatureExtra", test_dir="FeatureTests")
        self.assertEqual(plan["summary"]["create"], 3)
        self.feature_renderer.assert_called_with("ExistingApp", "Feature", "FeatureExtra", "FeatureTests")

    def test_generated_feature_cannot_escape_selected_roots(self) -> None:
        for path in ("Outside/User.swift", "ExistingApp/DomainExtra/User.swift", "ExistingApp/Domain"):
            with self.subTest(path=path):
                self.feature_renderer.side_effect = lambda *_: {path: "bad"}
                self.error("invalid_rendered_files", self.migration)

    def test_existing_view_model_cannot_be_a_generated_feature_path(self) -> None:
        path = "ExistingApp/Domain/Models/User.swift"
        self.error("path_collision", self.migration, view_model_path=path, inventory={path: sha("VM")})

    def test_migration_second_run_preserves_view_model_and_requires_local_manual_review(self) -> None:
        first = self.migration()
        inventory = {"ExistingApp/Presentation/UsersViewModel.swift": sha("adapted VM")}
        inventory.update({file["path"]: file["sha256"] for file in first["files"]})
        second = self.migration(inventory=inventory)
        self.assertEqual(second["summary"], {"create": 0, "unchanged": 3, "conflict": 0})
        self.assertNotIn("ExistingApp/Presentation/UsersViewModel.swift", {file["path"] for file in second["files"]})
        self.assertTrue(all("contents" not in file for file in second["files"]))
        self.assertEqual(first["steps"], second["steps"])
        self.assertTrue(all(step["status"] == "local_review_required" for step in second["steps"]))
        self.assertIn("hashes do not establish semantic completion", " ".join(second["application"]["preconditions"]))

    def test_migration_preserves_locally_adapted_feature_on_second_run(self) -> None:
        first = self.migration()
        inventory = {"ExistingApp/Presentation/UsersViewModel.swift": sha("VM")}
        inventory.update({file["path"]: file["sha256"] for file in first["files"]})
        changed = "ExistingApp/Data/APIs/UserAPI/UserAPIProvider.swift"
        inventory[changed] = sha("real API adaptation")
        second = self.migration(inventory=inventory)
        self.assertEqual(second["summary"], {"create": 0, "unchanged": 2, "conflict": 1})
        self.assertTrue(second["has_conflicts"])
        self.assertTrue(all("contents" not in file for file in second["files"]))

    def test_steps_cover_real_di_data_flow_and_do_not_enable_fixture_backend(self) -> None:
        plan = self.migration()
        steps = {step["id"]: step for step in plan["steps"]}
        self.assertEqual(set(steps), {"api_contract", "sdk_and_targets", "view_model_injection", "composition", "test_resources", "migration_validation"})
        self.assertIn("provider.getUsers()", steps["view_model_injection"]["action"])
        self.assertIn("existingNetworkSession", steps["composition"]["action"])
        self.assertIn("never switch the existing app's default to fixtures", steps["composition"]["action"])
        self.assertIn("adapt", steps["api_contract"]["action"])
        self.assertIn("not performed by this plan", steps["api_contract"]["action"])
        self.assertIn("only missing", steps["sdk_and_targets"]["condition"])
        self.assertIn("SwiftPM", steps["test_resources"]["action"])
        self.assertIn("Bundle.module", steps["test_resources"]["action"])
        self.assertIn("local_filesystem_and_symlink_inspection", plan["verification"]["not_performed"])
        self.assertIn("tests", plan["verification"]["not_performed"])

    def test_unlisted_files_are_explicitly_unknown(self) -> None:
        plan = self.project()
        self.assertIn("unlisted files", plan["verification"]["inventory_scope"])
        self.assertIn("unlisted path is unknown", " ".join(plan["application"]["preconditions"]))
        self.assertIn("reject symlinks", " ".join(plan["application"]["preconditions"]))
        self.assertEqual(plan["application"]["policy"], "create_only")

    def test_invalid_renderer_output_is_rejected(self) -> None:
        for result in (None, [], {}, {"Demo/File.swift": b"bytes"}, {"Demo/File.swift": "\ud800"}):
            with self.subTest(result=repr(result)):
                self.project_renderer.return_value = result
                self.error("invalid_rendered_files", self.project)
        self.project_renderer.return_value = {"../outside.swift": "bad"}
        self.error("invalid_path", self.project)
        self.project_renderer.return_value = {"Demo": "a", "Demo/File.swift": "b"}
        self.error("path_collision", self.project)
        self.project_renderer.return_value = {"Demo/A.swift": "a", "demo/B.swift": "b"}
        self.error("path_collision", self.project)

    def test_renderer_file_count_and_content_limits(self) -> None:
        self.project_renderer.return_value = {f"Demo/File{index}.swift": "" for index in range(planner.MAX_RENDERED_FILES)}
        self.assertEqual(self.project()["summary"]["create"], planner.MAX_RENDERED_FILES)
        self.project_renderer.return_value["Demo/Extra.swift"] = ""
        self.error("limit_exceeded", self.project)
        self.project_renderer.return_value = {"Demo/File.swift": "x" * (planner.MAX_FILE_BYTES + 1)}
        self.error("limit_exceeded", self.project)
        self.project_renderer.return_value = {"Demo/File.swift": "é" * (planner.MAX_FILE_BYTES // 2 + 1)}
        self.error("limit_exceeded", self.project)
        self.project_renderer.return_value = {f"Demo/File{index}.swift": "x" * planner.MAX_FILE_BYTES for index in range(4)}
        self.assertEqual(self.project()["summary"]["create"], 4)
        self.project_renderer.return_value["Demo/Extra.swift"] = "x"
        self.error("limit_exceeded", self.project)


class RendererContractTests(unittest.TestCase):
    def test_actual_new_project_is_repeatable_and_conflict_safe(self) -> None:
        first = planner.plan_project(app_name="UsersApp", bundle_id="com.example.users")
        self.assertGreater(len(first["files"]), 3)
        inventory = {file["path"]: file["sha256"] for file in first["files"]}
        second = planner.plan_project(app_name="UsersApp", bundle_id="com.example.users", inventory=inventory)
        self.assertEqual(second["summary"], {"create": 0, "unchanged": len(first["files"]), "conflict": 0})
        self.assertTrue(all("contents" not in file for file in second["files"]))

    def test_actual_migration_stays_in_existing_roots_without_creating_presentation(self) -> None:
        args = {
            "app_module": "ExistingApp", "domain_dir": "ExistingApp/Domain",
            "data_dir": "ExistingApp/Data", "test_dir": "ExistingAppTests",
            "view_model_path": "ExistingApp/Presentation/UsersViewModel.swift",
            "sdk_version": "1.0.4",
            "inventory": {"ExistingApp/Presentation/UsersViewModel.swift": sha("VM")},
        }
        plan = planner.plan_migration(**args)
        files = {file["path"]: file["contents"] for file in plan["files"]}
        self.assertIn("ExistingApp/Domain/Models/User.swift", files)
        self.assertIn("ExistingApp/Data/APIs/UserAPI/UserAPIProvider.swift", files)
        self.assertIn("ExistingAppTests/Resources/Users.json", files)
        self.assertTrue(all("ViewModel" not in path for path in files))
        provider = files["ExistingApp/Data/APIs/UserAPI/UserAPIProvider.swift"]
        self.assertIn("URLSession.shared", provider)
        self.assertNotIn("MockedURLSession", provider)
        args["inventory"].update({file["path"]: file["sha256"] for file in plan["files"]})
        second = planner.plan_migration(**args)
        self.assertEqual(second["summary"], {"create": 0, "unchanged": len(files), "conflict": 0})

    def test_valid_identifier_and_unicode_directory_contract_reaches_renderer(self) -> None:
        plan = planner.plan_migration(
            app_module="_ExistingApp2", domain_dir="Café/Domain", data_dir="Café/Data+Support",
            test_dir="CaféTests", view_model_path="Café/Presentation/UsersViewModel.swift",
            sdk_version="1.0.4", inventory={"Café/Presentation/UsersViewModel.swift": sha("VM")},
        )
        self.assertFalse(plan["has_conflicts"])
        self.assertIn("Café/Domain/Models/User.swift", {file["path"] for file in plan["files"]})


if __name__ == "__main__":
    unittest.main()
