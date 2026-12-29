import Foundation
import iOSCleanNetwork

protocol UserExampleApiSetupProtocol: ApiSetupProtocol {}

extension UserExampleApiSetupProtocol {

    var failureReporting: HttpFailureReporting {
        .httpFailure
    }

}
