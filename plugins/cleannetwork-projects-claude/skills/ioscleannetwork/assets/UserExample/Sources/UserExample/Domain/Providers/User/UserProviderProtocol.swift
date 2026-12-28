import Foundation

protocol UserProviderProtocol: Sendable {

    func getUser(id: Int) async throws -> User

    func createUser(_ newUser: NewUser) async throws -> User

}
