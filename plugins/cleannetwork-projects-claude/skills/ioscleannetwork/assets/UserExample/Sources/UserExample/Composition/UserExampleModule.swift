import Foundation
import iOSCleanNetwork

public enum UserExampleError: Error, Equatable {
    case moduleNotInitialized
}

public final class UserExampleModule {

    nonisolated(unsafe) private static var sharedInstance: UserExampleModule?
    private static let sharedQueue = DispatchQueue(
        label: "com.example.userexample.module.threadSafeQueue",
        attributes: .concurrent
    )

    static var shared: UserExampleModule {
        get throws {
            try sharedQueue.sync {
                guard let sharedInstance else {
                    throw UserExampleError.moduleNotInitialized
                }

                return sharedInstance
            }
        }
    }

    private let userProvider: any UserProviderProtocol

    private init(userProvider: any UserProviderProtocol) {
        self.userProvider = userProvider
    }

    public static func create(
        configuration: UserExampleConfiguration,
        session: any NetworkSessionProtocol = URLSession.shared
    ) {
        sharedQueue.sync(flags: .barrier) {
            let userAPIProvider = UserAPIProvider(
                baseURL: configuration.baseURL,
                apiKey: configuration.apiKey,
                session: session
            )

            sharedInstance = UserExampleModule(userProvider: userAPIProvider)
        }
    }

    public static func destroy() {
        sharedQueue.sync(flags: .barrier) {
            sharedInstance = nil
        }
    }
}

// MARK: - Factory

extension UserExampleModule {

    func makeUserProvider() -> any UserProviderProtocol {
        userProvider
    }
}
