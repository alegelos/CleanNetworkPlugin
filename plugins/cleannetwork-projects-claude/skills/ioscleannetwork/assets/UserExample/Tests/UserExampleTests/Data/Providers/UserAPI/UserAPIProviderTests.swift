import Foundation
import XCTest
import iOSCleanNetworkTesting

@testable import UserExample

final class UserAPIProviderTests: XCTestCase {

    private var userBaseURL: URL!
    private var service: UserExampleServiceProviderSpy!

    override func setUpWithError() throws {
        try super.setUpWithError()

        guard let userBaseURL = URL(string: "https://api.example.com") else {
            throw Errors.invalidBaseURL
        }

        let userAPIProvider = UserAPIProvider(
            baseURL: userBaseURL,
            apiKey: "example_api_key",
            session: MockedURLSession()
        )

        self.userBaseURL = userBaseURL
        self.service = UserExampleServiceProviderSpy(userProvider: userAPIProvider)
    }

    override func tearDown() {
        userBaseURL = nil
        service = nil
        super.tearDown()
    }

    private var sampleNewUser: NewUser {
        NewUser(name: "Sam Example")
    }

    func test_getUserSetup_buildsUserEndpointWithAPIKeyAuthorization() throws {
        // Given
        let getUserSetup = UserAPISetup.getUser(
            baseURL: userBaseURL,
            apiKey: "example_api_key",
            id: 7
        )

        // When
        let urlRequest = try getUserSetup.request

        // Then
        XCTAssertEqual(urlRequest.url?.absoluteString, "https://api.example.com/users/7")
        XCTAssertEqual(urlRequest.httpMethod, "GET")
        XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Authorization"), "Bearer example_api_key")
        XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Accept"), "application/json")
        XCTAssertNil(urlRequest.value(forHTTPHeaderField: "Content-Type"))
        XCTAssertNil(urlRequest.httpBody)
    }

    func test_createUserSetup_buildsUsersEndpointWithAPIKeyAuthorization() throws {
        // Given
        let createUserSetup = UserAPISetup.createUser(
            baseURL: userBaseURL,
            apiKey: "example_api_key",
            createUserRequest: UserAPISetup.CreateUserRequestDTO(domain: sampleNewUser)
        )

        // When
        let urlRequest = try createUserSetup.request

        // Then
        XCTAssertEqual(urlRequest.url?.absoluteString, "https://api.example.com/users")
        XCTAssertEqual(urlRequest.httpMethod, "POST")
        XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Authorization"), "Bearer example_api_key")
        XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Accept"), "application/json")
        XCTAssertEqual(urlRequest.value(forHTTPHeaderField: "Content-Type"), "application/json")
        XCTAssertEqual(urlRequest.httpBody, Data(#"{"display_name":"Sam Example"}"#.utf8))
    }

    func test_getUser_returnsUserFromFixture() async throws {
        // Given
        service.resetAllCounters()
        let expectedUser = User(id: 7, name: "Sam Example")

        // When
        let user = try await service.getUser(id: 7)

        // Then
        XCTAssertEqual(user, expectedUser)
        service.assertExpectedInvocations(
            .user(.getUser)
        )
    }

    func test_createUser_returnsCreatedUserFromFixture() async throws {
        // Given
        service.resetAllCounters()
        let expectedUser = User(id: 8, name: "Sam Example")

        // When
        let user = try await service.createUser(sampleNewUser)

        // Then
        XCTAssertEqual(user, expectedUser)
        service.assertExpectedInvocations(
            .user(.createUser)
        )
    }

    func test_getUser_throwsInjectedError() async {
        // Given
        service.resetAllCounters()
        service.failingMethods(
            .user(.getUser)
        )

        // When / Then
        do {
            _ = try await service.getUser(id: 7)
            XCTFail("Expected getUser to throw injected error")
        } catch {
            service.assertExpectedInvocations(
                .user(.getUser)
            )
        }
    }
}

extension UserAPIProviderTests {

    enum Errors: Error {
        case invalidBaseURL
    }
}
