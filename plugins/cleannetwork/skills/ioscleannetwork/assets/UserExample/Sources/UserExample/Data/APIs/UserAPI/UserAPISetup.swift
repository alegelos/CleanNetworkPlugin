import Foundation
import iOSCleanNetwork

enum UserAPISetup {
    case getUser(
        baseURL: URL,
        apiKey: String,
        id: Int
    )
    case createUser(
        baseURL: URL,
        apiKey: String,
        createUserRequest: CreateUserRequestDTO
    )
}

extension UserAPISetup: UserExampleApiSetupProtocol {

    var request: URLRequest {
        get throws {
            let requestBaseURL: URL

            switch self {
            case let .getUser(baseURL, _, _),
                 let .createUser(baseURL, _, _):
                requestBaseURL = baseURL
            }

            let fullURL = requestBaseURL.appendingPathComponent(path)

            guard var urlComponents = URLComponents(
                url: fullURL,
                resolvingAgainstBaseURL: false
            ) else {
                throw ApiErrors.invalidUrl
            }

            urlComponents.queryItems = queryItems.isEmpty ? nil : queryItems

            guard let resolvedURL = urlComponents.url else {
                throw ApiErrors.invalidUrl
            }

            var urlRequest = URLRequest(url: resolvedURL)
            urlRequest.httpMethod = method.rawValue

            for (field, value) in try headers {
                urlRequest.setValue(value, forHTTPHeaderField: field)
            }

            urlRequest.httpBody = body

            return urlRequest
        }
    }

    var path: String {
        switch self {
        case let .getUser(_, _, id):
            return "users/\(id)"
        case .createUser:
            return "users"
        }
    }

    var method: HttpMethod {
        switch self {
        case .getUser:
            return .get
        case .createUser:
            return .post
        }
    }

    var headers: [String: String] {
        get throws {
            switch self {
            case let .getUser(_, apiKey, _):
                return [
                    "Authorization": "Bearer \(apiKey)",
                    "Accept": "application/json"
                ]
            case let .createUser(_, apiKey, _):
                return [
                    "Authorization": "Bearer \(apiKey)",
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                ]
            }
        }
    }

    var body: Data? {
        let jsonEncoder = JSONEncoder()

        switch self {
        case .getUser:
            return nil
        case let .createUser(_, _, createUserRequest):
            return try? jsonEncoder.encode(createUserRequest)
        }
    }

    var queryItems: [URLQueryItem] {
        []
    }

}
