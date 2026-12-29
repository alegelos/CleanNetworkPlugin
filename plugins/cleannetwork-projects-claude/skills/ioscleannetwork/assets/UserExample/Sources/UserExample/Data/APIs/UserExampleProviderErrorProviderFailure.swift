import Foundation
import iOSCleanNetwork

extension UserExampleProviderError {

    init(providerFailure error: any Error) {
        switch error {
        case let providerError as UserExampleProviderError:
            self = providerError
        case let httpFailure as HttpFailure:
            self = .httpFailure(statusCode: httpFailure.statusCode, body: httpFailure.body)
        case let urlError as URLError:
            self = .connection(urlError)
        case ApiErrors.invalidUrl:
            self = .invalidRequest
        case ApiErrors.undefined:
            self = .invalidResponse
        case is DecodingError:
            self = .invalidResponse
        default:
            self = .unexpected
        }
    }

}
