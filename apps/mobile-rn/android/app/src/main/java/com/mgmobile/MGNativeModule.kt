// MG Android 原生模块 (Kotlin) - 唤醒词 + 音频录制
// 占位: 真实接入用 Porcupine + AudioRecord
package com.mgmobile

import android.content.Context
import com.facebook.react.bridge.*
import com.facebook.react.modules.core.DeviceEventManagerModule
import kotlin.concurrent.thread

class MGNativeModule(private val reactContext: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactContext) {

    private var isRecording = false
    private var wakeWordEnabled = false

    override fun getName(): String = "MGNative"

    // Wake Word
    @ReactMethod
    fun enableWakeWord(enabled: Boolean, promise: Promise) {
        wakeWordEnabled = enabled
        // TODO: PorcupineManager.start()
        promise.resolve(mapOf("ok" to true, "enabled" to enabled))
    }

    @ReactMethod
    fun isWakeWordEnabled(promise: Promise) {
        promise.resolve(wakeWordEnabled)
    }

    // Audio Recording
    @ReactMethod
    fun startRecording(promise: Promise) {
        if (isRecording) {
            promise.resolve(mapOf("ok" to false, "error" to "Already recording"))
            return
        }
        isRecording = true
        // TODO: AudioRecord + AudioSource.VOICE_RECOGNITION
        sendEvent("onRecordingState", mapOf("state" to "started"))
        promise.resolve(mapOf("ok" to true))
    }

    @ReactMethod
    fun stopRecording(promise: Promise) {
        if (!isRecording) {
            promise.resolve(mapOf("ok" to false, "error" to "Not recording"))
            return
        }
        isRecording = false
        sendEvent("onRecordingState", mapOf("state" to "stopped"))
        promise.resolve(mapOf("ok" to true))
    }

    // TTS
    @ReactMethod
    fun speak(text: String, promise: Promise) {
        // TODO: TextToSpeech
        promise.resolve(mapOf("ok" to true, "text" to text))
    }

    // Haptic
    @ReactMethod
    fun haptic(type: String, promise: Promise) {
        // TODO: Vibrator
        promise.resolve(mapOf("ok" to true, "type" to type))
    }

    private fun sendEvent(name: String, data: Map<String, Any>) {
        reactContext
            .getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java)
            .emit(name, data)
    }
}
