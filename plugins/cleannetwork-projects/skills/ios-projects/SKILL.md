---
name: ios-projects
description: Create a SwiftUI app with a tested CleanNetwork Users feature, or adopt that architecture in an existing single-module iOS app while retaining its screen and ViewModel. Use the CleanNetwork Projects MCP tools for project creation and feature migration.
---

# Create or adapt an iOS app

The tools return source files and integration steps. The coding agent applies them in the user's checkout. In a chat without a checkout, deliver the generated files or a preview and distinguish those from a compiled app.

## Start a project

Use `create_ios_project` with the Swift module name and bundle identifier for a new SwiftUI app. Pick a new directory or inspect an existing destination first. The generated example displays fictional users offline and includes the Xcode project, package dependency, and tests.

## Adopt the Users feature

Identify the app and test targets, the existing Users view model, the resolved iOSCleanNetwork SDK version, and the directories that belong to each target. This profile targets an app module with iOSCleanNetwork 1.0.4 and its tests. If the SDK is absent, plan the dependency addition with that version as part of the requested integration. Keep existing SDK constraints and separate Domain/Data modules when the profile does not fit. Use the bundled [iOS integration guide](../ioscleannetwork/references/integration.md) to adapt those cases locally.

Call `plan_ios_migration` with relative directory names, the module name, version, existing view model path, and an inventory of relevant relative files mapped to SHA-256 of their current bytes. Only small structural metadata belongs in these calls. Keep source contents, sample responses from real services, local absolute paths, endpoint credentials and unrelated project paths in the checkout. When names reveal private information use neutral aliases and map the returned paths locally, or use the local engine.

## Applying either plan

- Review the planned paths and target memberships. Compare against the actual checkout, including untracked files, case variants, symlinks and parent directories. A path absent from the submitted inventory can still exist locally. For collisions, reuse a compatible implementation or explain the concrete conflict before changing it.
- Write requested new files into the chosen workspace. Preserve identical files. Treat the returned fixture contract as an example. For an existing feature, derive the actual base URL, request, response mapping, session, authentication and error behavior from the app and its contract.
- For migration, keep the existing UI and published view-model properties. Move the Users request into the Data provider, inject the domain provider through the existing composition root, and preserve the app's live configuration. Add the provider spy to the test target and exercise the existing view model. Apply target/resource memberships and SDK wiring only where missing.
- Build and test the actual scheme on an available iOS simulator. Launch a newly created app and check its fixture screen. Repeat the plan against current files and check that a second application introduces no further changes. Customized source can differ from the stock file hash after a migration. Inspect its behavior locally before proposing any change.

## Recognize a reviewed adoption on later runs

Save the JSON result of the migration tool to a temporary file outside the consumer checkout. The packaged [local receipt helper](scripts/adoption.py) reads checkout files locally. On every adoption run, reconcile that result before proposing edits:

```sh
python3 /path/to/installed/ios-projects/scripts/adoption.py check --root "$PROJECT_DIR" --plan "$PLAN_JSON"
```

If a matching receipt reports an intact integration, retain its customized files. Check the reported watch list covers the relevant project wiring. If any reviewed file changed, inspect the affected code and rerun the applicable tests.

After the first completed migration, review the app's real endpoint, mapping, dependencies, and target membership. Once its tests pass, record this reviewed state, including the project file and any separately edited composition or test files:

```sh
python3 /path/to/installed/ios-projects/scripts/adoption.py record --root "$PROJECT_DIR" --plan "$PLAN_JSON" \
  --watch Catalog.xcodeproj/project.pbxproj --watch Catalog/App/Composition.swift
```

Use paths that exist in the actual project. The local receipt lives in `.cleannetwork/`. Repeat the check and verify the working tree is identical before and after the second application.
