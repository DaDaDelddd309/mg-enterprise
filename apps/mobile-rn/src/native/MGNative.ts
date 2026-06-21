/**
 * TypeScript 桥接层 - 调用原生模块.
 *
 * iOS / Android 共用同名 API, RN 自动路由.
 */
import {NativeEventEmitter, NativeModules, Platform} from 'react-native';

interface MGNativeAPI {
  enableWakeWord(enabled: boolean): Promise<{ok: boolean; enabled: boolean}>;
  isWakeWordEnabled(): Promise<boolean>;
  startRecording(): Promise<{ok: boolean; error?: string}>;
  stopRecording(): Promise<{ok: boolean; error?: string}>;
  speak(text: string): Promise<{ok: boolean; text: string}>;
  haptic(type: 'light' | 'medium' | 'heavy' | 'success' | 'warning' | 'error'): Promise<{ok: boolean; type: string}>;
}

const Raw = (NativeModules as any).MGNative as MGNativeAPI | undefined;

class StubMGNative implements MGNativeAPI {
  async enableWakeWord(enabled: boolean): Promise<{ok: boolean; enabled: boolean}> {
    console.log(`[MGNative stub] enableWakeWord(${enabled}) on ${Platform.OS}`);
    return {ok: true, enabled};
  }
  async isWakeWordEnabled(): Promise<boolean> {
    return false;
  }
  async startRecording(): Promise<{ok: boolean; error?: string}> {
    return {ok: false, error: 'Native module not linked'};
  }
  async stopRecording(): Promise<{ok: boolean; error?: string}> {
    return {ok: false, error: 'Native module not linked'};
  }
  async speak(text: string): Promise<{ok: boolean; text: string}> {
    return {ok: true, text};
  }
  async haptic(_type: string): Promise<{ok: boolean; type: string}> {
    return {ok: true, type: _type};
  }
}

export const MGNative: MGNativeAPI = Raw || new StubMGNative();

// 事件订阅
export const MGNativeEvents = Raw
  ? new NativeEventEmitter(Raw as any)
  : null;

export const WakeWordEvents = {
  onWake(handler: () => void): () => void {
    if (!MGNativeEvents) return () => {};
    const sub = MGNativeEvents.addListener('onWake', handler);
    return () => sub.remove();
  },
  onAudioFrame(handler: (frame: {pcm_base64: string; ts_ms: number}) => void): () => void {
    if (!MGNativeEvents) return () => {};
    const sub = MGNativeEvents.addListener('onAudioFrame', handler);
    return () => sub.remove();
  },
  onRecordingState(handler: (state: {state: string}) => void): () => void {
    if (!MGNativeEvents) return () => {};
    const sub = MGNativeEvents.addListener('onRecordingState', handler);
    return () => sub.remove();
  },
};
