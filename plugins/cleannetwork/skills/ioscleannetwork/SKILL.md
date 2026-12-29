---
name: ioscleannetwork
description: Create or update Swift endpoint integrations using iOSCleanNetwork in an app or SDK, including migrations from a project's existing HTTP client. Use the fixed Domain, Data and Composition layout, typed provider errors, nested DTOs and domain mapping where required, JSON fixtures, spies and XCTest tests. Exclude unrelated networking libraries and general SDK maintenance.
metadata:
  api-baseline: "1.1.1"
---

# iOSCleanNetwork integration

The [User example](assets/UserExample/) specifies the result. Match its folders,
names and tests file by file with the feature's own names, even in a project
with its own networking layer. Use the installed SDK's actual contracts. The
host determines formatting, import style and where to wire the provider.

## Establish the integration

1. Check the consumer's resolved version and existing iOSCleanNetwork providers.
   This skill targets 1.1.1. The SDK API is unchanged since 1.1.0.
   `failureReporting`, `HttpFailure`, `.delete`, `enqueue` and `receivedRequests`
   require 1.1.0 or later. Reuse an existing dependency and check its actual
   API. If it lacks required features, report the version gap before generating
   code that depends on them.
   Convert existing providers whose protocols declare `throws` with no error
   type only on explicit request. Conversion changes what callers catch.
   Without that request, use the typed pattern only for a new `<API>`. For
   an endpoint added to a provider with no declared error type, keep that
   provider's style. List existing providers with no declared error type and
   any endpoints added to them in the report. Never switch an existing
   Setup to `<Module>ApiSetupProtocol` without a conversion request because
   it changes failures for all its cases. This is the only exception to
   sharing one typed provider error across the module.
2. Before writing code, read the entire [integration guide](references/integration.md)
   and the complete [User example](assets/UserExample/), including its
   manifest, sources, tests and JSON fixtures.
3. Establish the method, path, base URL, authentication, request and response
   contract. Use the supplied API documentation for new calls. If the project
   already calls the endpoint, inspect the request it builds today and how
   callers handle failures. Ask for missing facts that would change behavior.
   Do not infer credentials, required fields, new endpoints or a refresh flow
   from a successful JSON sample.
4. Classify the work before choosing files. A **new integration** adds a call
   the project does not make yet. A **migration** adds an endpoint the project
   calls through its own network code. Apply the same pattern to both, then
   apply the migration rules below for model reuse, error mapping and wiring.

## Fixed layout and names

Work inside the owning source target and its unit-test target. Create missing
`Domain` and `Data` folders directly under `<SourceRoot>`, beside any existing
networking folder. Never put them inside that folder or create modules or
targets for them. Reuse existing Domain models and an existing composition
root in place. Omit composition only for an unwired migration. A migration
that reuses a host error adds no file in `Domain/Errors/`. Omit `ResponsesDTOs/`
when every response reuses an existing model.

```text
<SourceRoot>/
├── Composition/
│   ├── <Module>Configuration.swift
│   └── <Module>Module.swift
├── Domain/
│   ├── Errors/<Module>ProviderError.swift
│   ├── Models/<Model>.swift
│   └── Providers/<Feature>/<Feature>ProviderProtocol.swift
└── Data/
    └── APIs/
        ├── <Module>ApiSetupProtocol.swift
        ├── <ProviderError>+ProviderFailure.swift
        └── <API>/
            ├── <API>Setup.swift
            ├── <API>Provider.swift
            ├── RequestsDTOs/<Case>RequestDTO.swift
            └── ResponsesDTOs/<Case>ResponseDTO.swift

<TestRoot>/
└── Data/
    └── Providers/
        ├── <Module>ServiceProviderSpy.swift
        ├── ProviderFailureMappingTests.swift
        └── <API>/
            ├── <API>ProviderTests.swift
            ├── <API>Setup+Json.swift
            ├── <Feature>ProviderSpy.swift
            └── Jsons/<case>_<outcome>.json
```

