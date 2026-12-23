import Foundation
import UIKit
import Display
import ComponentFlow
import SwiftSignalKit
import AccountContext
import ViewControllerComponent
import ResizableSheetComponent
import MultilineTextComponent
import GlassBarButtonComponent
import BundleIconComponent
import TelegramPresentationData
import MediaPlayer

// Studio Player — the Studio EQ panel and the karaoke lyrics sheet.
//
// Both are hosted in a ResizableSheetComponent like the other Studio Player
// sheets. The EQ panel is a custom component (no List rows: it needs ten
// draggable band bars), the lyrics sheet is a custom text component driven by
// the media clock.

// MARK: - Studio EQ

private final class StudioEqualizerContentComponent: Component {
    typealias EnvironmentType = ViewControllerComponentContainer.Environment

    let presets: [StudioEQPreset]
    let selected: StudioEQPreset
    let gains: [Float]
    let applyPreset: (StudioEQPreset) -> Void
    let setGain: (Int, Float) -> Void

    init(presets: [StudioEQPreset], selected: StudioEQPreset, gains: [Float], applyPreset: @escaping (StudioEQPreset) -> Void, setGain: @escaping (Int, Float) -> Void) {
        self.presets = presets
        self.selected = selected
        self.gains = gains
        self.applyPreset = applyPreset
        self.setGain = setGain
    }

    static func == (lhs: StudioEqualizerContentComponent, rhs: StudioEqualizerContentComponent) -> Bool {
        return lhs.selected == rhs.selected && lhs.gains == rhs.gains
    }

    final class View: UIView, UIScrollViewDelegate {
        private let presetRow = ComponentView<Empty>()
        private let board = ComponentView<Empty>()
        private var component: StudioEqualizerContentComponent?
        private var draggedBand: Int?

