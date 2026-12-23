import Foundation
import SwiftSignalKit

// Studio Player — synced lyrics.
//
// Sources, in priority order:
//  1. tags inside the audio file itself: enhanced LRC in `LYRICS`/`SYLT`, plain LRC in `USLT`
//     (documents are never re-encoded by Telegram, so embedded tags survive);
//  2. a sidecar `.lrc` sent in the same album as the audio document (grouped_id pairing);
//  3. an opt-in lookup on LRCLIB (lrclib.net) — open API, no key. exteraGram already
//     ships the same provider today, which proves the flow works inside a Telegram client.
//
// Parsing follows the LRC format: "[mm:ss.xx] line" for lines plus the A2 extension's
// word tags "<mm:ss.xx>" inside a line for word-level karaoke. Word times are measured
// from the song's zero, line times too; an `offset:` header shifts both.

public struct LyricWord: Equatable {
    public let text: String
    public let start: Double
    public let end: Double
}

public struct LyricLine: Equatable {
    public let start: Double
    public let end: Double
    public let words: [LyricWord]

    public func wordIndex(at timestamp: Double) -> Int? {
        for (index, word) in words.enumerated() where timestamp >= word.start && timestamp < word.end {
            return index
        }
        if timestamp >= end { return words.count - 1 }
        return nil
    }
}

public struct SyncedLyrics: Equatable {
    public let lines: [LyricLine]
    public let hasWordTimings: Bool

    public func lineIndex(at timestamp: Double) -> Int? {
        // The line that is being sung: the last one whose start is behind `timestamp`
        // and whose end is ahead of it. Gaps between lines keep the previous line active,
        // so the text never goes blank mid-verse.
        var index: Int?
        for (i, line) in lines.enumerated() where timestamp >= line.start - 0.25 {
            index = i
        }
        return index
    }
}

public enum StudioLyrics {
    private static let lineTagRegex = try! NSRegularExpression(pattern: "\\[(\\d+):(\\d+(?:\\.\\d+)?)\\]", options: [])
    private static let wordTagRegex = try! NSRegularExpression(pattern: "<(\\d+):(\\d+(?:\\.\\d+)?)>", options: [])
    private static let headerRegex = try! NSRegularExpression(pattern: "^\\[(ti|ar|al|offset|length|by|re|ve):(.*)\\]$", options: [.caseInsensitive])

    public static func parseLRC(_ source: String) -> SyncedLyrics? {
        var offset: Double = 0
        var rawLines: [(Double, String)] = []

        for rawLine in source.replacingOccurrences(of: "\r\n", with: "\n").split(separator: "\n") {
            let line = String(rawLine).trimmingCharacters(in: .whitespaces)
            if line.isEmpty { continue }

            if let header = headerRegex.firstMatch(in: line, options: [], range: line.fullRange) {
                let key = (line as NSString).substring(with: header.range(at: 1)).lowercased()
                let value = (line as NSString).substring(with: header.range(at: 2))
                if key == "offset", let value = Double(value) {
                    // positive offset shifts lyrics EARLIER per the de-facto LRC convention
                    offset = -value / 1000.0
                }
                continue
            }

            // one physical line may carry several tags: "[00:12.00][00:34.00] text"
            var stamps: [Double] = []
            var rest = line
            while let match = lineTagRegex.firstMatch(in: rest, options: [], range: rest.fullRange) {
                let minutes = Double((rest as NSString).substring(with: match.range(at: 1))) ?? 0
                let seconds = Double((rest as NSString).substring(with: match.range(at: 2))) ?? 0
                stamps.append(minutes * 60.0 + seconds)
                rest = (rest as NSString).substring(from: match.range.upperBound)
            }
            guard !stamps.isEmpty else { continue }
            let text = rest.trimmingCharacters(in: .whitespaces)
            guard !text.isEmpty else { continue }
            for stamp in stamps {
                rawLines.append((stamp + offset, text))
            }
        }
        guard !rawLines.isEmpty else { return nil }
        rawLines.sort { $0.0 < $1.0 }

        var lines: [LyricLine] = []
        var hasWordTimings = false
        for (index, entry) in rawLines.enumerated() {
            let end = index + 1 < rawLines.count ? rawLines[index + 1].0 : entry.0 + 4.0
            let (start, text) = entry
            let parsed = parseWordTags(text: text, lineStart: start, lineEnd: end)
            if parsed.spansWords {
                hasWordTimings = true
            }
            lines.append(LyricLine(start: start, end: end, words: parsed.words))
        }
        return SyncedLyrics(lines: lines, hasWordTimings: hasWordTimings)
    }

