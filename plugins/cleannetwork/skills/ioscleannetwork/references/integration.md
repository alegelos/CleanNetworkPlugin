# Integrating iOSCleanNetwork

The [iOSCleanNetwork skill](../SKILL.md) and its [complete User example](../assets/UserExample/)
define the folders, names, wiring and XCTest structure for every integration.
Read this guide and the whole example, including the manifest and fixtures,
before implementing the feature.

## Establish the contract first

1. Inspect the dependency, resolved SDK, interfaces and any existing providers.
   This guide and the example ship with **1.1.1** and support SDK 1.1.0.
   `failureReporting`, `HttpFailure`, `.delete`, `enqueue` and `receivedRequests`
   require 1.1.0 or later. Check other versions against the installed source.
   The SDK requires Swift tools 6.0 and iOS 15 or later. `throws(<ProviderError>)`
   uses the Swift 6.0 compiler the SDK already requires.
   Convert existing providers whose protocols declare `throws` with no error
   type only on explicit request. Conversion changes what callers catch.
   Without that request, use the typed pattern only for a new `<API>`. For
   an endpoint added to a provider with no declared error type, keep that
   provider's style. List existing providers with no declared error type and
   any endpoints added to them in the report. Never switch an existing
   Setup to `<Module>ApiSetupProtocol` without a conversion request because
   it changes failures for all its cases. This is the only exception to
   sharing one typed provider error across the module.
