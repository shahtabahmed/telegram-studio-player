import Foundation
import UIKit
import Display
import ComponentFlow
import SwiftSignalKit
import AccountContext
import ViewControllerComponent
import ResizableSheetComponent
import ListSectionComponent
import ListActionItemComponent
import MultilineTextComponent
import GlassBarButtonComponent
import BundleIconComponent
import TelegramPresentationData
import TelegramCore

// Studio Player — the Subtitles and Audio Track pickers.
//
// Both sheets are the same radio-list shape (one section, one row per track, a
// check on the active one), so they share a content component parameterized by
// an option table. The lists are built only from components the app already
// uses — ListSectionComponent / ListActionItemComponent with the .glass style —
// so the sheets follow the current Liquid Glass design.
//
// Options are computed on the caller side (see the Gallery item patch) and stay
// free of UIKit, which is what makes them unit-testable.

/// One row of either sheet, plain data on purpose.
struct StudioPlayerTrackOption<Value: Equatable>: Equatable {
    let value: Value
    let title: String
    let subtitle: String?
    let isSelected: Bool
}

private final class StudioPlayerTrackListContentComponent<Value: Equatable>: Component {
    typealias EnvironmentType = ViewControllerComponentContainer.Environment

    let title: String
    let options: [StudioPlayerTrackOption<Value>]
    let select: (Value) -> Void

    init(title: String, options: [StudioPlayerTrackOption<Value>], select: @escaping (Value) -> Void) {
        self.title = title
        self.options = options
        self.select = select
    }

    static func == (lhs: StudioPlayerTrackListContentComponent<Value>, rhs: StudioPlayerTrackListContentComponent<Value>) -> Bool {
        if lhs.title != rhs.title {
            return false
        }
        if lhs.options != rhs.options {
            return false
        }
        return true
    }

    final class View: UIView {
        private let section = ComponentView<Empty>()
        private var component: StudioPlayerTrackListContentComponent<Value>?

        override init(frame: CGRect) {
            super.init(frame: frame)
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: StudioPlayerTrackListContentComponent<Value>, availableSize: CGSize, state: EmptyComponentState, environment: Environment<EnvironmentType>, transition: ComponentTransition) -> CGSize {
            self.component = component

            let environment = environment[EnvironmentType.self].value
            let theme = environment.theme
            let strings = environment.strings

            let sideInset: CGFloat = 16.0
            let sectionWidth = availableSize.width - sideInset * 2.0
            let headerFont = Font.regular(13.0)

            // The sheet's own title bar overlays the top of the content, so the
            // section starts 82.0 pt down (same offset the call sheets use).
            var contentHeight: CGFloat = 82.0

            let items: [AnyComponentWithIdentity<Empty>] = component.options.enumerated().map { index, option in
                return AnyComponentWithIdentity(id: option.value, component: AnyComponent(ListActionItemComponent(
                    theme: theme,
                    style: .glass,
                    title: AnyComponent(MultilineTextComponent(
                        text: .plain(NSAttributedString(string: option.title, font: Font.regular(17.0), textColor: option.isSelected ? theme.list.itemAccentColor : theme.list.itemPrimaryTextColor)),
                        maximumNumberOfLines: 1
                    )),
                    subtitle: option.subtitle.map { subtitle in
                        return AnyComponent(MultilineTextComponent(
                            text: .plain(NSAttributedString(string: subtitle, font: Font.regular(13.0), textColor: theme.list.itemSecondaryTextColor)),
                            maximumNumberOfLines: 1
                        ))
                    },
                    leftIcon: option.isSelected ? .check(ListActionItemComponent.Check(style: .round, isSelected: true, toggle: nil)) : nil,
                    accessory: .none,
                    action: { [weak self] _ in
                        guard let self, !option.isSelected else {
                            return
                        }
                        self.component?.select(option.value)
                    }
                )))
            }

            let size = self.section.update(
                transition: transition,
                component: AnyComponent(ListSectionComponent(
                    theme: theme,
                    style: .glass,
                    header: AnyComponent(MultilineTextComponent(
                        text: .plain(NSAttributedString(string: component.title.uppercased(), font: headerFont, textColor: theme.list.freeTextColor)),
                        maximumNumberOfLines: 1
                    )),
                    footer: nil,
                    items: items
                )),
                environment: {},
                containerSize: CGSize(width: sectionWidth, height: 10000.0)
            )
            if let sectionView = self.section.view {
                if sectionView.superview == nil {
                    self.addSubview(sectionView)
                }
                transition.setFrame(view: sectionView, frame: CGRect(origin: CGPoint(x: sideInset, y: contentHeight), size: size))
            }
            contentHeight += size.height
            contentHeight += 24.0 + environment.safeInsets.bottom

            return CGSize(width: availableSize.width, height: contentHeight)
        }
    }

    func makeView() -> View {
        return View(frame: CGRect())
    }

    func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<EnvironmentType>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self, availableSize: availableSize, state: state, environment: environment, transition: transition)
    }
}

// MARK: - Sheet scaffolding (shared by both pickers)

private final class StudioPlayerTrackSheetComponent<Value: Equatable>: Component {
    typealias EnvironmentType = ViewControllerComponentContainer.Environment

    let title: String
    let options: [StudioPlayerTrackOption<Value>]
    let select: (Value) -> Void
    let dismiss: () -> Void

    init(title: String, options: [StudioPlayerTrackOption<Value>], select: @escaping (Value) -> Void, dismiss: @escaping () -> Void) {
        self.title = title
        self.options = options
        self.select = select
        self.dismiss = dismiss
    }

