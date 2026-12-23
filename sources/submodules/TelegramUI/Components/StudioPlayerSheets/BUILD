load("@build_bazel_rules_apple//apple:swift.bzl", "swift_library")

swift_library(
    name = "StudioPlayerSheets",
    module_name = "StudioPlayerSheets",
    srcs = glob(["Sources/**/*.swift"]),
    copts = ["-warnings-as-errors"],
    deps = [
        "//submodules/AccountContext:AccountContext",
        "//submodules/ComponentFlow:ComponentFlow",
        "//submodules/Components/ResizableSheetComponent:ResizableSheetComponent",
        "//submodules/Display:Display",
        "//submodules/GlassBarButtonComponent:GlassBarButtonComponent",
        "//submodules/BundleIconComponent:BundleIconComponent",
        "//submodules/ListActionItemComponent:ListActionItemComponent",
        "//submodules/ListSectionComponent:ListSectionComponent",
        "//submodules/MultilineTextComponent:MultilineTextComponent",
        "//submodules/Postbox:Postbox",
        "//submodules/SSignalKit/SwiftSignalKit:SwiftSignalKit",
        "//submodules/TelegramCore:TelegramCore",
        "//submodules/TelegramPresentationData:TelegramPresentationData",
        "//submodules/UniversalMediaPlayer:UniversalMediaPlayer",
        "//submodules/ViewControllerComponent:ViewControllerComponent",
    ],
)