2. Establish the base URL, routing, method, path, parameters, headers, payloads,
   response fields, optionality and authentication from the API contract.
   For a migration, trace the request the host actually sends and how its
   callers handle failures. Apply [the migration rules](#migrating-an-endpoint-the-host-already-calls)
   even for a proof of concept. Ask about missing facts that affect behavior.
   Do not invent fields, credentials, pagination or token refresh.
3. Reuse existing Domain models and source and unit-test targets. Create
   missing pattern folders alongside the current network layer. Reuse an
   existing SDK dependency. See the [example manifest](../assets/UserExample/Package.swift).
4. Work in the consumer checkout. Deliver a standalone package or ZIP when
   requested. Use fictional User or Item data and `example.com` in examples
   and new fixtures. Keep the host's own base URL in an actual migration.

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

The service spy takes `init(<feature>Provider:)`, exposes `let <feature>` and
has one `.<feature>(...)` case per provider. Derive test names from the case, endpoint, credential and
Domain method as specified in [Tests](#tests).

| Layer | Consumer-owned types | Responsibility |
| --- | --- | --- |
| Domain | `User`, `NewUser`, `UserProviderProtocol` | Feature values and capabilities |
| Domain | `UserExampleProviderError` | The single error that provider callers receive |
| Data | `UserExampleApiSetupProtocol` | Supply `.httpFailure` to every Setup in the module |
| Data | `UserExampleProviderError+ProviderFailure` | Convert SDK and decoding failures to the provider error |
| Data | `CreateUserRequestDTO` | Encode the input for the wire |
| Data | `UserResponseDTO` | Decode the shared resource and map it with `.domain` |
| Data | `UserAPISetup` | Build both requests for the service |
| Data | `UserAPIProvider` | Convert inputs, execute, decode and map |
| Composition | `UserExampleConfiguration`, `UserExampleModule` | Construct and supply the provider |
| Tests | Provider tests, `ProviderFailureMappingTests`, Setup extension, fixtures, feature spy and service spy | Check requests, Domain and error mapping, invocations, a planned HTTP 500 and an injected spy error |

```swift
import Foundation

protocol UserProviderProtocol: Sendable {

    func getUser(id: Int) async throws(UserExampleProviderError) -> User

    func createUser(_ newUser: NewUser) async throws(UserExampleProviderError) -> User

}
```

Domain imports only Foundation. Use `async throws(<ProviderError>)` with
Domain values or primitives on both sides. All provider protocols in a
module throw the same type. A new integration defines the five-case
`enum <Module>ProviderError: Error, Equatable` in `Domain/Errors/` as shown
in [Typed provider errors](#typed-provider-errors). Omit the access modifier
unless the host must expose the protocol. Keep SDK types and mapping out
of Domain. Migration rule 8 allows the protocol to name the host's error.

Use the host's indentation, line length, file headers and lint rules. Report
any lint conflict and keep the pattern's folders, names and test shape.
When sources use access-level imports, write `internal import iOSCleanNetwork`
in sources. Use plain imports and `@testable import <Module>` in tests.
Reuse header and API version constants in sources only, existing Domain models,
the error callers handle today, dynamic base URL resolution and the composition
root when wiring. Apart from these exceptions, do not copy the host's network
folder layout, networking type names, test framework or HTTP client.

## Construct requests with ApiSetupProtocol

Declare one `enum <API>Setup` per backend service. Give each endpoint one case
taking `baseURL: URL`, credentials as primitives (`String` or `String?` with
the project's labels), path parameters and, for a body, the request DTO, in
that order. Put conformance in a separate
`extension <API>Setup: <Module>ApiSetupProtocol`. Implement the first six
members in the order shown. The SDK supplies no request builder. Never declare
`failureReporting` in a Setup. The module protocol supplies it for all cases.

| Property | Type and accessor | Meaning |
| --- | --- | --- |
| `request` | `URLRequest { get throws }` | Fully constructed request |
| `path` | `String { get }` | Endpoint path used by the setup's own builder |
| `method` | `HttpMethod { get }` | Supported HTTP method |
| `headers` | `[String: String] { get throws }` | Header values. Access with `try` when needed |
| `body` | `Data? { get }` | Already encoded optional request body. This getter cannot throw |
| `queryItems` | `[URLQueryItem] { get }` | Parameters incorporated by the setup's own builder |
| `failureReporting` | `HttpFailureReporting { get }` | The SDK defaults to `.apiErrors`. `<Module>ApiSetupProtocol` provides `.httpFailure` once for the module. Never declare this property in a Setup. |

`HttpMethod` supports `.get`, `.post`, `.put`, `.patch` and `.delete`, with uppercase raw values. There is no `.head`. If the requested API needs another method, surface this compatibility requirement and agree on an explicit approach. Do not generate nonexistent enum cases or silently substitute a method.

Copy `request` from [UserAPISetup.swift](../assets/UserExample/Sources/UserExample/Data/APIs/UserAPI/UserAPISetup.swift).
Change only the switch extracting `baseURL` to cover the service's cases.

- `path` has no leading slash. Append it to the base URL, including any base
  path prefix. Let `URLComponents` construct the URL. Throw `ApiErrors.invalidUrl`
  if construction fails. Set `httpMethod` from `method.rawValue`.
- `headers` uses `get throws`. Apply each field from `try headers` with
  `setValue(_:forHTTPHeaderField:)`. Include an optional header only when
  its value is present. For example, a case carrying a session token can use
  this branch.

```swift
case let .getItem(_, apiKey, sessionToken, _):
    var headers = [
        "Authorization": "Bearer \(apiKey)"
    ]

    if let sessionToken {
        headers["X-Session-Token"] = sessionToken
    }

    return headers
```

- `body` creates a `JSONEncoder` and returns `try? jsonEncoder.encode(createUserRequest)`
  for the POST case. The getter cannot throw. The example's simple string
  DTO encodes without failure. An encoding error would produce `nil`, so the
  request test must assert the payload. Bodyless cases return `nil` and
  require no request DTO. Assign `body` to `httpBody`.
- Build documented query parameters as `URLQueryItem` values, including any
  required base query in `queryItems`. The builder replaces the URL's query
  with that list, using `nil` for an empty list. Return `[]` when there are none.

## Request and response DTOs

Nest each DTO in `extension <API>Setup` in its own file. Requests conform to
`Encodable` and responses to `Decodable`. See
[CreateUserRequestDTO.swift](../assets/UserExample/Sources/UserExample/Data/APIs/UserAPI/RequestsDTOs/CreateUserRequestDTO.swift)
and [UserResponseDTO.swift](../assets/UserExample/Sources/UserExample/Data/APIs/UserAPI/ResponsesDTOs/UserResponseDTO.swift).
When any property name differs from its JSON key, declare explicit `CodingKeys`
listing every property of that type. Never configure a key strategy on either
the encoder or decoder for DTOs. Only `existingModelJSONDecoder` for a
reused model in migration rule 5 may use a key strategy.

For nested JSON objects at any depth, declare every helper directly inside
the outer request or response DTO. Give them a `DTO` suffix, as siblings in
that file. Never put them in their own files, nest them inside one another or
use a project type as a DTO property, even if it is already `Decodable`.
[Migration rule 5](#migrating-an-endpoint-the-host-already-calls) allows a
provider to return an existing model without a response DTO.

Only a Domain model input gets `init(domain:)` under `// MARK: - Helping Structures`.
Use the memberwise initializer for primitives. Put `var domain` under
`// MARK: - Domain Mapper`. When mapping can fail, use a throwing getter
and declare `enum MappingError: Error, Equatable` in the same extension.
Put private helpers such as a nested DTO's mapper last in a `private extension`
under `// MARK: - Helping Structures`. Here the Item contract requires a
nonempty display name.

```swift
import Foundation

extension ItemAPISetup {

    struct ItemResponseDTO: Decodable {

        let id: Int
        let displayName: String
        let price: PriceDTO

        enum CodingKeys: String, CodingKey {
            case id
            case displayName = "display_name"
            case price
        }

        struct PriceDTO: Decodable {

            let amountInCents: Int
            let currencyCode: String

            enum CodingKeys: String, CodingKey {
                case amountInCents = "amount_in_cents"
                case currencyCode = "currency_code"
            }

        }

    }

}

// MARK: - Domain Mapper

extension ItemAPISetup.ItemResponseDTO {

    enum MappingError: Error, Equatable {
        case emptyDisplayName
    }

    var domain: Item {
        get throws {
            guard !displayName.isEmpty else {
                throw MappingError.emptyDisplayName
            }

            return Item(
                id: id,
                name: displayName,
                price: price.domain
            )
        }
    }

}

// MARK: - Helping Structures

private extension ItemAPISetup.ItemResponseDTO.PriceDTO {

    var domain: Price {
        Price(
            amountInCents: amountInCents,
            currencyCode: currencyCode
        )
    }

}
```

End the provider method's `do` block with `return try responseDTO.domain` in this case.

## Execute, decode and map in the provider

`NetworkSessionProtocol` is a class-bound, `Sendable` protocol. Every session implements both of these async throwing methods.

```swift
func data(for apiRequestSetup: ApiSetupProtocol) async throws -> (Data, URLResponse)

func dataWithUnauthorizedRefreshRetry(
    apiAccessProvider: ApisGatewayProtocol,
    buildEndpoint: (String) -> ApiSetupProtocol
) async throws -> (Data, URLResponse)
```

Use `final class <API>Provider: <Feature>ProviderProtocol`. Store dependencies
in `private let` properties. The initializer takes the base URL (or runtime
resolver) first, then the credentials with the Setup's primitive types and
labels, `session: any NetworkSessionProtocol` without a default and
`jsonDecoder: JSONDecoder = JSONDecoder()`. Pass credential values individually,
never the project object holding them.

Follow this sequence and variable names from
[UserAPIProvider.swift](../assets/UserExample/Sources/UserExample/Data/APIs/UserAPI/UserAPIProvider.swift).

```swift
func createUser(_ newUser: NewUser) async throws(UserExampleProviderError) -> User {
    do {
        let requestDTO = UserAPISetup.CreateUserRequestDTO(domain: newUser)
        let apiEndpointSetup = UserAPISetup.createUser(
            baseURL: baseURL,
            apiKey: apiKey,
            createUserRequest: requestDTO
        )
        let (responseData, _) = try await session.data(for: apiEndpointSetup)
        let responseDTO = try jsonDecoder.decode(UserAPISetup.UserResponseDTO.self, from: responseData)
        return responseDTO.domain
    } catch {
        throw UserExampleProviderError(providerFailure: error)
    }
}
```

For primitive inputs use the memberwise initializer. Omit `requestDTO` for
bodyless calls. Configure the injected decoder only for date or data formats
the API requires. `jsonDecoder` never gets a key strategy. It decodes DTOs
and, only when the host's decoder has no settings, a reused model. Express
JSON names in `CodingKeys`. Map every element for a collection and use `try`
for a throwing mapper. Follow the documented contract for empty or differently
shaped successes. Wrap the entire method body in one `do`/`catch`. Convert
errors only in that catch by calling `<ProviderError>(providerFailure:)`.
Do not log, retry or branch on the error in the provider.

Use `URLSession` in production and `MockedURLSession` in tests. Never implement
a custom session for this pattern or layer one over a host HTTP client.
Keep `@unchecked Sendable` on the test doubles only. The SDK's `ApiProvider`
protocol exposes read-only `baseURL: URL` and `session: NetworkSessionProtocol`.
It supplies no implementation and the pattern does not adopt it.

## Typed provider errors

### One error per module

```swift
import Foundation

enum UserExampleProviderError: Error, Equatable {
    case httpFailure(statusCode: Int, body: Data)
    case connection(URLError)
    case invalidRequest
    case invalidResponse
    case unexpected
}
```

- All feature protocols in the module throw this one error. A new integration
  creates `<Module>ProviderError` in `Domain/Errors/`. Match the protocol's
  access level. Import only Foundation and keep SDK types out of the error.
- In a migration, reuse the concrete error the client throws and callers
  handle, even if the client does not declare `throws(T)`. Leave it in place.
  Create an error only if callers handle no such type. See
  [migration rule 8](#migrating-an-endpoint-the-host-already-calls).

### One reporting policy per module

```swift
import Foundation
import iOSCleanNetwork

protocol UserExampleApiSetupProtocol: ApiSetupProtocol {}

extension UserExampleApiSetupProtocol {

    var failureReporting: HttpFailureReporting {
        .httpFailure
    }

}
```

- Declare `<Module>ApiSetupProtocol` once in `Data/APIs/` beside the service
  directories. Every Setup conforms to it and never declares `failureReporting`.
- Swift selects the more specific default implementation even when a session
  reads the property through `any ApiSetupProtocol`. A Setup conforming
  directly to `ApiSetupProtocol` gets `.apiErrors` and loses the status and
  body. That still compiles. The [status 500 test](#provider-tests) detects it.

### One conversion initializer

```swift
import Foundation
import iOSCleanNetwork

extension UserExampleProviderError {

    init(providerFailure error: any Error) {
        switch error {
        case let providerError as UserExampleProviderError:
            self = providerError
        case let httpFailure as HttpFailure:
            self = .httpFailure(statusCode: httpFailure.statusCode, body: httpFailure.body)
        case let urlError as URLError:
            self = .connection(urlError)
        case ApiErrors.invalidUrl:
            self = .invalidRequest
        case ApiErrors.undefined:
            self = .invalidResponse
        case is DecodingError:
            self = .invalidResponse
        default:
            self = .unexpected
        }
    }

}
```

- `Data/APIs/<ProviderError>+ProviderFailure.swift` is the only place that
  converts `HttpFailure`, `ApiErrors`, `DecodingError` and `URLError`. It belongs
  in Data because it uses SDK types. The Setup can still throw
  `ApiErrors.invalidUrl` and the mapping tests can supply these inputs.
- Keep the switch flat. Each branch has one result and its own test. Pass
  an existing `<ProviderError>` through unchanged, including a planned spy
  failure or an error already thrown by the provider.
- With `.httpFailure` the adapter throws `ApiErrors.undefined` only for a
  non-HTTP response, which maps to `.invalidResponse`. Request construction
  can throw `ApiErrors.invalidUrl`, which maps to `.invalidRequest`.
- In a new integration the default branch maps other errors to `.unexpected`,
  including other `ApiErrors` and a throwing `.domain` mapper's `MappingError`.
  Add a distinct case only if a caller needs it. Add a branch here and a
  corresponding `ProviderFailureMappingTests` test. Migration rule 8 defines
  the fallback for a reused error.

A provider method that calls the SDK without the `catch` does not compile.
Its declared `throws(<ProviderError>)` cannot propagate `any Error`.

## What the real URLSession adapter validates

The SDK's `URLSession` conformance evaluates `try setup.request`, performs the request and validates the resulting HTTP response. Both reporting modes return the original data and response for `200..<300`. The table shows the default `.apiErrors` mapping.

| Response | Error |
| --- | --- |
| Non-HTTP response | `ApiErrors.undefined` |
| 400 | `ApiErrors.invalidBody` |
| 401 | `ApiErrors.unauthorized` |
| 403 | `ApiErrors.forbidden` |
| 404 | `ApiErrors.notFound` |
| 500..<600 | `ApiErrors.serverError` |
| Other non-2xx status | `ApiErrors.undefined` |

In the default mode, the adapter discards the error body. Statuses **408,
409, 413, 422 and 429** all reach the caller as `ApiErrors.undefined`, and all
5xx responses become `ApiErrors.serverError`.

A Setup can opt into `var failureReporting: HttpFailureReporting { .httpFailure }`.
Every non-2xx HTTP response then throws `HttpFailure`. Its `statusCode` is the
exact code, `body` contains the bytes received (empty if absent), `response`
is the original `HTTPURLResponse` with its URL and headers, and `apiError`
is the value from the table. For example, 422 maps to `.undefined` and 501
to `.serverError` without losing the actual status. The public
`HttpFailure(response:body:)` initializer derives both codes from the response
and maps a success status to `.undefined`. Its description includes only the
status and byte count. Avoid logging the response or body.

The integration pattern selects this mode through `<Module>ApiSetupProtocol`.
Every provider receives `HttpFailure` for non-2xx HTTP responses and converts
it to the module's typed error.

In this mode, the only `ApiErrors` value the adapter itself throws is
`.undefined` for a non-HTTP response. In both modes request construction and
transport errors propagate unchanged. A custom session decides how to honor
`failureReporting`. See the [migration comparison and wiring decision](#migrating-an-endpoint-the-host-already-calls).

## Optional authentication and one retry

Only add authentication scaffolding when the endpoint requires it. The application supplies an `ApisGatewayProtocol` class implementing `apisAccessToken(policy:) async throws -> String`. It owns fetching, refreshing, storing and caching the API access token, including concurrent refresh coordination. The SDK supplies neither a token service nor a cache implementation.

`AccessTokenPolicy.useCache(minTTL:)` expresses a requested minimum remaining lifetime. `.forceRefresh` requests a fresh token. `.default` is `.useCache(minTTL: 180)` — **three minutes**. The convenience call `apisAccessToken()` passes `.default`. Honoring the policy is the gateway's responsibility.

Both SDK implementations of `dataWithUnauthorizedRefreshRetry(apiAccessProvider:buildEndpoint:)` follow these steps.

1. Obtain a token with the default policy and pass it into `buildEndpoint`.
2. Execute the resulting setup.
3. On `ApiErrors.unauthorized` or an `HttpFailure` with status 401 from that initial attempt, obtain a token with `.forceRefresh`, rebuild the endpoint with the new token and execute once more.
4. Propagate errors from the second attempt. There is no third attempt or general retry/backoff mechanism.

The initial `do` block includes token acquisition, so either form of unauthorized error from the gateway also enters this refresh path. Other errors propagate immediately. The closure is nonthrowing. Perform throwing payload preparation before passing it. Read the closure's token argument when building headers so the retry cannot reuse a captured stale token. Do not add this helper to an unauthenticated endpoint merely to match an example.

## Composition

Always wire a new integration. Use
[the configuration](../assets/UserExample/Sources/UserExample/Composition/UserExampleConfiguration.swift)
and [the module](../assets/UserExample/Sources/UserExample/Composition/UserExampleModule.swift)
as the pattern. `<Module>Module.create(configuration:session:)` builds the
providers with `session: any NetworkSessionProtocol = URLSession.shared`.
Only this composition default names `URLSession.shared`. Supply the resulting
Domain protocols to consumers. When a type outside the network folder already
constructs dependencies at module startup, build the provider there under the
same rule. Do not add a second root. Only a migration that keeps its current
callers on the old path omits wiring.

## Tests

Use XCTest for every integration, including projects with other test frameworks.
Under `<TestRoot>/Data/Providers/`, create the service spy and
[ProviderFailureMappingTests.swift](../assets/UserExample/Tests/UserExampleTests/Data/Providers/ProviderFailureMappingTests.swift)
once per module. Add one directory per API containing the provider tests,
the test-only Setup extension, the feature spy and `Jsons/<case>_<outcome>.json`.
Use plain imports, `XCTest` for test cases and `@testable import <Module>`.
Of the two SDK products, `<API>ProviderTests` imports only `iOSCleanNetworkTesting`.
`ProviderFailureMappingTests` imports `iOSCleanNetwork`. Keep the existing
test target dependencies.

### Provider tests

Use one `<API>ProviderTests: XCTestCase` per API. In `setUpWithError` call
`try super.setUpWithError()` and establish the base URL as the provider
receives it. Store a `MockedURLSession()` in a test property, pass it to the
real provider and wrap the provider in `<Module>ServiceProviderSpy`. Clear
the base URL, session and service in `tearDown`, then call `super.tearDown()`.

For multiple providers, repeat `setUpWithError` in each class without a shared
setup helper. Build **all** real providers and pass them to the service spy.
Only the provider under test receives the stored session. Give every other
provider a fresh `MockedURLSession()`. Store only the current API's base URL
as a test property. Keep the other base URLs local to `setUpWithError`.

Use `// Given`, `// When` and `// Then`. For both error tests start Given with
`service.resetAllCounters()`, use `// When / Then`, call through
`service.<feature>` inside `do`, use `XCTFail` on success and put the assertions
in `catch`.

| Count | Test name | Required check |
| --- | --- | --- |
| One per Setup case | `test_<case>Setup_builds<Endpoint>EndpointWith<Credential>Authorization` | Evaluate `try setup.request` with values present. Assert absolute URL including query, method, every header and body, including absence where applicable. |
| One per distinct optional value controlling a header, query item or field | `test_<case>Setup_omits<Element>Without<Value>` | Use the first case carrying it. Omit the value and assert the element is absent. |
| One per protocol method | `test_<method>_returns…FromFixture` | Call through `service.<feature>`. Compare the complete Domain value. Compare `session.receivedRequests` with the one request that the Setup case builds from the same inputs. For a case with a body, also compare `session.receivedRequests.first?.httpBody` with the bytes the Setup test expects, because `URLRequest ==` ignores the body. A bodyless case adds no body assert. A failure that prints the same URL on both sides means the method or a header differs. Call `assertExpectedInvocations`. |
| One total, for the first protocol method | `test_<method>_throwsServerErrorForStatus500` | Plan `session.enqueue(.status(500, body: …))` with a small JSON body. Fail on success. Assert the exact `<ProviderError>` mapped from that status and body, one received request with the endpoint URL, and the invocation. This detects a Setup conforming directly to `ApiSetupProtocol`. |
| One total, for the first protocol method | `test_<method>_throwsInjectedErrorBeforeReachingProvider` | Queue a `<ProviderError>` through the spy. The default is the mapped connection timeout. Fail on success. Assert the exact error, no received request and the invocation. |
| One per mapping outcome in `ProviderFailureMappingTests` | `test_providerFailure_maps<Input>To<Case>` or `test_providerFailure_keeps<What>` for unchanged values | Test each initializer branch and each result of decoding an error body, including both readable and unreadable bodies. |

If `<ProviderError>` does not conform to `Equatable`, use `guard case` and
check associated values in the mapping, status 500 and injected failure tests.

Derive `<Endpoint>` from the path (`users/{id}` gives `User`, `users` gives
`Users`) and `<Credential>` from the authorization credential (`APIKey`).
Drop `With<Credential>Authorization` when there is no credential. Use literal
strings for the expected URL, method, header names and values. Sharing the
Setup's constants could let an incorrect value pass both sides of the test.

For a token carried by both cases, add the absence test only for `getItem`.

```swift
func test_getItemSetup_omitsSessionTokenWithoutSession() throws {
    // Given
    let getItemSetup = ItemAPISetup.getItem(
        baseURL: itemBaseURL,
        apiKey: "example_api_key",
        sessionToken: nil,
        id: 7
    )

    // When
    let urlRequest = try getItemSetup.request

    // Then
    XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Authorization"), "Bearer example_api_key")
    XCTAssertNil(urlRequest.value(forHTTPHeaderField: "X-Session-Token"))
}
```

Assert `nil` for a bodyless request. Compare exact bytes for a single-property
request DTO, as in the User example. For multiple properties compare the
dictionary using `JSONSerialization` because `JSONEncoder` does not guarantee
object key order.

```swift
func test_createItemSetup_buildsItemsEndpointWithAPIKeyAuthorization() throws {
    // Given
    let createItemSetup = ItemAPISetup.createItem(
        baseURL: itemBaseURL,
        apiKey: "example_api_key",
        sessionToken: "example_session_token",
        createItemRequest: ItemAPISetup.CreateItemRequestDTO(domain: sampleNewItem)
    )

    // When
    let urlRequest = try createItemSetup.request

    // Then
    XCTAssertEqual(urlRequest.url?.absoluteString, "https://api.example.com/items")
    XCTAssertEqual(urlRequest.httpMethod, "POST")
    XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Authorization"), "Bearer example_api_key")
    XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "X-Session-Token"), "example_session_token")
    XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Content-Type"), "application/json")

    let bodyData = try XCTUnwrap(urlRequest.httpBody)
    let bodyObject = try JSONSerialization.jsonObject(with: bodyData) as? NSDictionary
    let expectedBodyObject: NSDictionary = [
        "display_name": "Desk Lamp",
        "price_in_cents": 1200
    ]
    XCTAssertEqual(bodyObject, expectedBodyObject)
}
```

### Fixtures and manifest

Add `extension <API>Setup: URLSessionSetupProtocol` only in the test target.
See [UserAPISetup+Json.swift](../assets/UserExample/Tests/UserExampleTests/Data/Providers/UserAPI/UserAPISetup+Json.swift).
Declare both witnesses `public` for the public protocol in the separate test
module. Keep the production Setup internal. `jsonFileName: String` selects
one fixture per case without the `.json` extension. Override `jsonBundle: Bundle`
because the protocol defaults to `.main`.

In `Package.swift` add only the dependency (`.package(url: "https://github.com/alegelos/iOSCleanNetwork", from: "1.1.0")`,
or the requested local path), the runtime product `iOSCleanNetwork` on the
source target, `iOSCleanNetworkTesting` on the unit-test target, and resources
when case 1 applies. Both products use `package: "iOSCleanNetwork"`. Do not copy
the example's `IOS_CLEAN_NETWORK_PATH` switch, change tools version, platforms
or Swift settings, or add targets to separate the layers.

Choose the bundle in this order.

1. **SwiftPM test target with resources or a newly created test target.**
   Add `.process("Data/Providers/<API>/Jsons")` to the existing resources
   list, preserving other entries, or declare
   `resources: [.process("Data/Providers/<API>/Jsons")]`. Return `.module`.
2. **Existing SwiftPM test target without resources.** Before adding resources,
   search its tests for `Bundle.module`. Today that name can resolve to the
   production bundle exposed by `@testable import`. SwiftPM would generate a
   test bundle accessor shadowing it. If any test uses that name or the project
   documents that this target cannot declare resources, add neither `resources`
   nor `exclude`. Load the adjacent `Jsons` directory via `#filePath` as below.
   This requires the source fixtures to be present at test time. SwiftPM can
   warn about unhandled JSON files in this case. Report the warning and keep
   the bundle lookup intact. If neither condition applies, use case 1.
3. **Xcode test bundle without a SwiftPM manifest.** Give the JSON files
   test-target membership and include them in Copy Bundle Resources.
   Declare `private final class FixtureBundleMarker: NSObject {}` in
   `<API>Setup+Json.swift` and return `Bundle(for: FixtureBundleMarker.self)`.

For case 2, fail explicitly if the fixture directory is missing.

```swift
extension ItemAPISetup: URLSessionSetupProtocol {

    public var jsonFileName: String {
        switch self {
        case .getItem:
            return "getItem_success"
        case .createItem:
            return "createItem_success"
        }
    }

    // `#filePath` instead of `.module`: this test target cannot declare resources.
    public var jsonBundle: Bundle {
        let jsonsDirectoryURL = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .appendingPathComponent("Jsons")

        guard let jsonsBundle = Bundle(url: jsonsDirectoryURL) else {
            fatalError("Item API fixtures missing at \(jsonsDirectoryURL.path)")
        }

        return jsonsBundle
    }
}
```

### What fixtures prove

Each provider under test uses its own `MockedURLSession`. The session builds
`try setup.request`, records it in `receivedRequests` and consumes the next
planned answer in the same critical section. A construction error records
nothing and consumes nothing. Plans are FIFO, independent of request content.
Use `enqueue` with an array or variadic arguments. A planned `.failure(error)`
throws after recording, even before URL validation. A missing URL or invalid
HTTP response construction otherwise throws `ApiErrors.invalidUrl`.

By default the session returns the fixture with HTTP 200 and the request URL.
A planned `.status(code, body:headers:)` uses the supplied bytes and headers.
With no explicit body, only 2xx other than 204 and 205 need the fixture. Other
statuses use empty data. Test a bodyless success with `enqueue(.status(204))`.
When a fixture is needed, missing `URLSessionSetupProtocol` conformance throws
`MockedURLSession.Errors.invalidMockedRequestSetup`. Missing files throw
`JSONReader.Errors.fileNameNotFound` and file-read errors propagate.

The session validates the HTTP response with the same code and reporting
policy as the real adapter. JSON content alone cannot simulate an HTTP error.
There is no live request.

| Check | Technique | Example or boundary |
| --- | --- | --- |
| Fixture decoding and mapping | Inject `MockedURLSession` into the real provider and assert Domain values, the received request and calls | [UserAPIProviderTests.swift](../assets/UserExample/Tests/UserExampleTests/Data/Providers/UserAPI/UserAPIProviderTests.swift) |
| Request construction | Evaluate `try setup.request`. Check URL, query, method, headers and body (nil, exact bytes or a dictionary as above). | [UserAPIProviderTests.swift](../assets/UserExample/Tests/UserExampleTests/Data/Providers/UserAPI/UserAPIProviderTests.swift) |
| Malformed responses, mapping failures or transport errors | Only on explicit request, supply controlled bytes with `enqueue(.status(200, body: data))` or a transport error with `enqueue(.failure(error))`. | A spy failure occurs before forwarding. A planned session status exercises the real provider and SDK validation. |
| HTTP validation and retry | Plan `enqueue(.status(500, body: …))` with a JSON body by default. Only on explicit request, test other statuses, token policy or retries, for example with `enqueue(.status(401), .status(200))`. | Use `receivedRequests` to check attempts and rebuilt authorization when testing retry. |

The provider tests and `ProviderFailureMappingTests` are the complete default
suite. Do not add separate Setup or spy tests, custom sessions, live calls,
or other test files. If explicitly asked to test retry, cover initial success,
one unauthorized then success, repeated unauthorized, other errors and
refresh failure.

## Provider spy and service spy

Always create both test doubles, even for one provider. Use `@unchecked Sendable`
on both and isolate mutable state to one test with serialized calls. The SDK
does not synchronize counters or queues. Never use this annotation in
production to bypass a concurrency error.

[UserProviderSpy.swift](../assets/UserExample/Tests/UserExampleTests/Data/Providers/UserAPI/UserProviderSpy.swift)
implements `final class UserProviderSpy: UserProviderProtocol, @unchecked Sendable, ProviderSpyProtocol`.
Define `MethodKey: Hashable, CaseIterable` with one case per method. Preserve
the public spelling `failingMethos`.

```swift
var invocationsCount: [MethodKey: Int] = [:]
var failingMethos: [(method: MethodKey, error: any Error)] = []
```

Each method declares `throws(<ProviderError>)`, calls `increment(...)`, then
`try throwPlannedFailure(for: …)` and forwards to the wrapped provider.
The private helper calls `try validateFailingMethods(method: …)` in a
`do` block and converts any failure with `<ProviderError>(providerFailure:)`
in its `catch`. A failed call still counts.
`failingMethods(_:)` appends failures. Validation removes and throws the first
matching failure in FIFO order per method, skipping entries for other methods.
`resetInvocationsCount()` clears counts alone.

[UserExampleServiceProviderSpy.swift](../assets/UserExample/Tests/UserExampleTests/Data/Providers/UserExampleServiceProviderSpy.swift)
wraps each provider in its feature spy and exposes it as a property, for
example `let user: UserProviderSpy`. Call `try await service.user.getUser(id: 7)`.
The service spy adopts no provider protocols and forwards no Domain methods.
Two providers can therefore expose the same method signature and track calls
independently. Keep `resetAllCounters()` and `failingMethods(_:)`.
`FailingMethods` accepts only `<ProviderError>` and defaults to the error
mapped from `URLError(.timedOut)`. Use `.map { ($0.0, $0.1) }` to pass the
typed tuples to the SDK's `(MethodKey, Error)` interface.

Call `service.assertExpectedInvocations` from XCTest. Never call the feature
spy's SDK assertion there because it records Swift Testing issues. The service
spy collects expectations by provider with `+=`. Its private generic
`assertInvocations` helper sums counts by method within and across groups.
Both `.user(.getUser), .user(.getUser)` and `.user(.getUser, .getUser)` expect
two calls. Invoke the helper **once for every provider**, even an omitted one.
Walk `Spy.MethodKey.allCases` and compare `invocationsCount` with expected
counts using `XCTAssertEqual`. Missing counts default to zero on both sides.
Include the provider and method in diagnostics and forward the caller's file
and line. With no arguments, `service.assertExpectedInvocations()` checks that
nothing was called.

For example, after one call to each of two providers, assert both together.

```swift
service.assertExpectedInvocations(
    .user(.getUser),
    .item(.getItem)
)
```

When adding a provider, update the service spy in four places.

1. Add the `let <feature>` property and its initializer parameter. Wrap the
   provider in the new feature spy.
2. Add its case and both convenience functions in each of `MethodsKeys` and
   `FailingMethods`, then add its switch branch in `failingMethods(_:)`.
3. In `assertExpectedInvocations`, add the expected calls array, switch branch
   and unconditional `assertInvocations` call for the new spy.
4. Reset the new spy's counters in `resetAllCounters()`.

The compiler checks switch exhaustiveness. It gives no warning if you omit
the helper call, allowing an unexpected call to an unlisted provider to pass.

If presentation code later needs tests, wrap a Domain stub in the same service
spy and inject `service.<feature>`. Do not add those tests during integration.

## Migrating an endpoint the host already calls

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

For rule 5, the host already decodes a `Decodable` `Product` with the same
fields as the response using a snake-case decoder. Callers handle `ShopNetworkError`.

```swift
func getProduct(id: Int) async throws(ShopNetworkError) -> Product {
    do {
        let apiEndpointSetup = ProductAPISetup.product(
            baseURL: baseURL,
            apiKey: apiKey,
            id: id
        )

        let (responseData, _) = try await session.data(for: apiEndpointSetup)

        return try existingModelJSONDecoder.decode(Product.self, from: responseData)
    } catch {
        throw ShopNetworkError(providerFailure: error)
    }
}

// MARK: - Helping Structures

private extension ProductAPIProvider {

    // Same settings as the decoder the host uses for Product today.
    var existingModelJSONDecoder: JSONDecoder {
        let jsonDecoder = JSONDecoder()
        jsonDecoder.keyDecodingStrategy = .convertFromSnakeCase
        return jsonDecoder
    }

}
```

If the host uses an unconfigured `JSONDecoder()`, omit the helper and decode
with `jsonDecoder`. This example assumes a stored `baseURL`. If rule 4 also
applies, pass `baseURL: try baseURL` and put both helpers in the same
`private extension`. Only `existingModelJSONDecoder` may use a key strategy.
Do not set one for DTOs, `jsonDecoder` or the error body in rule 8.

For rule 4, append this helper to the provider file. Pass `baseURL: try baseURL`
when constructing each Setup case.

```swift
// MARK: - Helping Structures

private extension ItemAPIProvider {

    // Read on every call: the project can change the gateway address at runtime.
    var baseURL: URL {
        get throws {
            guard let baseURL = addressResolver.itemAPIURL(path: "") else {
                throw ApiErrors.invalidUrl
            }

            return baseURL
        }
    }

}
```

## Verify the host integration

Build the consuming targets and run required type, lint and static checks.
Run the **entire host unit-test suite after any manifest edit**, including tests
that read existing bundles. Otherwise run the affected tests. Use the project's
Xcode scheme and an available iOS simulator for iOS-specific checks.

For the sample on macOS 14+ with Swift 6.0+, run from `assets/UserExample`.
The first command resolves the public dependency. To test a local SDK instead,
set `SDK_ROOT` to its checkout and run the second command.

```sh
swift test --triple "$(uname -m)-apple-macosx14.0"
IOS_CLEAN_NETWORK_PATH="$SDK_ROOT" swift test --triple "$(uname -m)-apple-macosx14.0"
```

Expect thirteen XCTest cases covering two requests, two fixture mappings
with recorded requests, a planned HTTP 500 with its body, one failure
injected by the spy and seven provider error mapping outcomes.
If Command Line Tools select an older deployment target for a dependency,
prefix the command with
`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` to use full Xcode.
The host build checks shared code. To exercise iOS, test the `UserExample`
scheme on an available simulator. No test needs a live endpoint.

Report files created or changed, commands actually run and their results,
unverified behavior, any unwired provider and why, manifests missing the
dependency, toolchain gaps and lint conflicts. Fixture success does not
establish live behavior, status handling, authentication or server effects.