| Placeholder | Meaning | User example |
| --- | --- | --- |
| `<SourceRoot>` | Directory containing the module's features. Use the parent of the networking folder that owns the existing call, or of the topmost networking folder for a new call (`Sources/App/Network` gives `Sources/App`). Otherwise use the source target's directory. | `Sources/UserExample` |
| `<TestRoot>` | Directory of that module's unit-test target | `Tests/UserExampleTests` |
| `<Module>` | Source target name | `UserExample` |
| `<ProviderError>` | The single typed error thrown by the module's provider protocols. New integrations create `<Module>ProviderError`. Migrations reuse the error the client throws and callers handle, creating one only if callers handle no such type (migration rule 8). | `UserExampleProviderError` |
| `<API>` | Full backend service name plus `API`. Expand abbreviations using the project's service documentation, routing or host names. Use one Setup and provider per service, never one per endpoint. | `UserAPI` |
| `<Feature>` | Domain capability exposed by the protocol, usually the model its methods return | `User` |
| `<case>`, `<Case>` | Endpoint resource in lowerCamelCase and UpperCamelCase. `POST /item-details` gives `itemDetails` even for `getItemDetails`. Add a verb only when cases share a resource, as in `getUser` and `createUser`. | `createUser`, `CreateUser` |
| `<Resource>` | Resource returned by multiple cases | `User` |
| `<Model>` | Domain model. Create only missing models. | `User` |

Derive `<Module>ApiSetupProtocol`, `<Module>ProviderError`,
`<Feature>ProviderProtocol`, `<API>Setup`, `<API>Provider`,
`<Case>RequestDTO`, `<Case>ResponseDTO`, `<Feature>ProviderSpy` and
`<Module>ServiceProviderSpy` from these names. Share `<Resource>ResponseDTO`
when several cases return the same resource. The Setup argument label drops
`DTO` and starts lowercase (`createUserRequest: CreateUserRequestDTO`).
Use `<case>_<outcome>.json`, for example `getUser_success.json`.

## Apply the pattern

- **Domain.** Import only Foundation. Declare `protocol <Feature>ProviderProtocol: Sendable`
  with `async throws(<ProviderError>)` methods taking and returning Domain
  values or primitives. All provider protocols in the module throw the same
  type. For a new integration create `enum <Module>ProviderError: Error, Equatable`
  in `Domain/Errors/` with the example's five cases (`httpFailure`, `connection`,
  `invalidRequest`, `invalidResponse` and `unexpected`). Match the protocol's
  access level. Omit the access modifier unless the host must expose it.
  Keep SDK types and DTOs out of Domain.
- **Setup.** Declare `enum <API>Setup` and a separate
  `extension <API>Setup: <Module>ApiSetupProtocol`. Each endpoint case takes, in order,
  `baseURL: URL`, primitive credentials (`String` or `String?`), path parameters
  and, for a body, the request DTO. Keep the project's credential labels.
  Implement `request`, `path`, `method`, `headers`, `body` and `queryItems` in
  that order. Never declare `failureReporting` in a Setup. In `Data/APIs/`,
  define `<Module>ApiSetupProtocol` once per module. It refines `ApiSetupProtocol`
  and supplies `.httpFailure` in an extension. A Setup conforming directly to
  `ApiSetupProtocol` gets `.apiErrors`, which discards the status and body.
  Copy the example's `request` builder, changing only the switch that extracts
  `baseURL`. Use a path without a leading slash. Declare
  `headers` with `get throws`. Add an optional header only for a non-nil value.
  In `body` create a `JSONEncoder` and return `try? jsonEncoder.encode(...)`
  for the DTO, or `nil` for a bodyless case. Return `[]` for an empty query.
- **DTOs.** Nest each `Encodable` request and `Decodable` response in
  `extension <API>Setup`, one file each in `RequestsDTOs/` or `ResponsesDTOs/`.
  If a JSON name differs, list every property in explicit `CodingKeys`. Never
  set encoder or decoder key strategies for DTOs. The only exception for a
  reused model is `existingModelJSONDecoder` in migration rule 5.
  Declare all helpers for nested JSON objects at any depth directly inside
  the outer DTO as siblings with a `DTO` suffix.
  Never use a project type as a DTO property, even if it is `Decodable`.
  Add `init(domain:)` under `// MARK: - Helping Structures` only for Domain
  model inputs. Use memberwise initialization for primitives. Put `var domain`
  under `// MARK: - Domain Mapper`. When mapping can fail, use `get throws`
  and declare `enum MappingError: Error, Equatable` in that extension. Put
  private mapping helpers last in a `private extension` under
  `// MARK: - Helping Structures`. Migration rule 5 allows returning an
  existing model without a response DTO.
