// swift-tools-version: 6.0

import Foundation
import PackageDescription

let sdkDependency: Package.Dependency
if let localPath = ProcessInfo.processInfo.environment["IOS_CLEAN_NETWORK_PATH"],
   !localPath.isEmpty {
    sdkDependency = .package(name: "iOSCleanNetwork", path: localPath)
} else {
    sdkDependency = .package(
        url: "https://github.com/alegelos/iOSCleanNetwork",
        from: "1.1.0"
    )
}

let package = Package(
    name: "UserExample",
    platforms: [
        .iOS(.v15),
        .macOS(.v14)
    ],
    products: [
        .library(name: "UserExample", targets: ["UserExample"])
    ],
    dependencies: [sdkDependency],
    targets: [
        .target(
            name: "UserExample",
            dependencies: [
                .product(name: "iOSCleanNetwork", package: "iOSCleanNetwork")
            ]
        ),
        .testTarget(
            name: "UserExampleTests",
            dependencies: [
                "UserExample",
                .product(name: "iOSCleanNetworkTesting", package: "iOSCleanNetwork")
            ],
            resources: [
                .process("Data/Providers/UserAPI/Jsons")
            ]
        )
    ]
)