        override init(frame: CGRect) {
            super.init(frame: frame)
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: StudioEqualizerContentComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<EnvironmentType>, transition: ComponentTransition) -> CGSize {
            self.component = component

            let environment = environment[EnvironmentType.self].value
            let theme = environment.theme
            let strings = environment.strings

            let sideInset: CGFloat = 16.0
            let contentWidth = availableSize.width - sideInset * 2.0
            var contentHeight: CGFloat = 82.0

            // preset chips
            let chipFont = Font.regular(15.0)
            let chipInsets = UIEdgeInsets(top: 9.0, left: 14.0, bottom: 9.0, right: 14.0)
            var chipX: CGFloat = 0.0
            let chips = component.presets.map { preset -> AnyComponentWithIdentity<Empty> in
                let title = NSAttributedString(string: preset.title, font: chipFont, textColor: preset == component.selected ? theme.list.itemCheckColors.fillColor : theme.list.itemPrimaryTextColor)
                let x = chipX
                chipX += ceil(title.size(atWidth: .greatestFiniteMagnitude).width) + chipInsets.left + chipInsets.right + 8.0
                return AnyComponentWithIdentity(id: preset.rawValue, component: AnyComponent(ButtonComponent(
                    background: ButtonComponent.Background(
                        color: preset == component.selected ? theme.list.itemCheckColors.fillColor : theme.list.itemBlocksBackgroundColor,
                        foreground: preset == component.selected ? theme.list.itemCheckColors.foregroundColor : theme.list.itemPrimaryTextColor
                    ),
                    content: AnyComponentWithIdentity(id: preset.rawValue, component: AnyComponent(MultilineTextComponent(text: .plain(title)))),
                    contentInsets: chipInsets,
                    cornerRadius: 16.0,
                    action: { [weak self] in
                        self?.component?.applyPreset(preset)
                    }
                )))
            }

            let presetRowSize = self.presetRow.update(
                transition: transition,
                component: AnyComponent(HStackComponent(items: chips, spacing: 8.0)),
                environment: {},
                containerSize: CGSize(width: contentWidth, height: 100.0)
            )
            if let presetRowView = self.presetRow.view {
                if presetRowView.superview == nil {
                    self.addSubview(presetRowView)
                }
                transition.setFrame(view: presetRowView, frame: CGRect(origin: CGPoint(x: sideInset, y: contentHeight), size: presetRowSize))
            }
            contentHeight += presetRowSize.height + 20.0

            // band bars: fixed band count, vertical fill from the 0 dB line
            let boardHeight: CGFloat = 190.0
            let bandCount = component.gains.count
            let slotWidth = contentWidth / CGFloat(bandCount)
            let barWidth: CGFloat = 7.0
            let labelFont = Font.regular(10.0)

            let boardItems: [AnyComponentWithIdentity<Empty>] = (0..<bandCount).map { index in
                return AnyComponentWithIdentity(id: index, component: AnyComponent(EqualizerBandComponent(
                    frequencyLabel: StudioEQPreset.centerFrequencies[index] >= 1000
                        ? "\(Int(StudioEQPreset.centerFrequencies[index] / 1000))k"
                        : "\(Int(StudioEQPreset.centerFrequencies[index]))",
                    gain: component.gains[index],
                    maxGain: StudioEqualizer.maxGain,
                    foregroundColor: theme.list.itemAccentColor,
                    trackColor: theme.list.itemSecondaryTextColor,
                    labelColor: theme.list.itemSecondaryTextColor,
                    labelFont: labelFont,
                    gesture: .init(
                        didMove: { [weak self] fraction in
                            self?.component?.setGain(index, (fraction * 2.0 - 1.0) * StudioEqualizer.maxGain)
                        },
                        didEnd: { [weak self] in
                            self?.draggedBand = nil
                            state.updated(transition: .spring(duration: 0.25))
                        }
                    )
                )))
            }

            let boardSize = self.board.update(
                transition: transition,
                component: AnyComponent(EqualizerBoardComponent(bands: boardItems)),
                environment: {},
                containerSize: CGSize(width: contentWidth, height: boardHeight)
            )
            if let boardView = self.board.view {
                if boardView.superview == nil {
                    self.addSubview(boardView)
                }
                transition.setFrame(view: boardView, frame: CGRect(origin: CGPoint(x: sideInset, y: contentHeight), size: CGSize(width: contentWidth, height: boardHeight)))
            }
            contentHeight += boardHeight

            contentHeight += 10.0
            let footer = AnyComponent(MultilineTextComponent(
                text: .plain(NSAttributedString(string: strings.StudioPlayer_EQ_Footer, font: Font.regular(12.0), textColor: theme.list.freeTextColor)),
                maximumNumberOfLines: 2
            ))
            let _ = footer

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

/// One vertical band: track, fill from the 0 dB line, drag to change the gain.
private final class EqualizerBandComponent: Component {
    let frequencyLabel: String
    let gain: Float
    let maxGain: Float
    let foregroundColor: UIColor
    let trackColor: UIColor
    let labelColor: UIColor
    let labelFont: UIFont
    let gesture: EqualizerBoardComponent.Gesture

    init(frequencyLabel: String, gain: Float, maxGain: Float, foregroundColor: UIColor, trackColor: UIColor, labelColor: UIColor, labelFont: UIFont, gesture: EqualizerBoardComponent.Gesture) {
        self.frequencyLabel = frequencyLabel
        self.gain = gain
        self.maxGain = maxGain
        self.foregroundColor = foregroundColor
        self.trackColor = trackColor
        self.labelColor = labelColor
        self.labelFont = labelFont
        self.gesture = gesture
    }

    static func == (lhs: EqualizerBandComponent, rhs: EqualizerBandComponent) -> Bool {
        return lhs.frequencyLabel == rhs.frequencyLabel && lhs.gain == rhs.gain
            && lhs.foregroundColor == rhs.foregroundColor && lhs.trackColor == rhs.trackColor
    }

    final class View: UIView {
        private let trackView = UIView()
        private let fillView = UIView()
        private let thumbView = UIView()
        private let labelNode = ImmediateTextNode()
        private var component: EqualizerBandComponent?
        private var gestureArea: CGRect?

        override init(frame: CGRect) {
            super.init(frame: frame)

            self.trackView.layer.cornerRadius = 3.5
            self.fillView.layer.cornerRadius = 3.5
            self.thumbView.layer.cornerRadius = 7.0
            self.labelNode.displaysAsynchronously = false

            for view in [self.trackView, self.fillView, self.thumbView] {
                self.addSubview(view)
            }
            self.addSubview(self.labelNode.view)
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: EqualizerBandComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
            self.component = component

            self.trackView.backgroundColor = component.trackColor
            self.fillView.backgroundColor = component.foregroundColor
            self.thumbView.backgroundColor = .white
            self.thumbView.layer.borderColor = component.foregroundColor.cgColor
            self.thumbView.layer.borderWidth = 2.0

            self.labelNode.attributedText = NSAttributedString(string: component.frequencyLabel, font: component.labelFont, textColor: component.labelColor)

            let barX = (availableSize.width - 7.0) / 2.0
            transition.setFrame(view: self.trackView, frame: CGRect(x: barX, y: 0.0, width: 7.0, height: availableSize.height))
            self.labelNode.view.frame = CGRect(x: 0.0, y: availableSize.height + 6.0, width: availableSize.width, height: 14.0)

            // gain in [-1, 1] maps to [bottom, top], 0 dB sits at the middle
            let fraction = CGFloat(component.gain / component.maxGain)
            let mid = availableSize.height / 2.0
            let thumbY = mid - fraction * mid
            let fillFrame: CGRect
            if fraction >= 0 {
                fillFrame = CGRect(x: barX, y: thumbY, width: 7.0, height: mid - thumbY)
            } else {
                fillFrame = CGRect(x: barX, y: mid, width: 7.0, height: thumbY - mid)
            }
            transition.setFrame(view: self.fillView, frame: fillFrame)
            transition.setFrame(view: self.thumbView, frame: CGRect(x: barX + 3.5 - 7.0, y: thumbY - 7.0, width: 14.0, height: 14.0))

            let dragArea = CGRect(x: 0.0, y: 0.0, width: availableSize.width, height: availableSize.height)
            if self.gestureArea != dragArea {
                self.gestureArea = dragArea
                self.addGestureRecognizer(PanGestureRecognizer(target: self, action: #selector(self.panGesture(_:))))
            }
            return CGSize(width: availableSize.width, height: availableSize.height + 22.0)
        }

        @objc private func panGesture(_ recognizer: UIPanGestureRecognizer) {
            guard let component = self.component, let superview = self.superview else {
                return
            }
            let location = recognizer.location(in: superview)
            let ownFrame = self.convert(self.bounds, to: superview)
            let fraction = 1.0 - clampCoreGraphicsValue((location.y - ownFrame.minY) / ownFrame.height)
            switch recognizer.state {
            case .changed:
                component.gesture.didMove(fraction)
            case .ended, .cancelled:
                component.gesture.didEnd()
            default:
                break
            }
        }
    }

    func makeView() -> View {
        return View(frame: CGRect())
    }

    func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self, availableSize: availableSize, state: state, environment: environment, transition: transition)
    }
}

private final class EqualizerBoardComponent: Component {
    struct Gesture {
        let didMove: (CGFloat) -> Void
        let didEnd: () -> Void
    }

    let bands: [AnyComponentWithIdentity<Empty>]

    init(bands: [AnyComponentWithIdentity<Empty>]) {
        self.bands = bands
    }

    static func == (lhs: EqualizerBoardComponent, rhs: EqualizerBoardComponent) -> Bool {
        return lhs.bands.count == rhs.bands.count
    }

    final class View: UIView {
        private let row = ComponentView<Empty>()
        private var component: EqualizerBoardComponent?

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        override init(frame: CGRect) {
            super.init(frame: frame)
        }

        func update(component: EqualizerBoardComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
            self.component = component
            let size = self.row.update(
                transition: transition,
                component: AnyComponent(HStackComponent(items: component.bands, spacing: 0.0)),
                environment: {},
                containerSize: availableSize
            )
            if let rowView = self.row.view {
                if rowView.superview == nil {
                    self.addSubview(rowView)
                }
                transition.setFrame(view: rowView, frame: CGRect(origin: CGPoint(), size: size))
            }
            return size
        }
    }

    func makeView() -> View {
        return View(frame: CGRect())
    }

    func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self, availableSize: availableSize, state: state, environment: environment, transition: transition)
    }
}

// MARK: - Lyrics sheet

private final class StudioLyricsContentComponent: Component {
    typealias EnvironmentType = ViewControllerComponentContainer.Environment