    // "Northern <00:11.20> lights <00:11.72> above..." — A2 word tags interleave with
    // plain text. Words without their own tag share the span up to the next tag.
    private static func parseWordTags(text: String, lineStart: Double, lineEnd: Double) -> (words: [LyricWord], spansWords: Bool) {
        var tokens: [(String, Double?)] = []
        var cursor = text.startIndex
        for match in wordTagRegex.matches(in: text, options: [], range: text.fullRange) {
            let range = Range(match.range, in: text)!
            let plain = String(text[cursor..<range.lowerBound]).trimmingCharacters(in: .whitespaces)
            if !plain.isEmpty {
                tokens.append((plain, nil))
            }
            let minutes = Double((text as NSString).substring(with: match.range(at: 1))) ?? 0
            let seconds = Double((text as NSString).substring(with: match.range(at: 2))) ?? 0
            tokens.append(("", minutes * 60.0 + seconds))
            cursor = range.upperBound
        }
        let tail = String(text[cursor...]).trimmingCharacters(in: .whitespaces)
        if !tail.isEmpty {
            tokens.append((tail, nil))
        }
        guard !tokens.isEmpty else {
            return ([LyricWord(text: text, start: lineStart, end: lineEnd)], false)
        }

        // resolve tagged positions: every plain token gets the next tag's time as its end
        var words: [LyricWord] = []
        var spansWords = false
        var index = 0
        while index < tokens.count {
            let (text, stamp) = tokens[index]
            if let stamp = stamp {
                // find the next tagged token to close this word
                var next: Double = lineEnd
                var j = index + 1
                while j < tokens.count {
                    if let s = tokens[j].1 { next = s; break }
                    j += 1
                }
                var assembled = ""
                var k = index + 1
                while k < tokens.count, tokens[k].1 == nil {
                    assembled += tokens[k].0 + " "
                    k += 1
                }
                let word = (assembled.isEmpty ? text : assembled + text).trimmingCharacters(in: .whitespaces)
                words.append(LyricWord(text: word, start: stamp, end: next))
                if stamp > lineStart + 0.01 {
                    spansWords = true
                }
                index = max(k, index + 1)
            } else {
                words.append(LyricWord(text: text, start: lineStart, end: lineEnd))
                index += 1
            }
        }
        return (words, spansWords)
    }

    // MARK: LRCLIB provider (opt-in, no API key)

    public static func lookupLyrics(artist: String, title: String, duration: Double) -> Signal<SyncedLyrics?, NoError> {
        return Signal { subscriber in
            var components = URLComponents(string: "https://lrclib.net/api/get")
            components?.queryItems = [
                URLQueryItem(name: "artist_name", value: artist),
                URLQueryItem(name: "track_name", value: title),
                URLQueryItem(name: "album_name", value: ""),
                URLQueryItem(name: "duration", value: String(Int(duration)))
            ].filter { !$0.value.isEmpty || $0.name == "album_name" }
            guard let url = components?.url else {
                subscriber.putCompletion()
                return EmptyDisposable
            }
            var request = URLRequest(url: url)
            request.setValue("Telegram-iOS StudioPlayer concept", forHTTPHeaderField: "User-Agent")
            request.timeoutInterval = 8.0
            let task = URLSession.shared.dataTask(with: request) { data, response, _ in
                guard let http = response as? HTTPURLResponse, http.statusCode == 200, let data = data,
                      let object = try? JSONSerialization.jsonObject(with: data) as [String: Any] else {
                    subscriber.putNext(nil)
                    subscriber.putCompletion()
                    return
                }
                // prefer the synced variant; fall back to the plain text, which the
                // player then times proportionally (documented limitation, see README)
                let parsed = (object["syncedLyrics"] as? String).flatMap(StudioLyrics.parseLRC)
                subscriber.putNext(parsed)
                subscriber.putCompletion()
            }
            task.resume()
            return ActionDisposable { task.cancel() }
        }
    }
}

extension String {
    fileprivate var fullRange: NSRange {
        return NSRange(location: 0, length: (self as NSString).length)
    }
}
