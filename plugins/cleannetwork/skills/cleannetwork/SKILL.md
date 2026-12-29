---
name: cleannetwork
description: Choose the iOSCleanNetwork or AndroidCleanNetwork integration workflow for a consuming app or SDK. Use when setting up the CleanNetwork plugin, when the platform is unclear, or when a task spans both SDKs. Platform-specific endpoint work should use its matching bundled skill.
---

# Choose a CleanNetwork integration

Inspect the current consumer project and the requested scope before choosing a
platform. This plugin supplies instructions and examples; installing it does not
add a SwiftPM or Gradle dependency to the consumer.

1. Identify the relevant feature, language, SDK dependency and resolved version
   from its package/build files and existing providers. A repository can contain
   both platforms; an unrelated build file elsewhere is not enough to choose.
   If the task does not establish a target platform, ask that one question.
2. For Swift, read the bundled [iOS skill](../ioscleannetwork/SKILL.md), its
   entire integration guide and the complete example, including the manifest,
   sources, fixtures and tests. For Kotlin/Android, read the bundled
   [Android skill](../androidcleannetwork/SKILL.md). For requests spanning both
   platforms, apply each guide to its own consumer. The links resolve inside
   the installed plugin.
3. For Swift, use the iOS skill's fixed folders, names and XCTest structure
   inside the existing source and unit-test targets. Keep the existing modules.
   Even if the project has its own networking layer, place the new folders
   beside it and follow the iOS migration and wiring rules. For Kotlin/Android,
   preserve the project's architecture, naming, dependency injection, use cases
   and repositories. Domain and Data can be packages in one module or separate
   modules according to that project's conventions.
4. Keep Domain inputs and outputs independent of transport DTOs on both
   platforms. Preserve existing presentation and use the project's Presenter,
   ViewModel or equivalent when the task needs it. An SDK without UI needs no
   presentation layer. Ask only for missing endpoint or authentication facts
   that affect the requested behavior.

For an installation/setup question, report the selected SDK, its resolved
version (or that it is not installed), the guide selected and how it fits the
consumer. For an implementation request, continue with that skill and the
requested code/tests; do not stop at a setup report. Do not rewrite consumer
instruction files or install an SDK dependency solely because this skill loaded.

The bundled baselines are iOS **1.1.1** and Android **1.0.1**. The Swift
example requires iOSCleanNetwork 1.1.0 or later. Compare the guides with the
consumer's actual dependency. The source releases, commits and file checksums
are recorded in [the source lock](../../sources.lock.json). Plugin updates and
SDK dependency updates are separate operations.