    let title: String
    let performer: String
    let lyrics: SyncedLyrics?
    let timestamp: Double
    let seek: (Double) -> Void

    init(title: String, performer: String, lyrics: SyncedLyrics?, timestamp: Double, seek: @escaping (Double) -> Void) {
        self.title = title
        self.performer = performer
        self.lyrics = lyrics
        self.timestamp = timestamp
        self.seek = seek
    }

    static func == (lhs: StudioLyricsContentComponent, rhs: StudioLyricsContentComponent) -> Bool {
        return lhs.timestamp == rhs.timestamp && lhs.lyrics == rhs.lyrics && lhs.title == rhs.title
    }

    final class View: UIView {
        private let header = ComponentView<Empty>()
        private let lyrics = ComponentView<Empty>()
        private var component: StudioLyricsContentComponent?

        override init(frame: CGRect) {
            super.init(frame: frame)
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: StudioLyricsContentComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<EnvironmentType>, transition: ComponentTransition) -> CGSize {
            self.component = component

            let environment = environment[EnvironmentType.self].value
            let theme = environment.theme

            let sideInset: CGFloat = 16.0
            let contentWidth = availableSize.width - sideInset * 2.0
            var contentHeight: CGFloat = 82.0

            let headerSize = self.header.update(
                transition: transition,
                component: AnyComponent(MultilineTextComponent(
                    text: .plain(NSAttributedString(string: component.title + " — " + component.performer, font: Font.semibold(17.0), textColor: theme.list.itemPrimaryTextColor)),
                    maximumNumberOfLines: 1
                )),
                environment: {},
                containerSize: CGSize(width: contentWidth, height: 100.0)
            )
            if let headerView = self.header.view {
                if headerView.superview == nil {
                    self.addSubview(headerView)
                }
                transition.setFrame(view: headerView, frame: CGRect(origin: CGPoint(x: sideInset, y: contentHeight), size: headerSize))
            }
            contentHeight += headerSize.height + 16.0

            let lyricsSize = self.lyrics.update(
                transition: transition,
                component: AnyComponent(KaraokeTextComponent(lyrics: component.lyrics, timestamp: component.timestamp, seek: { [weak self] time in
                    self?.component?.seek(time)
                })),
                environment: {},
                containerSize: CGSize(width: contentWidth, height: 10000.0)
            )
            if let lyricsView = self.lyrics.view {
                if lyricsView.superview == nil {
                    self.addSubview(lyricsView)
                }
                transition.setFrame(view: lyricsView, frame: CGRect(origin: CGPoint(x: sideInset, y: contentHeight), size: lyricsSize))
            }
            contentHeight += min(lyricsSize.height, 420.0)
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

/// Word-level karaoke text. The active line renders at full emphasis, past lines
/// dim, and the word being sung carries the accent color — the same behaviour as
/// the concept demo (Demo/demo.js renders the identical model).
private final class KaraokeTextComponent: Component {
    let lyrics: SyncedLyrics?
    let timestamp: Double
    let seek: (Double) -> Void

    init(lyrics: SyncedLyrics?, timestamp: Double, seek: @escaping (Double) -> Void) {
        self.lyrics = lyrics
        self.timestamp = timestamp
        self.seek = seek
    }

    static func == (lhs: KaraokeTextComponent, rhs: KaraokeTextComponent) -> Bool {
        return lhs.timestamp == rhs.timestamp && lhs.lyrics == rhs.lyrics
    }

    final class View: UIView {
        private let textNode = ImmediateTextNode()
        private var component: KaraokeTextComponent?

        override init(frame: CGRect) {
            super.init(frame: frame)
            self.textNode.displaysAsynchronously = false
            self.textNode.maximumNumberOfLines = 0
            self.addSubview(self.textNode.view)

            self.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.tapGesture(_:))))
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: KaraokeTextComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
            self.component = component

            let theme = environment[ViewControllerComponentContainer.Environment.self].value.theme
            let accent = theme.list.itemAccentColor

            let result = NSMutableAttributedString()
            if let lyrics = component.lyrics {
                let activeIndex = lyrics.lineIndex(at: component.timestamp)
                for (index, line) in lyrics.lines.enumerated() {
                    let isActive = index == activeIndex
                    let isPast = activeIndex != nil && index < activeIndex!
                    let color = isActive ? theme.list.itemPrimaryTextColor : (isPast ? theme.list.itemSecondaryTextColor.withAlphaComponent(0.55) : theme.list.itemSecondaryTextColor)
                    let wordIndex = isActive ? line.wordIndex(at: component.timestamp) : nil
                    for (wIndex, word) in line.words.enumerated() {
                        let text = wIndex < line.words.count - 1 ? word.text + " " : word.text
                        let font: UIFont = isActive ? Font.semibold(18.0) : Font.semibold(16.0)
                        let wordColor: UIColor = (wordIndex != nil && wIndex <= wordIndex!) ? accent : color
                        result.append(NSAttributedString(string: text, font: font, textColor: wordColor))
                    }
                    result.append(NSAttributedString(string: "\n", font: Font.semibold(16.0), textColor: color))
                }
            } else {
                // no lyrics for this track: the sheet says so instead of guessing
                result.append(NSAttributedString(string: "No synced lyrics for this track", font: Font.regular(15.0), textColor: theme.list.itemSecondaryTextColor))
            }
            self.textNode.attributedText = result
            let size = self.textNode.updateLayout(CGSize(width: availableSize.width, height: 10000.0))
            self.textNode.view.frame = CGRect(origin: CGPoint(), size: size)

            self.component = component
            return size
        }

        @objc private func tapGesture(_ recognizer: UITapGestureRecognizer) {
            guard let component = self.component, let lyrics = component.lyrics else {
                return
            }
            let location = recognizer.location(in: self.textNode.view)
            // a tap on a line seeks to its start — the interaction the demo shows
            let fraction = location.y / max(1.0, self.textNode.view.bounds.height)
            let index = min(lyrics.lines.count - 1, max(0, Int(fraction * CGFloat(lyrics.lines.count))))
            component.seek(lyrics.lines[index].start)
        }
    }

    func makeView() -> View {
        return View(frame: CGRect())
    }

    func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self, availableSize: availableSize, state: state, environment: environment, transition: transition)
    }
}

private func clampCoreGraphicsValue(_ value: CGFloat) -> CGFloat {
    return min(1.0, max(0.0, value))
}
