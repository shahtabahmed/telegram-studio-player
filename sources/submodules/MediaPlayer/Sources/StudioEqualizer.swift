import Foundation
import AudioToolbox

// Studio Player — Studio EQ.
//
// Telegram-iOS already plays all media through an AUGraph
// (AUConverter → AUiPodTimeOther → MultiChannelMixer → NBandEQ → RemoteIO,
// see MediaPlayerAudioRenderer.swift), and the NBandEQ unit in that graph is
// used only as a fixed loudness boost (`kAUNBandEQParam_GlobalGain` = +12 dB).
//
// Studio EQ parametrizes that existing node instead of adding one: the band count
// is raised before the unit initializes, then every band gets its filter type,
// frequency and gain through the band-indexed parameters (base ID + band index,
// per AudioUnitParameters.h). No new audio units, no re-routing, no extra latency.
//
// Band layout: 10 bands, 31 Hz … 16 kHz, ±12 dB. Shelf filters on the ends,
// parametric peaking in between — the standard graphic-EQ shape.

public struct StudioEQBand: Equatable {
    public let frequency: Float
    public let gain: Float           // dB, -12…+12
    public let filterType: UInt32    // kAUNBandEQFilterType value

    public init(frequency: Float, gain: Float, filterType: UInt32) {
        self.frequency = frequency
        self.gain = gain
        self.filterType = filterType
    }
}

public enum StudioEQPreset: String, CaseIterable, Equatable {
    case flat
    case bassBoost = "bass"
    case vocal
    case night
    case spatial

    public var title: String {
        switch self {
        case .flat: return "Flat"
        case .bassBoost: return "Bass Boost"
        case .vocal: return "Vocal"
        case .night: return "Night"
        case .spatial: return "Spatial"
        }
    }

    // Gains in dB for the 10 fixed center frequencies below.
    public var gains: [Float] {
        switch self {
        case .flat: return [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        case .bassBoost: return [8.5, 7.5, 5.5, 3.0, 1.0, 0, 0, 0, 0, 0]
        case .vocal: return [0, 0, 1.0, 2.5, 4.0, 4.5, 4.0, 2.5, 1.5, 0]
        case .night: return [0, 0, 0, 1.5, 3.0, 3.5, 3.0, 2.0, 1.0, 0]
        case .spatial: return [1.5, 1.0, 0, 0, 0, 0, 1.0, 2.0, 3.5, 5.0]
        }
    }

    public static let centerFrequencies: [Float] = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
}

// kAUNBandEQ parameter IDs (AudioUnitParameters.h): per-band parameters are the
// base ID plus the band index. There is no kAUNBandEQParam_BandGain constant.
private let kAUNBandEQParam_FilterTypeBase: AudioUnitParameterID = 2000
private let kAUNBandEQParam_FrequencyBase: AudioUnitParameterID = 3000
private let kAUNBandEQParam_GainBase: AudioUnitParameterID = 4000
private let kAUNBandEQParam_BandwidthBase: AudioUnitParameterID = 5000
private let kAUNBandEQProperty_NumberOfBands: AudioUnitPropertyID = 2200
private let kAUNBandEQFilterType_Parametric: UInt32 = 0
private let kAUNBandEQFilterType_LowShelf: UInt32 = 7
private let kAUNBandEQFilterType_HighShelf: UInt32 = 8

public enum StudioEqualizer {
    public static let maxGain: Float = 12.0

    public static func bands(for preset: StudioEQPreset) -> [StudioEQBand] {
        let gains = preset.gains
        return StudioEQPreset.centerFrequencies.enumerated().map { index, frequency in
            let type: UInt32
            if index == 0 {
                type = kAUNBandEQFilterType_LowShelf
            } else if index == gains.count - 1 {
                type = kAUNBandEQFilterType_HighShelf
            } else {
                type = kAUNBandEQFilterType_Parametric
            }
            return StudioEQBand(frequency: frequency, gain: gains[index], filterType: type)
        }
    }

    // Pushes a band table into an initialized NBandEQ unit. Per-band parameters
    // are settable at runtime; only the band COUNT must be configured before
    // initialization (handled at graph construction time, see the renderer patch).
    public static func apply(_ bands: [StudioEQBand], to equalizerUnit: AudioComponentInstance) {
        for (index, band) in bands.enumerated() {
            AudioUnitSetParameter(equalizerUnit, kAUNBandEQParam_FilterTypeBase + AudioUnitParameterID(index),
                                  kAudioUnitScope_Global, 0, Float(band.filterType), 0)
            AudioUnitSetParameter(equalizerUnit, kAUNBandEQParam_FrequencyBase + AudioUnitParameterID(index),
                                  kAudioUnitScope_Global, 0, band.frequency, 0)
            AudioUnitSetParameter(equalizerUnit, kAUNBandEQParam_GainBase + AudioUnitParameterID(index),
                                  kAudioUnitScope_Global, 0, band.gain, 0)
            AudioUnitSetParameter(equalizerUnit, kAUNBandEQParam_BandwidthBase + AudioUnitParameterID(index),
                                  kAudioUnitScope_Global, 0, 1.6, 0)
        }
    }

    // Band count must be set while the unit is uninitialized (AudioUnitProperties.h).
    // The graph builder calls this right after AUGraphAddNode, before AUGraphInitialize.
    public static func configureBandCount(_ count: UInt32, on equalizerNode: AUNode, in graph: AUGraph) -> Bool {
        var unit: AudioComponentInstance?
        guard AUGraphNodeInfo(graph, equalizerNode, nil, &unit) == noErr, let unit = unit else {
            return false
        }
        var maxBands: UInt32 = 0
        var size = UInt32(MemoryLayout<UInt32>.size)
        guard AudioUnitGetProperty(unit, kAUNBandEQProperty_NumberOfBands + 1 /* MaxNumberOfBands */,
                                   kAudioUnitScope_Global, 0, &maxBands, &size) == noErr, count <= maxBands else {
            return false
        }
        return AudioUnitSetProperty(unit, kAUNBandEQProperty_NumberOfBands, kAudioUnitScope_Global, 0,
                                    [count], UInt32(MemoryLayout<UInt32>.size)) == noErr
    }
}

// MARK: - Persistence (per output device, like the players remember rate)

public final class StudioEqualizerSettings {
    public static let shared = StudioEqualizerSettings()

    private let defaults: UserDefaults
    private let prefix = "studioPlayer.eq."

    public init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    private func key(forOutputPort port: String) -> String {
        return prefix + port.replacingOccurrences(of: " ", with: "_")
    }

    public func preset(forOutputPort port: String) -> StudioEQPreset {
        return StudioEQPreset(rawValue: defaults.string(forKey: key(forOutputPort: port)) ?? "") ?? .flat
    }

    public func setPreset(_ preset: StudioEQPreset, forOutputPort port: String) {
        defaults.set(preset.rawValue, forKey: key(forOutputPort: port))
    }

    // The renderer asks for the table whenever the output route changes
    // (speaker → headphones keeps its own curve), matching the per-device memory.
    public func currentBands(outputPort: String) -> [StudioEQBand] {
        return StudioEqualizer.bands(for: preset(forOutputPort: outputPort))
    }
}
