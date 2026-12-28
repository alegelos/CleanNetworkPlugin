import Foundation

extension UserAPISetup {

    struct CreateUserRequestDTO: Encodable {

        let displayName: String

        enum CodingKeys: String, CodingKey {
            case displayName = "display_name"
        }

    }

}

// MARK: - Helping Structures

extension UserAPISetup.CreateUserRequestDTO {

    init(domain: NewUser) {
        self.init(displayName: domain.name)
    }

}
