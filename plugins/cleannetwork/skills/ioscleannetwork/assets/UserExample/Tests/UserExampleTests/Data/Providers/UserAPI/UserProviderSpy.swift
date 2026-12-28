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

    func getUser(id: Int) async throws -> User {
        increment(.getUser)
        try validateFailingMethods(method: .getUser)
        return try await wrappedProvider.getUser(id: id)
    }

    func createUser(_ newUser: NewUser) async throws -> User {
        increment(.createUser)
        try validateFailingMethods(method: .createUser)
        return try await wrappedProvider.createUser(newUser)
    }
}
