// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "LoqSort",
    platforms: [.macOS(.v26)],
    targets: [
        // Rules and data logic with no SwiftUI, so tests run without the app.
        .target(name: "LoqSortKit"),
        .executableTarget(name: "LoqSortReader"),
        .executableTarget(
            name: "LoqSort",
            dependencies: ["LoqSortKit"],
            path: "Sources/LoqSort",
            // App code runs on the main thread unless you say otherwise.
            swiftSettings: [.defaultIsolation(MainActor.self)]
        ),
        .testTarget(name: "LoqSortKitTests", dependencies: ["LoqSortKit"]),
    ]
)
