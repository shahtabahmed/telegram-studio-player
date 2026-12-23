import Foundation

// Studio Player — subtitle discovery and cue rendering.
//
// Three sources, in priority order (see README "Subtitles"):
//  1. subtitle streams embedded in the container (MKV/WebM: SubRip / WebVTT / ASS-to-text),
//     surfaced by FFMpegMediaFrameSourceContext once subtitle streams are enumerated;
//  2. a .srt / .vtt document sent in the same album as the video — clients already
//     group media by `grouped_id`, so pairing is pure client-side logic (TelegramCore side);
//  3. auto-generated captions from the existing transcription pipeline
//     (`_internal_transcribeAudioFile`, Premium-gated), produced off-player.
//
// The player only ever sees ready `SubtitleTrack` values; discovery happens before
// playback starts and tracks are handed over together with the audio-stream table.

public struct SubtitleCue: Equatable {
    public let start: Double
    public let end: Double
    public let text: String

    public init(start: Double, end: Double, text: String) {
        self.start = start
        self.end = end
        self.text = text
    }
}

public final class SubtitleTrack: Equatable {
    public enum Kind: Equatable {
        case embedded(streamIndex: Int32, codec: String)
        case sidecar(fileName: String, stableId: Int64)
        case generated(source: GeneratedSource)
    }

    public enum GeneratedSource: Equatable {
        case transcription        // messages.transcribeAudioFile, Premium
        case translation(String)  // transcription of another language track
    }

    public let languageCode: String    // BCP-47, best effort ("en", "de", "und")
    public let displayName: String
    public let kind: Kind
    public let cues: [SubtitleCue]

    public init(languageCode: String, displayName: String, kind: Kind, cues: [SubtitleCue]) {
        self.languageCode = languageCode
        self.displayName = displayName
        self.kind = kind
        self.cues = cues
    }

    public static func == (lhs: SubtitleTrack, rhs: SubtitleTrack) -> Bool {
        return lhs.languageCode == rhs.languageCode && lhs.kind == rhs.kind && lhs.cues.count == rhs.cues.count
    }

    public func cue(at timestamp: Double) -> SubtitleCue? {
        // Cue tables are sorted and non-overlapping once normalized (see parse below);
        // a binary search keeps per-frame lookup O(log n) on long videos.
        var lo = 0, hi = cues.count - 1
        while lo <= hi {
            let mid = (lo + hi) / 2
            let cue = cues[mid]
            if timestamp < cue.start {
                hi = mid - 1
            } else if timestamp >= cue.end {
                lo = mid + 1
            } else {
                return cue
            }
        }
        return nil
    }
}

// MARK: - Parsing

public enum StudioSubtitles {
    // SRT: "00:01:23,450 --> 00:01:26,800" (+ WebVTT's "HH:MM:SS.mmm" variant)
    public static func parseSubRip(_ source: String) -> [SubtitleCue] {
        var cues: [SubtitleCue] = []
        var pendingText: [String] = []
        var pendingRange: (Double, Double)?

        func flush() {
            if let range = pendingRange, !pendingText.isEmpty {
                let text = pendingText.joined(separator: "\n")
                    .replacingOccurrences(of: "<[^>]+>", with: "", options: .regularExpression)
                    .trimmingCharacters(in: .whitespacesAndNewlines)
                if !text.isEmpty {
                    cues.append(SubtitleCue(start: range.0, end: range.1, text: text))
                }
            }
            pendingText = []
            pendingRange = nil
        }

        for rawLine in source.replacingOccurrences(of: "\r\n", with: "\n").split(separator: "\n", omittingEmptySubsequences: false) {
            let line = String(rawLine)
            if let range = parseCueRange(line) {
                flush()
                pendingRange = range
            } else if line.isEmpty {
                flush()
            } else if pendingRange != nil {
                pendingText.append(line)
            }
            // anything else (sequence numbers, WEBVTT header, NOTE blocks) is skipped
        }
        flush()
        return normalize(cues)
    }

    private static func parseCueRange(_ line: String) -> (Double, Double)? {
        let parts = line.components(separatedBy: "-->")
        guard parts.count == 2 else { return nil }
        guard let start = parseTimestamp(parts[0]), let end = parseTimestamp(parts[1]) else { return nil }
        return (start, end)
    }

    private static func parseTimestamp(_ raw: String) -> Double? {
        let normalized = raw.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
        let comps = normalized.split(separator: ":").map(String.init)
        guard comps.count == 2 || comps.count == 3 else { return nil }
        var seconds = 0.0
        for comp in comps {
            guard let value = Double(comp) else { return nil }
            seconds = seconds * 60.0 + value
        }
        return seconds
    }

    // Sort, drop zero-length cues and clip overlaps: a cue starting before the previous
    // one ends is clipped to it, which is what players do with sloppy authoring.
    private static func normalize(_ cues: [SubtitleCue]) -> [SubtitleCue] {
        let sorted = cues
            .filter { $0.end > $0.start }
            .sorted { lhs, rhs in lhs.start == rhs.start ? lhs.end < rhs.end : lhs.start < rhs.start }
        var result: [SubtitleCue] = []
        for cue in sorted {
            if let last = result.last, cue.start < last.end {
                let clipped = SubtitleCue(start: last.end, end: max(cue.end, last.end), text: cue.text)
                if clipped.end > clipped.start {
                    result.append(clipped)
                }
            } else {
                result.append(cue)
            }
        }
        return result
    }

    // MARK: Language display

    public static func displayName(languageTag: String?, fallbackIndex: Int) -> String {
        guard let languageTag = languageTag, !languageTag.isEmpty, languageTag != "und" else {
            return "Track \(fallbackIndex + 1)"
        }
        let components = Locale.identifier(fromComponents: ["language": languageTag])
        if let code = components?.language?.languageCode?.identifier,
           let name = (Locale.current as NSLocale).displayName(forKey: .languageCode, value: code), !name.isEmpty {
            return name
        }
        return languageTag.uppercased()
    }
}