    static func == (lhs: StudioPlayerTrackSheetComponent<Value>, rhs: StudioPlayerTrackSheetComponent<Value>) -> Bool {
        return lhs.title == rhs.title && lhs.options == rhs.options
    }

    final class View: UIView {
        private let sheet = ComponentView<(ViewControllerComponentContainer.Environment, ResizableSheetComponentEnvironment)>()
        private let animateOut = ActionSlot<Action<()>>()

        private var component: StudioPlayerTrackSheetComponent<Value>?
        private weak var state: EmptyComponentState?
        private var environment: ViewControllerComponentContainer.Environment?

        override init(frame: CGRect) {
            super.init(frame: frame)
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: StudioPlayerTrackSheetComponent<Value>, availableSize: CGSize, state: EmptyComponentState, environment: Environment<EnvironmentType>, transition: ComponentTransition) -> CGSize {
            self.component = component
            self.state = state
            self.environment = environment

            let sheetSize = self.sheet.update(
                transition: transition,
                component: AnyComponent(ResizableSheetComponent<ViewControllerComponentContainer.Environment>(
                    content: AnyComponent(StudioPlayerTrackListContentComponent(
                        title: component.title,
                        options: component.options,
                        select: { [weak self] value in
                            guard let self else {
                                return
                            }
                            self.component?.select(value)
                            // switching a track keeps the player open; the sheet closes
                            // and the position slider never moves (see the gallery patch)
                            self.dismiss()
                        }
                    )),
                    titleItem: AnyComponent(MultilineTextComponent(
                        text: .plain(NSAttributedString(string: component.title, font: Font.semibold(17.0), textColor: environment.theme.list.itemPrimaryTextColor)),
                        maximumNumberOfLines: 1
                    )),
                    leftItem: AnyComponent(GlassBarButtonComponent(
                        size: CGSize(width: 44.0, height: 44.0),
                        backgroundColor: nil,
                        isDark: environment.theme.overallDarkAppearance,
                        state: .glass,
                        component: AnyComponentWithIdentity(id: "close", component: AnyComponent(BundleIconComponent(
                            name: "Navigation/Close",
                            tintColor: environment.theme.list.itemPrimaryTextColor
                        ))),
                        action: { [weak self] _ in
                            self?.dismiss()
                        }
                    )),
                    backgroundColor: .color(environment.theme.list.modalBlocksBackgroundColor),
                    animateOut: self.animateOut
                )),
                environment: {
                    environment
                },
                forceUpdate: true,
                containerSize: availableSize
            )
            if let sheetView = self.sheet.view {
                if sheetView.superview == nil {
                    self.addSubview(sheetView)
                }
                transition.setFrame(view: sheetView, frame: CGRect(origin: CGPoint(), size: sheetSize))
            }
            return sheetSize
        }
    }

    func makeView() -> View {
        return View(frame: CGRect())
    }

    func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<EnvironmentType>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self, availableSize: availableSize, state: state, environment: environment, transition: transition)
    }
}

/// The public sheet the player presents. `present(controller, in: .window(.root))`,
/// exactly like the other component sheets.
public final class StudioPlayerTrackSheet<Value: Equatable>: ViewControllerComponentContainer {
    public init(
        context: AccountContext,
        title: String,
        options: [StudioPlayerTrackOption<Value>],
        select: @escaping (Value) -> Void
    ) {
        self.component = StudioPlayerTrackSheetComponent(
            title: title,
            options: options,
            select: select,
            dismiss: { [weak self] in
                self?.dismiss()
            }
        )
        super.init(navigationBarAppearance: .none, navigationPresentation: .flatModal)
    }

    required public init(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private let component: StudioPlayerTrackSheetComponent<Value>

    public override func viewDidLoad() {
        super.viewDidLoad()

        self.displayNode.View.addSubnode(self.node)
        self.node.view.setComponent(self.component, availableSize: self.displayNode.bounds.size)
    }
}

// MARK: - Option builders (plain data, unit-testable)

public func studioPlayerSubtitleOptions(tracks: [SubtitleTrack], selected: Int, strings: PresentationStrings) -> [StudioPlayerTrackOption<Int>] {
    var options: [StudioPlayerTrackOption<Int>] = [
        StudioPlayerTrackOption(value: -1, title: strings.StudioPlayer_Subtitles_Off, subtitle: nil, isSelected: selected == -1)
    ]
    for (index, track) in tracks.enumerated() {
        let subtitle: String?
        switch track.kind {
        case .embedded:
            subtitle = strings.StudioPlayer_Subtitles_Embedded
        case .sidecar(let fileName, _):
            subtitle = fileName
        case .generated(.transcription):
            subtitle = strings.StudioPlayer_Subtitles_AutoGenerated
        case .generated(.translation(let source)):
            subtitle = strings.StudioPlayer_Subtitles_Translated(source)
        }
        options.append(StudioPlayerTrackOption(
            value: index,
            title: track.displayName,
            subtitle: subtitle,
            isSelected: selected == index
        ))
    }
    return options
}

public func studioPlayerAudioOptions(streams: [MediaAudioStreamInfo], selected: Int) -> [StudioPlayerTrackOption<Int>] {
    return streams.enumerated().map { index, stream in
        return StudioPlayerTrackOption(
            value: index,
            title: stream.displayName,
            subtitle: index == 0 ? "Original" : nil,
            isSelected: selected == index
        )
    }
}
