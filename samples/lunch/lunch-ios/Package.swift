// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "Lunch",
    platforms: [.iOS(.v16), .macOS(.v13)],
    targets: [
        .executableTarget(
            name: "Lunch",
            path: "Lunch",
            exclude: ["Info.plist"]
        )
    ]
)
