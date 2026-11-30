"""Local adoption receipts must never authorize overwrites or certify semantics."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from project_tools import adoption


def sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class AdoptionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.root = self.directory / "Consumer"
        self.root.mkdir()
        self.view_model = "ExistingApp/Presentation/UsersViewModel.swift"
        self.templates = {
            "ExistingApp/Domain/Models/User.swift": "struct User { let id: Int }\n",
            "ExistingApp/Data/APIs/UserAPI/UserAPIProvider.swift": "// GET /users reference\n",
            "ExistingAppTests/Resources/Users.json": '[{"id":1,"name":"Example User"}]\n',
        }
        self.custom = "ExistingApp/Data/APIs/UserAPI/UserAPIProvider.swift"
        self.plan = {
            "schema_version": 1, "profile": "ios-users", "profile_version": 1,
            "kind": "migration", "sdk": {"version": "1.0.4"},
            "context": {
                "app_module": "ExistingApp", "domain_dir": "ExistingApp/Domain",
                "data_dir": "ExistingApp/Data", "test_dir": "ExistingAppTests",
                "view_model_path": self.view_model,
            },
            "files": [{"path": path, "status": "create", "sha256": sha(contents), "contents": contents}
                      for path, contents in sorted(self.templates.items())],
            "has_conflicts": False,
            "summary": {"create": 3, "unchanged": 0, "conflict": 0},
            "steps": [{"id": "composition", "status": "local_review_required"}],
        }
        self.write(self.view_model, "// existing ViewModel with reviewed DI\n")

    def write(self, relative: str, contents: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path

    def materialize(self, *, customized: bool = True) -> None:
        for path, contents in self.templates.items():
            self.write(path, contents)
        if customized:
            self.write(self.custom, '// GET /members using host transport; credential = "never-store-this-secret"\n')

    def current_plan(self) -> dict:
        plan = copy.deepcopy(self.plan)
        for item in plan["files"]:
            path = self.root / item["path"]
            if path.is_file() and not path.is_symlink():
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                item["status"] = "unchanged" if digest == item["sha256"] else "conflict"
                item["existing_sha256"] = digest
                item.pop("contents")
        return plan

    def assert_error(self, code: str, action, *args, **kwargs) -> adoption.AdoptionError:
        with self.assertRaises(adoption.AdoptionError) as caught:
            action(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_preview_does_not_record_or_materialize_missing_files(self) -> None:
        before = copy.deepcopy(self.plan)
        result = adoption.reconcile_adoption(self.root, self.plan)
        self.assertEqual(self.plan, before)
        self.assertEqual(result["adoption"]["status"], "unrecorded")
        self.assertFalse(result["adoption"]["no_op"])
        self.assertTrue(result["adoption"]["manual_review_required"])
        self.assertEqual(result["summary"], {"create": 3, "unchanged": 0, "conflict": 0, "retained": 0})
        self.assertFalse((self.root / ".cleannetwork").exists())
        self.assertTrue(all(not (self.root / path).exists() for path in self.templates))

    def test_first_apply_without_receipt_is_not_claimed_as_intact_adoption(self) -> None:
        self.materialize(customized=False)
        result = adoption.reconcile_adoption(self.root, self.plan)
        self.assertEqual(result["summary"]["unchanged"], 3)
        self.assertEqual(result["adoption"]["status"], "unrecorded")
        self.assertFalse(result["adoption"]["no_op"])
        self.assertFalse((self.root / ".cleannetwork").exists())

    def test_record_contains_only_identity_and_hashes_not_sources_or_credentials(self) -> None:
        self.materialize()
        path = adoption.record_adoption(self.root, self.current_plan())
        receipt = json.loads(path.read_text())
        self.assertEqual(path.parent, self.root / ".cleannetwork")
        self.assertEqual(receipt["receipt_version"], 1)
        self.assertLess(path.stat().st_size, 4096)
        self.assertNotIn("never-store-this-secret", path.read_text())
        self.assertNotIn("contents", path.read_text())
        self.assertNotIn(str(self.root), path.read_text())
        self.assertEqual(receipt["view_model"]["path"], self.view_model)
        self.assertEqual(receipt["view_model"]["sha256"], sha((self.root / self.view_model).read_text()))
        custom = next(item for item in receipt["files"] if item["path"] == self.custom)
        self.assertEqual(custom["template_sha256"], sha(self.templates[self.custom]))
        self.assertEqual(custom["adopted_sha256"], sha((self.root / self.custom).read_text()))
        self.assertNotEqual(custom["template_sha256"], custom["adopted_sha256"])

    def test_customized_second_run_retains_only_recorded_matching_bytes(self) -> None:
        self.materialize()
        raw = self.current_plan()
        before = copy.deepcopy(raw)
        receipt = adoption.record_adoption(self.root, raw)
        receipt_before = (receipt.read_bytes(), receipt.stat().st_mtime_ns)
        result = adoption.reconcile_adoption(self.root, raw)
        self.assertEqual(raw, before)
        self.assertEqual(result["summary"], {"create": 0, "unchanged": 2, "conflict": 0, "retained": 1})
        self.assertFalse(result["has_conflicts"])
        self.assertEqual(result["adoption"]["status"], "intact")
        self.assertTrue(result["adoption"]["no_op"])
        self.assertFalse(result["adoption"]["manual_review_required"])
        self.assertEqual(result["adoption"]["no_op_scope"], "recorded_files_only")
        self.assertEqual(result["adoption"]["wiring_coverage"], "not_recorded")
        retained = next(item for item in result["files"] if item["path"] == self.custom)
        self.assertEqual(retained["status"], "retained")
        self.assertEqual(retained["sha256"], sha(self.templates[self.custom]))
        self.assertEqual(retained["adopted_sha256"], retained["existing_sha256"])
        self.assertTrue(all("contents" not in item for item in result["files"]))
        self.assertEqual((receipt.read_bytes(), receipt.stat().st_mtime_ns), receipt_before)
        self.assertIn("not semantically verified", result["adoption"]["verification"])

    def test_stale_create_plan_cannot_reenable_custom_file_overwrites(self) -> None:
        self.materialize()
        without_receipt = adoption.reconcile_adoption(self.root, self.plan)
        custom = next(item for item in without_receipt["files"] if item["path"] == self.custom)
        self.assertEqual(custom["status"], "conflict")
        self.assertNotIn("contents", custom)
        adoption.record_adoption(self.root, self.plan)
        with_receipt = adoption.reconcile_adoption(self.root, self.plan)
        self.assertEqual(with_receipt["summary"]["retained"], 1)
        self.assertEqual(with_receipt["summary"]["create"], 0)

    def test_changed_custom_file_requires_review_and_does_not_retain_other_custom_files(self) -> None:
        self.materialize()
        second = "ExistingAppTests/Resources/Users.json"
        self.write(second, '[{"id":2,"display_name":"Adapted Member"}]\n')
        adoption.record_adoption(self.root, self.plan)
        self.write(self.custom, "// modified after adoption\n")
        result = adoption.reconcile_adoption(self.root, self.current_plan())
        self.assertEqual(result["summary"]["retained"], 0)
        self.assertEqual(result["summary"]["conflict"], 2)
        self.assertFalse(result["adoption"]["no_op"])
        self.assertEqual(result["adoption"]["status"], "review_required")
        self.assertIn("adopted_file_changed", {issue["code"] for issue in result["adoption"]["issues"]})

    def test_view_model_change_invalidates_adoption_even_when_generated_files_match(self) -> None:
        self.materialize(customized=False)
        adoption.record_adoption(self.root, self.plan)
        self.write(self.view_model, "// changed DI and screen flow\n")
        result = adoption.reconcile_adoption(self.root, self.current_plan())
        self.assertEqual(result["summary"]["unchanged"], 3)
        self.assertTrue(result["has_conflicts"])
        self.assertFalse(result["adoption"]["no_op"])
        self.assertTrue(result["adoption"]["manual_review_required"])
        self.assertIn("view_model_changed", {issue["code"] for issue in result["adoption"]["issues"]})

    def test_missing_or_renamed_adopted_file_is_a_conflict_not_a_new_create(self) -> None:
        self.materialize()
        adoption.record_adoption(self.root, self.plan)
        original = self.root / self.custom
        original.rename(original.with_name("RenamedProvider.swift"))
        result = adoption.reconcile_adoption(self.root, self.current_plan())
        item = next(item for item in result["files"] if item["path"] == self.custom)
        self.assertEqual(item["status"], "conflict")
        self.assertNotIn("contents", item)
        self.assertFalse(result["adoption"]["no_op"])
        self.assertIn("missing_file", {issue["code"] for issue in result["adoption"]["issues"]})

    def test_record_requires_all_expected_files_and_selected_view_model(self) -> None:
        self.assert_error("missing_file", adoption.record_adoption, self.root, self.plan)
        self.assertFalse((self.root / ".cleannetwork").exists())
        self.materialize()
        (self.root / self.view_model).unlink()
        self.assert_error("missing_file", adoption.record_adoption, self.root, self.plan)
        self.assertFalse((self.root / ".cleannetwork").exists())

    def test_record_requires_watched_files_before_creating_a_receipt(self) -> None:
        self.materialize()
        self.assert_error("missing_file", adoption.record_adoption, self.root, self.plan,
                          watch_paths=["ExistingApp.xcodeproj/project.pbxproj"])
        self.assertFalse((self.root / ".cleannetwork").exists())

    def test_template_changes_or_changed_file_set_require_review(self) -> None:
        self.materialize()
        adoption.record_adoption(self.root, self.plan)
        changed = copy.deepcopy(self.plan)
        changed["files"][0]["contents"] += "// updated template\n"
        changed["files"][0]["sha256"] = sha(changed["files"][0]["contents"])
        removed = copy.deepcopy(self.plan)
        removed["files"].pop()
        added = copy.deepcopy(self.plan)
        added["files"].append({"path": "ExistingApp/Domain/NewModel.swift", "status": "create", "sha256": sha("new"), "contents": "new"})
        for plan in (changed, removed, added):
            with self.subTest(files=len(plan["files"])):
                result = adoption.reconcile_adoption(self.root, plan)
                self.assertEqual(result["adoption"]["status"], "review_required")
                self.assertFalse(result["adoption"]["no_op"])
                self.assertEqual(result["summary"]["retained"], 0)
                self.assertIn("template_changed", {issue["code"] for issue in result["adoption"]["issues"]})

    def test_context_and_profile_versions_have_separate_receipt_identity(self) -> None:
        self.materialize()
        first = adoption.record_adoption(self.root, self.plan)
        other_context = copy.deepcopy(self.plan)
        other_context["context"]["app_module"] = "AnotherApp"
        self.assertEqual(adoption.reconcile_adoption(self.root, other_context)["adoption"]["status"], "unrecorded")
        second = adoption.record_adoption(self.root, other_context)
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file())
        self.assertTrue(second.is_file())
        other_version = copy.deepcopy(self.plan)
        other_version["profile_version"] = 2
        self.assertEqual(adoption.reconcile_adoption(self.root, other_version)["adoption"]["status"], "unrecorded")

    def test_explicit_watch_scope_is_recorded_checked_and_preserved_on_update(self) -> None:
        self.materialize()
        project = "ExistingApp.xcodeproj/project.pbxproj"
        composition = "ExistingApp/App/AppDependencies.swift"
        self.write(project, "// package and target wiring\n")
        self.write(composition, "// inject live provider\n")
        receipt = adoption.record_adoption(self.root, self.plan, watch_paths=[project, composition])
        intact = adoption.reconcile_adoption(self.root, self.current_plan())
        self.assertTrue(intact["adoption"]["no_op"])
        self.assertEqual(intact["adoption"]["watch_paths"], sorted([project, composition]))
        self.assertEqual(intact["adoption"]["wiring_coverage"], "explicit_watch_paths")
        self.write(composition, "// different DI registration\n")
        changed = adoption.reconcile_adoption(self.root, self.current_plan())
        self.assertFalse(changed["adoption"]["no_op"])
        self.assertEqual(changed["summary"]["retained"], 0)
        self.assertIn("watched_file_changed", {issue["code"] for issue in changed["adoption"]["issues"]})
        adoption.record_adoption(self.root, self.plan)
        self.assertEqual([item["path"] for item in json.loads(receipt.read_text())["watched_files"]], sorted([project, composition]))
        self.assertTrue(adoption.reconcile_adoption(self.root, self.current_plan())["adoption"]["no_op"])

    def test_missing_watch_and_missing_view_model_cannot_be_hidden(self) -> None:
        self.materialize()
        watcher = "ExistingApp.xcodeproj/project.pbxproj"
        self.write(watcher, "wiring")
        adoption.record_adoption(self.root, self.plan, watch_paths=[watcher])
        (self.root / watcher).unlink()
        (self.root / self.view_model).unlink()
        result = adoption.reconcile_adoption(self.root, self.current_plan())
        self.assertFalse(result["adoption"]["no_op"])
        self.assertEqual(result["summary"]["retained"], 0)
        self.assertTrue({watcher, self.view_model}.issubset({issue.get("path") for issue in result["adoption"]["issues"]}))

    def test_corrupt_or_oversized_receipts_are_untrusted_and_never_repaired_during_check(self) -> None:
        self.materialize()
        path = adoption.record_adoption(self.root, self.plan)
        for payload in (b"not json", b'{"receipt_version":1,"receipt_version":1}',
                        b"x" * (adoption.MAX_RECEIPT_BYTES + 1)):
            with self.subTest(size=len(payload)):
                path.write_bytes(payload)
                result = adoption.reconcile_adoption(self.root, self.current_plan())
                self.assertEqual(result["adoption"]["status"], "invalid_receipt")
                self.assertFalse(result["adoption"]["no_op"])
                self.assertEqual(result["summary"]["retained"], 0)
                self.assertEqual(path.read_bytes(), payload)

    def test_tampered_receipt_fields_are_rejected_without_reading_untrusted_paths(self) -> None:
        self.materialize()
        path = adoption.record_adoption(self.root, self.plan)
        original = json.loads(path.read_text())
        variants = []
        wrong_identity = copy.deepcopy(original)
        wrong_identity["identity"]["schema_version"] = True
        variants.append(wrong_identity)
        wrong_hash = copy.deepcopy(original)
        wrong_hash["files"][0]["template_sha256"] = "0" * 64
        variants.append(wrong_hash)
        bad_file = copy.deepcopy(original)
        bad_file["files"][0]["path"] = "../outside-secret.swift"
        variants.append(bad_file)
        bad_watch = copy.deepcopy(original)
        bad_watch["watched_files"] = [{"path": "../outside-secret.swift", "sha256": "0" * 64}]
        variants.append(bad_watch)
        source_data = copy.deepcopy(original)
        source_data["source"] = "unexpected source or credentials"
        variants.append(source_data)
        duplicate = copy.deepcopy(original)
        duplicate["files"].append(copy.deepcopy(duplicate["files"][0]))
        variants.append(duplicate)
        for payload in variants:
            with self.subTest(payload=payload.keys()):
                path.write_text(json.dumps(payload))
                with patch("project_tools.adoption._digest", wraps=adoption._digest) as reader:
                    result = adoption.reconcile_adoption(self.root, self.current_plan())
                self.assertEqual(result["adoption"]["status"], "invalid_receipt")
                self.assertFalse(result["adoption"]["no_op"])
                self.assertTrue(all(".." not in call.args[1] for call in reader.call_args_list))

    def test_record_refuses_to_update_invalid_existing_receipt(self) -> None:
        self.materialize()
        receipt = adoption.record_adoption(self.root, self.plan)
        receipt.write_text("invalid receipt")
        self.assert_error("invalid_json", adoption.record_adoption, self.root, self.plan)
        self.assertEqual(receipt.read_text(), "invalid receipt")

    def test_source_symlink_is_not_followed_for_record_or_check(self) -> None:
        self.materialize()
        adoption.record_adoption(self.root, self.plan)
        outside = self.directory / "outside.swift"
        outside.write_text("outside secret")
        target = self.root / self.custom
        target.unlink()
        target.symlink_to(outside)
        self.assert_error("symlink", adoption.record_adoption, self.root, self.plan)
        result = adoption.reconcile_adoption(self.root, self.plan)
        self.assertFalse(result["adoption"]["no_op"])
        self.assertEqual(result["summary"]["retained"], 0)
        self.assertIn("symlink", {issue["code"] for issue in result["adoption"]["issues"]})
        self.assertEqual(outside.read_text(), "outside secret")

    def test_directory_symlink_and_root_symlink_are_rejected(self) -> None:
        self.materialize()
        linked_root = self.directory / "LinkedConsumer"
        linked_root.symlink_to(self.root, target_is_directory=True)
        self.assert_error("symlink", adoption.record_adoption, linked_root, self.plan)
        self.assert_error("symlink", adoption.reconcile_adoption, linked_root, self.plan)
        data = self.root / "ExistingApp/Data"
        moved = self.directory / "ExternalData"
        data.rename(moved)
        data.symlink_to(moved, target_is_directory=True)
        self.assert_error("symlink", adoption.record_adoption, self.root, self.plan)
        self.assertEqual(adoption.reconcile_adoption(self.root, self.plan)["summary"]["conflict"], 1)

    def test_receipt_directory_or_receipt_symlink_cannot_write_outside_root(self) -> None:
        self.materialize()
        outside = self.directory / "OutsideReceipts"
        outside.mkdir()
        linked = self.root / ".cleannetwork"
        linked.symlink_to(outside, target_is_directory=True)
        self.assert_error("symlink", adoption.record_adoption, self.root, self.plan)
        self.assertEqual(adoption.reconcile_adoption(self.root, self.plan)["adoption"]["status"], "invalid_receipt")
        self.assertEqual(list(outside.iterdir()), [])
        linked.unlink()
        receipt = adoption.record_adoption(self.root, self.plan)
        target = outside / "existing.json"
        target.write_text("untouched")
        receipt.unlink()
        receipt.symlink_to(target)
        self.assert_error("symlink", adoption.record_adoption, self.root, self.plan)
        self.assertEqual(adoption.reconcile_adoption(self.root, self.plan)["adoption"]["status"], "invalid_receipt")
        self.assertEqual(target.read_text(), "untouched")

    def test_real_case_alias_and_file_directory_collision_are_visible(self) -> None:
        self.materialize()
        app = self.root / "ExistingApp"
        app.rename(self.root / "existingapp")
        self.assert_error("path_collision", adoption.record_adoption, self.root, self.plan)
        result = adoption.reconcile_adoption(self.root, self.plan)
        self.assertTrue(result["has_conflicts"])
        self.assertFalse(result["adoption"]["no_op"])
        (self.root / "existingapp").rename(app)
        data = app / "Data"
        shutil.rmtree(data)
        data.write_text("file blocks directory")
        result = adoption.reconcile_adoption(self.root, self.plan)
        self.assertIn("path_collision", {issue["code"] for issue in result["adoption"]["issues"]})

    def test_invalid_plan_and_watch_paths_do_not_escape_scope(self) -> None:
        self.materialize()
        for bad_path in ("../outside.swift", "/outside.swift", "ExistingApp/DomainExtra/User.swift", ".cleannetwork/receipt.json"):
            with self.subTest(path=bad_path):
                plan = copy.deepcopy(self.plan)
                plan["files"][0]["path"] = bad_path
                with self.assertRaises(adoption.AdoptionError):
                    adoption.record_adoption(self.root, plan)
        for watched in (["../outside.swift"], [".git/config"], [".cleannetwork/other.json"],
                        ["App/File.swift", "App/File.swift"], ["existingapp/Other.swift"], "App/File.swift"):
            with self.subTest(watched=watched):
                with self.assertRaises(adoption.AdoptionError):
                    adoption.record_adoption(self.root, self.plan, watch_paths=watched)
        self.assertFalse((self.root / ".cleannetwork").exists())

    def test_invalid_template_hash_and_oversized_adopted_file_fail_before_receipt(self) -> None:
        self.materialize()
        invalid = copy.deepcopy(self.plan)
        invalid["files"][0]["sha256"] = "0" * 64
        self.assert_error("invalid_plan", adoption.record_adoption, self.root, invalid)
        with patch("project_tools.adoption.MAX_ADOPTED_FILE_BYTES", 8):
            self.assert_error("size_limit", adoption.record_adoption, self.root, self.plan)
        self.assertFalse((self.root / ".cleannetwork").exists())

    def test_reconciled_plan_can_be_checked_again_without_trusting_retained_status(self) -> None:
        self.materialize()
        adoption.record_adoption(self.root, self.plan)
        reconciled = adoption.reconcile_adoption(self.root, self.plan)
        self.assertEqual(adoption.reconcile_adoption(self.root, reconciled), reconciled)
        self.write(self.custom, "// changed after retained response")
        result = adoption.reconcile_adoption(self.root, reconciled)
        self.assertEqual(result["summary"]["retained"], 0)
        self.assertFalse(result["adoption"]["no_op"])
        self.assertTrue(all("adopted_sha256" not in item for item in result["files"]))

    def test_new_project_plan_is_supported_without_an_extra_selected_view_model(self) -> None:
        plan = {"schema_version": 1, "profile": "ios-users", "profile_version": 1,
                "kind": "project", "context": {"app_name": "Demo", "bundle_id": "com.example.demo"},
                "sdk": {"version": "1.0.4"},
                "files": [{"path": "Demo/App.swift", "status": "create", "sha256": sha("app"), "contents": "app"}]}
        self.write("Demo/App.swift", "custom app")
        receipt = adoption.record_adoption(self.root, plan)
        self.assertIsNone(json.loads(receipt.read_text())["view_model"])
        self.assertTrue(adoption.reconcile_adoption(self.root, plan)["adoption"]["no_op"])
        absent = self.directory / "NotCreated"
        preview = adoption.reconcile_adoption(absent, plan)
        self.assertEqual(preview["summary"]["create"], 1)
        self.assertFalse(preview["adoption"]["no_op"])
        self.assertFalse(absent.exists())

    def test_unicode_paths_are_recorded_but_actual_unicode_case_aliases_are_rejected(self) -> None:
        plan = copy.deepcopy(self.plan)
        for key in ("domain_dir", "data_dir", "test_dir", "view_model_path"):
            plan["context"][key] = plan["context"][key].replace("ExistingApp", "Café")
        for item in plan["files"]:
            item["path"] = item["path"].replace("ExistingApp", "Café")
            self.write(item["path"], item["contents"])
        self.write(plan["context"]["view_model_path"], "// VM")
        adoption.record_adoption(self.root, plan)
        self.assertTrue(adoption.reconcile_adoption(self.root, plan)["adoption"]["no_op"])
        (self.root / "Café").rename(self.root / "CAFÉ")
        result = adoption.reconcile_adoption(self.root, plan)
        self.assertFalse(result["adoption"]["no_op"])
        self.assertIn("path_collision", {issue["code"] for issue in result["adoption"]["issues"]})

    def test_actual_migration_plan_retains_personalized_setup_and_fixture_locally(self) -> None:
        from project_tools.planner import plan_migration

        plan = plan_migration(
            **self.plan["context"], sdk_version="1.0.4",
            inventory={self.view_model: sha((self.root / self.view_model).read_text())},
        )
        for item in plan["files"]:
            self.write(item["path"], item["contents"])
        setup = "ExistingApp/Data/APIs/UserAPI/UserAPISetup.swift"
        fixture = "ExistingAppTests/Resources/Users.json"
        self.write(setup, (self.root / setup).read_text() + "\n// locally reviewed endpoint adaptation\n")
        self.write(fixture, '[{"id":2,"name":"Locally reviewed User"}]\n')
        adoption.record_adoption(self.root, plan)
        result = adoption.reconcile_adoption(self.root, plan)
        self.assertTrue(result["adoption"]["no_op"])
        self.assertEqual(result["summary"]["retained"], 2)
        self.assertEqual(result["summary"]["unchanged"], len(plan["files"]) - 2)
        self.assertEqual({item["path"] for item in result["files"] if item["status"] == "retained"}, {setup, fixture})

    def test_standalone_cli_with_plan_in_tmp_records_and_checks_without_package_imports(self) -> None:
        self.materialize()
        standalone = self.directory / "standalone-adoption.py"
        shutil.copyfile(Path(adoption.__file__), standalone)
        watcher = "ExistingApp.xcodeproj/project.pbxproj"
        self.write(watcher, "// target wiring")
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="cleannetwork-adoption-") as temporary:
            # Preserve the /tmp spelling; on macOS it is the normal system alias.
            plan_file = Path(temporary) / "plan.json"
            plan_file.write_text(json.dumps(self.plan))
            common = ["--root", str(self.root), "--plan", str(plan_file)]
            record = subprocess.run([sys.executable, str(standalone), "record", *common, "--watch", watcher],
                                    cwd=self.directory, capture_output=True, text=True, timeout=10)
            self.assertEqual(record.returncode, 0, record.stderr)
            self.assertEqual(json.loads(record.stdout)["status"], "recorded")
            check = subprocess.run([sys.executable, str(standalone), "check", *common],
                                   cwd=self.directory, capture_output=True, text=True, timeout=10)
            self.assertEqual(check.returncode, 0, check.stderr)
            result = json.loads(check.stdout)
            self.assertTrue(result["adoption"]["no_op"])
            self.assertEqual(result["summary"]["retained"], 1)
            self.assertEqual(result["adoption"]["watch_paths"], [watcher])
            plan_alias = plan_file.with_name("linked-plan.json")
            plan_alias.symlink_to(plan_file)
            rejected = subprocess.run([sys.executable, str(standalone), "check", "--root", str(self.root), "--plan", str(plan_alias)],
                                      cwd=self.directory, capture_output=True, text=True, timeout=10)
            self.assertEqual(rejected.returncode, 1)
            self.assertIn("symlink", rejected.stderr)


if __name__ == "__main__":
    unittest.main()