- **Provider.** Use `final class <API>Provider: <Feature>ProviderProtocol` with
  `private let` properties. Its initializer takes the base URL or resolver
  first, then the same primitive credentials and labels as the Setup,
  `session: any NetworkSessionProtocol` without a default and
  `jsonDecoder: JSONDecoder = JSONDecoder()`. Build `requestDTO` for a body,
  then `apiEndpointSetup`. Call
  `let (responseData, _) = try await session.data(for: apiEndpointSetup)`,
  then decode `responseDTO` and return `responseDTO.domain` with `try` if needed,
  unless migration rule 5 permits direct decoding. Declare the protocol's
  `throws(<ProviderError>)` and wrap the entire method body in one `do`/`catch`.
  The catch contains only `throw <ProviderError>(providerFailure: error)`.
  The initializer in `Data/APIs/<ProviderError>+ProviderFailure.swift` is
  the only place that converts `HttpFailure`, `URLError`, `ApiErrors` and
  `DecodingError`. Follow the [typed error mapping](references/integration.md#typed-provider-errors).
  Do not retry, log or conform to `ApiProvider`.
- **Composition.** Always wire a new integration. Build the provider in
  `<Module>Module.create(configuration:session:)` with
  `session: any NetworkSessionProtocol = URLSession.shared`. Only that
  composition default names `URLSession.shared`. If a type outside the network
  folder already builds the module's dependencies at startup, apply the same
  rule there and do not add a second root.
- **Manifest.** Add only the package dependency with the example's `from:`
  requirement (use a local path when explicitly requested), `iOSCleanNetwork`
  on the source target, `iOSCleanNetworkTesting` on the unit-test target
  (both with `package: "iOSCleanNetwork"`) and test resources when case 1
  below applies. Leave tools version, platforms and Swift settings unchanged.
  The `IOS_CLEAN_NETWORK_PATH` switch belongs only to the example.
- **Authentication.** Keep token acquisition in the app. Use the SDK refresh
  helper only when the API requires it and the app supplies an appropriate
  `ApisGatewayProtocol`. Check unsupported methods and SDK limits in the guide.

## What follows the host project

Respect indentation, line length, file headers and lint. Keep the fixed pattern
and report lint conflicts with folders, names or test shape. If sources use
access-level imports, use `internal import iOSCleanNetwork` there. Tests use
plain imports and `@testable import <Module>`. Reuse header-name and API-version
constants in sources only, existing Domain models, the error callers handle
today, a runtime base URL resolver and the existing composition root when wiring.
Apart from these exceptions, the host's networking folders, network type names,
HTTP client and test framework do not shape these files.

## Migrate an endpoint the project already calls

1. Add the stack beside the existing network layer. Never edit, wrap, extend
   or remove its files or have that layer delegate to the new provider.
2. Use `URLSession` in production and `MockedURLSession` in tests. Do not write
   a custom session, wrap the old client or implement a status validator.
3. Match the current URL, dynamic routing, method, header names and values,
   and JSON keys and values exactly. Reuse source constants. Do not add a
   header such as `Accept` unless the current request sends it.
4. For runtime routing inject the project's resolver first. It is the only
   project networking type the provider takes. Resolve the URL on every call
   in a private throwing `baseURL` getter. Throw `ApiErrors.invalidUrl` on
   failure. Pass an empty path to a path-based resolver. Only Setup supplies
   the endpoint path. In `setUpWithError` use the simplest test environment
   (sandbox without routing options), resolve the same way and assert the
   actual expected absolute URL as a literal in the request test.
5. Return the existing Domain model. Reuse it as the response type, with no
   response DTO and no `.domain`, only when all of these hold: it already
   conforms to `Decodable`, the host decodes it from this same response today,
   and a DTO would copy every property one to one, with the same types and
   optionality and no default, conversion, validation, dropped or extra field.
   Decode it exactly as the host does today. If the host uses a
   `JSONDecoder()` with no settings, decode it with `jsonDecoder`. If it sets
   a key or date strategy, copy those settings into a private
   `existingModelJSONDecoder` helper in the provider file and use it only for
   reused models; never take a decoder object from the host. `jsonDecoder`
   never gets a key strategy. It decodes DTOs and, only when the host's
   decoder has no settings, a reused model. Keep it in the initializer even
   when no method uses it. Give every property a value in the fixture,
   because a wrong key strategy decodes optionals as `nil` without throwing.
   A migration where every response reuses a model has no `ResponsesDTOs/`
   folder. In every other case create a fresh response DTO
   mirroring every field and its optionality as decoded today, without extra
   wire fields, with nested DTOs, `CodingKeys` where needed and `.domain`.
   Never add `Decodable` to a model, or create a `Decodable` model, to skip a
   DTO. Create a fresh request DTO for every body even if a request type
   already exists.
6. Keep the method name. Replace a request-object parameter with the named
   primitives or Domain values it contains (`getItemDetails(request:)` becomes
   `getItemDetails(id:)`).
7. Use exactly the new-integration tests below. Do not add parity tests.
8. `<ProviderError>` is the concrete error type the existing client throws
   and its callers catch or switch over, whether or not the client declares
   `throws(T)`. Name it in the protocol. Never create `<Module>ProviderError`
   or edit the host's error. It is the only host networking type a Domain
   protocol may name. If callers handle no such type, create
   `<Module>ProviderError` as in a new integration. If the module's provider
   protocols already throw a `<ProviderError>`, keep that one and report the
   difference.
   Read how the existing client turns statuses, error bodies and transport
   failures into that error, and how its callers retry. Reproduce each
   outcome in `<ProviderError>(providerFailure:)`. That extension, in
   `Data/APIs/<ProviderError>+ProviderFailure.swift`, is the only thing the
   pattern adds to a host type: it adds no case and changes no host file.
   The initializer starts with the branch that passes a `<ProviderError>`
   through and ends with a `default`. Send every input the client never
   produced, such as a request that cannot be built, a mapper error and the
   `default` branch, to the case the client uses for a response it cannot
   read or, if it has none, to its most generic failure case.
   Decode an error body with a private `Decodable` struct with the `DTO`
   suffix under `// MARK: - Helping Structures` in that same file, using a
   plain `JSONDecoder()` and `CodingKeys` for every key the client reads
   through a key strategy. It is not a response DTO and never goes in
   `ResponsesDTOs/`.
   `ProviderFailureMappingTests` has one test per outcome: every branch,
   plus each result an error body can give (decoded and not decodable).
   This comparison of outcomes and retry decisions is the one rules 9 and 10
   refer to. Report every outcome you cannot reproduce and every input you
   sent to the fallback case.
9. Keep production callers on the old path for a proof of concept or without
   an explicit replacement request. Switch callers only on explicit request
   and after the comparison of rule 8 shows that no outcome they depend on
   is lost. The protocol throws the callers' own error type, so a switched
   caller keeps its error handling.
10. If production code does not construct the provider, it is unwired. Add
    no `Composition` folder, leave the existing root alone and add a doc
    comment on the provider describing its unwired state and the comparison
    findings. Report the open wiring decision.
11. Leave other manifests and project files for the same module untouched.
    Do not register files in distribution projects or podspecs missing the
    dependency. Report those gaps and any newer SDK toolchain requirement.

## Verify the integration

- Use XCTest in `<API>ProviderTests` with `setUpWithError`, `tearDown`,
  `// Given`, `// When`, `// Then` and `// When / Then` for both error tests.
  Of the two SDK products, `<API>ProviderTests` imports only
  `iOSCleanNetworkTesting`. `ProviderFailureMappingTests` imports `iOSCleanNetwork`.
  Build the base URL as the provider receives it. Store a
  `MockedURLSession()` in a test property, pass it to the real provider and
  wrap the provider in the service spy. For multiple providers, each test
  class builds all of them with a separate session per provider, as in the guide.
- Per Setup case, evaluate `try setup.request`. Name the test
  `test_<case>Setup_builds<Endpoint>EndpointWith<Credential>Authorization`.
  Omit `With…Authorization` without a credential. Derive the endpoint from
  the path (`users/{id}` gives `User`, `users` gives `Users`) and the credential
  from the authorization header (`APIKey`). Assert the absolute URL, method,
  every header and body against literals. For one DTO property compare exact
  bytes. For multiple properties compare dictionaries using `JSONSerialization`
  because `JSONEncoder` does not guarantee key order.
- Add `test_<case>Setup_omits…Without…` once per distinct optional value
  controlling a header, query item or field. Use the first case carrying it,
  omit the value and assert absence.
- Per protocol method, `test_<method>_returns…FromFixture` calls through
  `service.<feature>`. Compare the complete Domain value, then compare
  `session.receivedRequests` with the single request built by the Setup from
  the same inputs. For a body, also check `session.receivedRequests.first?.httpBody`
  against the Setup test's expected payload. `URLRequest ==` ignores the body.
  Skip that extra check for bodyless cases. Call `service.assertExpectedInvocations`.
- On the first protocol method only, add both error tests. Start each Given
  with `service.resetAllCounters()`. Use `do`/`catch` with `XCTFail` on success
  and check the following in the catch block.
  - `test_<method>_throwsServerErrorForStatus500` plans
    `session.enqueue(.status(500, body: …))` with a small JSON body. Assert
    the exact `<ProviderError>` mapped from that status and body, one recorded
    request with the endpoint URL and the invocation. The test must detect a
    Setup conforming directly to `ApiSetupProtocol`.
  - `test_<method>_throwsInjectedErrorBeforeReachingProvider` queues a spy
    failure of type `<ProviderError>`. The default is the mapped connection
    timeout. Assert the exact error, no recorded request and the invocation.
- In `<API>Setup+Json.swift` add test-only `URLSessionSetupProtocol` conformance
  with `public var jsonFileName` selecting a fixture per case and
  `public var jsonBundle`. The session builds and records each request,
  returns the fixture with status 200 by default and validates planned statuses
  with the SDK's HTTP validator. Give each provider its own session.
- Choose the fixture bundle in order.
  1. For a SwiftPM test target with resources or a newly created test target,
     process `Data/Providers/<API>/Jsons` and return `.module`.
  2. For an existing SwiftPM test target without resources, first search its
     tests for `Bundle.module`. Adding resources can shadow the bundle from
     `@testable import`. If used, or if resources are prohibited, add neither
     `resources` nor `exclude`. Load adjacent `Jsons` via `#filePath` and fail
     with `fatalError` when missing, as in the guide. Otherwise apply case 1.
  3. For an Xcode test bundle without SwiftPM, include the JSON in the test
     target and use the guide's `Bundle(for:)` marker in the Setup extension file.
- Always create both `@unchecked Sendable` test doubles, even for one provider.
  `<Feature>ProviderSpy` conforms to `ProviderSpyProtocol`. Methods declare
  `throws(<ProviderError>)`, increment, call `try throwPlannedFailure(for: …)`
  and forward. This private helper converts the planned failure through the
  same initializer. The service spy's `FailingMethods` takes `<ProviderError>`
  and defaults to the mapped connection timeout.
  `<Module>ServiceProviderSpy` exposes each feature spy as `let <feature>`,
  with `init(<feature>Provider:)` and one
  `.<feature>(...)` case per provider. It neither adopts provider protocols nor
  forwards methods. Its strict XCTest `assertExpectedInvocations` sums counts
  per method across all groups and checks every method of every provider,
  expecting zero for omissions. Use `XCTAssertEqual` on `invocationsCount`.
  The feature spy's SDK assertion reports Swift Testing issues. Keep mutable
  spies isolated to each test.
- Add one `ProviderFailureMappingTests` per module. Test every outcome of
  `<ProviderError>(providerFailure:)`, covering each branch and both readable
  and unreadable error bodies when decoded. Use `test_providerFailure_maps<Input>To<Case>`
  or `test_providerFailure_keeps<What>` for values passed through unchanged.
  If the error lacks `Equatable`, use `guard case` and check associated values
  here and in the two provider error tests.
- Add no other test files or cases unless requested. This includes separate
  Setup, spy, malformed-response, retry and `URLProtocol` tests. Later
  presentation tests wrap a Domain stub in the same service spy and inject
  `service.<feature>` into the consumer.
- Build the host and run its full unit-test suite after a manifest change,
  otherwise run the affected tests. Report real results and unverified parts.
  Fixtures do not verify live networking, authentication or server effects.

## Deliver in the requested context

Implement in place for an existing checkout. Supply complete usable files for
a standalone delivery and a ZIP when requested. Answer explanation requests
without generating files. Report the files created, commands and results,
unwired providers and reasons, and manifests missing the dependency.

Use fictional data and `example.com` in examples and new fixtures. Preserve
the host's actual base URL in a migration. Keep changes scoped to the consumer
integration unless the user explicitly asks for SDK API changes.
