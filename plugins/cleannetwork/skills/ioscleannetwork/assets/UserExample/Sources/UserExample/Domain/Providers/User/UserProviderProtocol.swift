import Foundation

protocol UserProviderProtocol: Sendable {

    func getUser(id: Int) async throws(UserExampleProviderError) -> User

    func createUser(_ newUser: NewUser) async throws(UserExampleProviderError) -> User

}
