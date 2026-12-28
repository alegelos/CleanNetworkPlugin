import Foundation
import iOSCleanNetworkTesting

@testable import UserExample

extension UserAPISetup: URLSessionSetupProtocol {

    public var jsonFileName: String {
        switch self {
        case .getUser:
            return "getUser_success"
        case .createUser:
            return "createUser_success"
        }
    }

    public var jsonBundle: Bundle {
        .module
    }
}
