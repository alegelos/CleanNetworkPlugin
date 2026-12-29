# Local feature and bug work

Implement the request in the existing consumer checkout. The project-generation
and migration tools do not implement these routes. Keep consumer source, private
API documents, payloads, logs and credentials local; no remote Projects call is
needed. Follow the host's instructions and retain unrelated local changes.

## Establish the affected path

1. Identify the requested feature or bug, the affected targets/modules and their
   existing tests. Read the nearest implemented feature and trace the relevant
   Domain contract, use case/repository if present, Data provider, composition
   and caller. Include a Presenter/ViewModel or UI only when that path has one.
2. Inspect dependency declarations, the resolved iOSCleanNetwork version and the
   installed SDK source for APIs used by the change. Read the relevant parts of
   the bundled [iOS integration guide](../../ioscleannetwork/references/integration.md)
   when transport is involved. Check the guide's API requirements against the
   installed SDK. The guide alone does not require upgrading the dependency
   or adopting the single-module migration profile.
3. Keep the host's layout, naming, injection, access control and test conventions.
   Domain/Data can be folders in one target or separate modules. Reuse existing
   use cases and repositories; do not introduce a parallel architecture. Preserve
   library public APIs unless the request explicitly changes them. A library
   without presentation needs no screen, ViewModel or application target.
4. Establish the expected behavior from the request and its contract. For a
   network change, use the actual API documentation and existing configuration
   for methods, paths, input/output fields, authentication and errors. Ask for
   missing facts that determine behavior while progressing independent work.
   Fictional fixtures or the starter's Users contract are not evidence of the
   consumer's API. Preserve the current live endpoint and authentication design.

An adoption receipt is neither a prerequisite nor evidence that a maintenance
change is correct. Do not create or refresh one for these routes.

## Add a feature

- Define the observable addition and relevant success, edge and failure cases.
  Follow the closest existing feature through only the layers it needs. A local
  validation, sorting or presentation change may need no network files at all.
- Extend existing contracts or add the smallest matching feature implementation.
  Keep Domain inputs and outputs independent of transport. When networking is
  needed, reuse the existing session and dependency injection, keep DTOs and
  response mapping in Data, and follow the installed SDK's actual contracts.
  Add only missing request, provider, mapping, resource and wiring pieces.
- Exercise the new behavior through the real affected implementation. Add
  targeted tests for the requested result and meaningful failure/edge cases;
  retain coverage of existing callers. Build consuming targets when contracts,
  target membership, access control or dependency wiring change.

## Fix a bug

- Record the trigger, observed result and expected result. Reproduce the failure
  on the current code with the smallest deterministic regression test or affected
  flow. Confirm it fails for the reported behavior, rather than a broken build or
  unrelated setup problem, before changing the implementation when possible.
- Trace the failure to its cause and correct the responsible code. Preserve
  unrelated behavior, current public contracts, error semantics and architecture;
  do not replace a customized provider or screen with generated stock files.
  Prefer a regression at the boundary that exposed the bug over a test of the
  proposed implementation detail.
- Run the same regression after the fix and the affected existing tests. Report
  the failing result before and the passing result after with their commands.
  If reproduction is unavailable or nondeterministic, state that explicitly and
  distinguish the checks actually run from a demonstrated red/green regression.

## Verify and deliver

Run the host's required checks and a build/test scope that covers the affected
targets and callers. Use its supported toolchain. Exercise iOS-specific changes
on an available iOS simulator; a host-only Swift test does not prove that flow.
For a pure library change, test and build the library and relevant consumers
without inventing a UI or a simulator-only acceptance requirement.

For networking, use the guide's testing boundaries: fixtures through the real
provider verify decoding/mapping; separately evaluate the outgoing request when
it changes. Cover affected error behavior with deterministic sessions or a
controlled transport. `MockedURLSession` does not evaluate `setup.request` or
validate HTTP statuses, so a fixture success cannot prove request construction,
authentication refresh or live backend behavior.

Deliver the implemented feature or corrected behavior, changed files, commands
and actual results, plus material unverified behavior. For a bugfix, include the
reproduction evidence or its limitation. Do not stop at an architecture plan,
test plan or generated-file preview when the checkout is available for the
requested implementation.
