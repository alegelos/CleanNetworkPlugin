import Foundation
import XCTest

@testable import UserExample

final class UserExampleServiceProviderSpy: UserProviderProtocol, @unchecked Sendable {

    private let userProviderSpy: UserProviderSpy

    init(userProvider: any UserProviderProtocol) {
        self.userProviderSpy = UserProviderSpy(wrapping: userProvider)
    }

    func getUser(id: Int) async throws -> User {
        try await userProviderSpy.getUser(id: id)
    }

    func createUser(_ newUser: NewUser) async throws -> User {
        try await userProviderSpy.createUser(newUser)
    }
}

// MARK: - Spy methods calls tracker

extension UserExampleServiceProviderSpy {

    enum MethodsKeys {
        case user([(UserProviderSpy.MethodKey, Int)])

        static func user(_ keys: UserProviderSpy.MethodKey...) -> Self {
            .user(keys.map { ($0, 1) })
        }

        static func user(_ items: (UserProviderSpy.MethodKey, times: Int)...) -> Self {
            .user(items.map { ($0.0, $0.times) })
        }
    }

    func assertExpectedInvocations(
        _ expectedCalls: MethodsKeys...,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        var userExpectedInvocations: [(UserProviderSpy.MethodKey, Int)] = []

        for expectedCall in expectedCalls {
            switch expectedCall {
            case .user(let expected):
                userExpectedInvocations = expected
            }
        }

        for (methodKey, expectedCount) in userExpectedInvocations {
            let actualCount = userProviderSpy.invocationsCount[methodKey, default: 0]
            XCTAssertEqual(
                actualCount,
                expectedCount,
                "Expected \(methodKey) to be called \(expectedCount) time(s), but was called \(actualCount) time(s).",
                file: file,
                line: line
            )
        }
    }

    func resetAllCounters() {
        userProviderSpy.resetInvocationsCount()
    }
}

// MARK: - Spy failing methods

extension UserExampleServiceProviderSpy {

    enum FailingMethods {
        case user([(UserProviderSpy.MethodKey, Error)])

        static func user(
            _ keys: UserProviderSpy.MethodKey...,
            error: Error = Errors.timeout
        ) -> Self {
            .user(keys.map { ($0, error) })
        }

        static func user(
            _ failingMethods: (UserProviderSpy.MethodKey, Error)...
        ) -> Self {
            .user(failingMethods)
        }
    }

    func failingMethods(_ failingMethods: FailingMethods...) {
        for failingMethod in failingMethods {
            switch failingMethod {
            case .user(let failingMethods):
                userProviderSpy.failingMethods(failingMethods)
            }
        }
    }
}

// MARK: - Helping Structures

extension UserExampleServiceProviderSpy {

    enum Errors: Error {
        case timeout
    }
}
