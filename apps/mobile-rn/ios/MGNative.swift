// MG iOS 原生模块 (Swift) - 唤醒词 + 音频录制
// 占位: 真实接入用 Porcupine + AudioEngine
import Foundation
import React

@objc(MGNative)
class MGNative: RCTEventEmitter {

    private var isRecording = false
    private var wakeWordEnabled = false

    override static func requiresMainQueueSetup() -> Bool {
        return false
    }

    override func supportedEvents() -> [String]! {
        return ["onWake", "onAudioFrame", "onRecordingState"]
    }

    // MARK: - Wake Word

    @objc(enableWakeWord:resolver:rejecter:)
    func enableWakeWord(_ enabled: Bool,
                        resolver: @escaping RCTPromiseResolveBlock,
                        rejecter: @escaping RCTPromiseRejectBlock) {
        wakeWordEnabled = enabled
        // TODO: PorcupineManager.start()
        resolver(["ok": true, "enabled": enabled])
    }

    @objc(isWakeWordEnabled:rejecter:)
    func isWakeWordEnabled(_ resolver: @escaping RCTPromiseResolveBlock,
                           rejecter: @escaping RCTPromiseRejectBlock) {
        resolver(wakeWordEnabled)
    }

    // MARK: - Audio Recording

    @objc(startRecording:rejecter:)
    func startRecording(_ resolver: @escaping RCTPromiseResolveBlock,
                        rejecter: @escaping RCTPromiseRejectBlock) {
        if isRecording {
            resolver(["ok": false, "error": "Already recording"])
            return
        }
        isRecording = true
        // TODO: AVAudioEngine + AVAudioInputNode.installTap
        sendEvent(withName: "onRecordingState", body: ["state": "started"])
        resolver(["ok": true])
    }

    @objc(stopRecording:rejecter:)
    func stopRecording(_ resolver: @escaping RCTPromiseResolveBlock,
                       rejecter: @escaping RCTPromiseRejectBlock) {
        if !isRecording {
            resolver(["ok": false, "error": "Not recording"])
            return
        }
        isRecording = false
        sendEvent(withName: "onRecordingState", body: ["state": "stopped"])
        resolver(["ok": true])
    }

    // MARK: - TTS

    @objc(speak:resolver:rejecter:)
    func speak(_ text: String,
               resolver: @escaping RCTPromiseResolveBlock,
               rejecter: @escaping RCTPromiseRejectBlock) {
        // TODO: AVSpeechSynthesizer
        resolver(["ok": true, "text": text])
    }

    // MARK: - Haptics

    @objc(haptic:resolver:rejecter:)
    func haptic(_ type: String,
                resolver: @escaping RCTPromiseResolveBlock,
                rejecter: @escaping RCTPromiseRejectBlock) {
        // TODO: UIImpactFeedbackGenerator
        resolver(["ok": true, "type": type])
    }
}
