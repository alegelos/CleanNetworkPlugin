import Foundation
import XCTest
import iOSCleanNetworkTesting

@testable import UserExample

final class UserExampleServiceProviderSpy: @unchecked Sendable {

    let user: UserProviderSpy

    init(userProvider: any UserProviderProtocol) {
        self.user = UserProviderSpy(wrapping: userProvider)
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
                userExpectedInvocations += expected
            }
        }

        assertInvocations(of: user, named: "user", userExpectedInvocations, file: file, line: line)
    }

    private func assertInvocations<Spy: ProviderSpyProtocol>(
        of spy: Spy,
        named name: String,
        _ expectedInvocations: [(Spy.MethodKey, Int)],
        file: StaticString,
        line: UInt
    ) {
        var expectedCounts: [Spy.MethodKey: Int] = [:]
        for (methodKey, expectedCount) in expectedInvocations {
            expectedCounts[methodKey, default: 0] += expectedCount
        }

        for methodKey in Spy.MethodKey.allCases {
            let actualCount = spy.invocationsCount[methodKey, default: 0]
            let expectedCount = expectedCounts[methodKey, default: 0]
            XCTAssertEqual(
                actualCount,
                expectedCount,
                "Expected \(name).\(methodKey) to be called \(expectedCount) time(s), but was called \(actualCount) time(s).",
                file: file,
                line: line
            )
        }
    }

    func resetAllCounters() {
        user.resetInvocationsCount()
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
                user.failingMethods(failingMethods)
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
