import Foundation
import iOSCleanNetwork

final class UserAPIProvider: UserProviderProtocol {

    private let baseURL: URL
    private let apiKey: String
    private let session: any NetworkSessionProtocol
    private let jsonDecoder: JSONDecoder

    init(
        baseURL: URL,
        apiKey: String,
        session: any NetworkSessionProtocol,
        jsonDecoder: JSONDecoder = JSONDecoder()
    ) {
        self.baseURL = baseURL
        self.apiKey = apiKey
        self.session = session
        self.jsonDecoder = jsonDecoder
    }

    func getUser(id: Int) async throws(UserExampleProviderError) -> User {
        do {
            let apiEndpointSetup = UserAPISetup.getUser(
                baseURL: baseURL,
                apiKey: apiKey,
                id: id
            )

            let (responseData, _) = try await session.data(for: apiEndpointSetup)
            let responseDTO = try jsonDecoder.decode(
                UserAPISetup.UserResponseDTO.self,
                from: responseData
            )

            return responseDTO.domain
        } catch {
            throw UserExampleProviderError(providerFailure: error)
        }
    }

    func createUser(_ newUser: NewUser) async throws(UserExampleProviderError) -> User {
        do {
            let requestDTO = UserAPISetup.CreateUserRequestDTO(domain: newUser)

            let apiEndpointSetup = UserAPISetup.createUser(
                baseURL: baseURL,
                apiKey: apiKey,
                createUserRequest: requestDTO
            )

            let (responseData, _) = try await session.data(for: apiEndpointSetup)
            let responseDTO = try jsonDecoder.decode(
                UserAPISetup.UserResponseDTO.self,
                from: responseData
            )

            return responseDTO.domain
        } catch {
            throw UserExampleProviderError(providerFailure: error)
        }
    }

}
