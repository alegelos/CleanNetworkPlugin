import Foundation

extension UserAPISetup {

    struct UserResponseDTO: Decodable {

        let id: Int
        let displayName: String

        enum CodingKeys: String, CodingKey {
            case id
            case displayName = "display_name"
        }

    }

}

// MARK: - Domain Mapper

extension UserAPISetup.UserResponseDTO {

    var domain: User {
        User(
            id: id,
            name: displayName
        )
    }

}
