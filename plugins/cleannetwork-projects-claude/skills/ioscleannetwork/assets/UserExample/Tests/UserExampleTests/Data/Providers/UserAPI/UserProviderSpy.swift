import Foundation
import iOSCleanNetworkTesting

@testable import UserExample

final class UserProviderSpy: UserProviderProtocol, @unchecked Sendable, ProviderSpyProtocol {

    enum MethodKey: Hashable, CaseIterable {
        case getUser
        case createUser
    }

    var invocationsCount: [MethodKey: Int] = [:]
    var failingMethos: [(method: MethodKey, error: any Error)] = []

    private let wrappedProvider: any UserProviderProtocol

    init(wrapping wrappedProvider: any UserProviderProtocol) {
        self.wrappedProvider = wrappedProvider
    }

    func getUser(id: Int) async throws(UserExampleProviderError) -> User {
        increment(.getUser)
        try throwPlannedFailure(for: .getUser)
        return try await wrappedProvider.getUser(id: id)
    }

    func createUser(_ newUser: NewUser) async throws(UserExampleProviderError) -> User {
        increment(.createUser)
        try throwPlannedFailure(for: .createUser)
        return try await wrappedProvider.createUser(newUser)
    }
}

// MARK: - Helping Structures

private extension UserProviderSpy {

    func throwPlannedFailure(for method: MethodKey) throws(UserExampleProviderError) {
        do {
            try validateFailingMethods(method: method)
        } catch {
            throw UserExampleProviderError(providerFailure: error)
        }
    }
}
