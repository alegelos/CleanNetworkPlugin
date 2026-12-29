import Foundation

enum UserExampleProviderError: Error, Equatable {
    case httpFailure(statusCode: Int, body: Data)
    case connection(URLError)
    case invalidRequest
    case invalidResponse
    case unexpected
}
