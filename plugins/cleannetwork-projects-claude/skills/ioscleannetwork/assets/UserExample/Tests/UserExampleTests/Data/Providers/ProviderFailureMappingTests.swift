import Foundation
import XCTest
import iOSCleanNetwork

@testable import UserExample

final class ProviderFailureMappingTests: XCTestCase {

    func test_providerFailure_keepsStatusAndBodyOfHttpFailure() throws {
        // Given
        let responseBody = Data(#"{"message":"Name is required"}"#.utf8)
        let httpFailure = HttpFailure(
            response: try makeHTTPURLResponse(statusCode: 422),
            body: responseBody
        )

        // When
        let providerError = UserExampleProviderError(providerFailure: httpFailure)

        // Then
        XCTAssertEqual(providerError, .httpFailure(statusCode: 422, body: responseBody))
    }

    func test_providerFailure_mapsURLErrorToConnection() {
        // Given
        let urlError = URLError(.notConnectedToInternet)

        // When
        let providerError = UserExampleProviderError(providerFailure: urlError)

        // Then
        XCTAssertEqual(providerError, .connection(urlError))
    }

    func test_providerFailure_mapsInvalidUrlToInvalidRequest() {
        // When
        let providerError = UserExampleProviderError(providerFailure: ApiErrors.invalidUrl)

        // Then
        XCTAssertEqual(providerError, .invalidRequest)
    }

    func test_providerFailure_mapsNonHTTPResponseToInvalidResponse() {
        // When
        let providerError = UserExampleProviderError(providerFailure: ApiErrors.undefined)

        // Then
        XCTAssertEqual(providerError, .invalidResponse)
    }

    func test_providerFailure_mapsDecodingErrorToInvalidResponse() {
        // Given
        let decodingError = DecodingError.dataCorrupted(
            DecodingError.Context(codingPath: [], debugDescription: "Unreadable")
        )

        // When
        let providerError = UserExampleProviderError(providerFailure: decodingError)

        // Then
        XCTAssertEqual(providerError, .invalidResponse)
    }

    func test_providerFailure_keepsProviderError() {
        // When
        let providerError = UserExampleProviderError(
            providerFailure: UserExampleProviderError.invalidRequest
        )

        // Then
        XCTAssertEqual(providerError, .invalidRequest)
    }

    func test_providerFailure_mapsOtherErrorsToUnexpected() {
        // When
        let providerError = UserExampleProviderError(providerFailure: Errors.other)

        // Then
        XCTAssertEqual(providerError, .unexpected)
    }
}

// MARK: - Helping Structures

extension ProviderFailureMappingTests {

    enum Errors: Error {
        case invalidResponse
        case other
    }

    private func makeHTTPURLResponse(statusCode: Int) throws -> HTTPURLResponse {
        guard
            let url = URL(string: "https://api.example.com/users"),
            let response = HTTPURLResponse(
                url: url,
                statusCode: statusCode,
                httpVersion: nil,
                headerFields: nil
            )
        else {
            throw Errors.invalidResponse
        }

        return response
    }
}
