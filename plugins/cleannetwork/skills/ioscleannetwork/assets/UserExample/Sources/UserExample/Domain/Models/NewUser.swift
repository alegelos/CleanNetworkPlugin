import Foundation

public struct NewUser: Equatable, Sendable {
    public let name: String

    public init(name: String) {
        self.name = name
    }
}
