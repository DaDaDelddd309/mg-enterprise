# MG Mobile - React Native App

iOS + Android 端 React Native 应用, 跟 W6 移动端框架 + W4 daemon 整合。

## 状态

W7 D1-D5 完成 (骨架 + 4 大屏幕 + 原生模块占位 + Jest 测试)

## 屏幕

| 屏幕 | 文件 | 状态 |
|------|------|------|
| Pairing | `src/screens/PairingScreen.tsx` | D1 ✅ |
| Chat | `src/screens/ChatScreen.tsx` | D2 ✅ |
| Voice | `src/screens/VoiceScreen.tsx` | D3 ✅ |
| Status | `src/screens/StatusScreen.tsx` | D4 ✅ |
| Settings | `src/screens/SettingsScreen.tsx` | D4 ✅ |

## 原生模块

| 平台 | 文件 | 状态 |
|------|------|------|
| iOS Swift | `ios/MGNative.swift` | D5 占位 ✅ |
| iOS ObjC 桥接 | `ios/MGNative.m` | D5 ✅ |
| iOS 桥接头 | `ios/MG-Bridging-Header.h` | D5 ✅ |
| Android Kotlin | `android/app/src/main/java/com/mgmobile/MGNativeModule.kt` | D5 占位 ✅ |
| Android Package | `android/app/src/main/java/com/mgmobile/MGPackage.kt` | D5 ✅ |
| TS 桥接 | `src/native/MGNative.ts` | D5 ✅ |

## 架构

```
┌─────────────────────────────────────────────┐
│  React Native App (iOS + Android)          │
│  ┌─────────────────────────────────────┐   │
│  │ Navigation (Stack + Tabs)            │   │
│  │  ├─ Pairing                          │   │
│  │  ├─ Chat ──────┐                     │   │
│  │  ├─ Voice ─────┤── MGClient (TS)    │   │
│  │  ├─ Status ────┤   - HTTP /v1/mobile│   │
│  │  └─ Settings ──┘   - WebSocket stream│   │
│  └─────────────────┘                    │   │
│  ┌─────────────────────────────────────┐│   │
│  │ Native Module (MGNative)            ││   │
│  │  - Wake Word (Porcupine 占位)        ││   │
│  │  - Audio Recording                   ││   │
│  │  - TTS (系统)                        ││   │
│  │  - Haptic                            ││   │
│  └─────────────────────────────────────┘│   │
└─────────────────────────────────────────────┘
                  ↕ HTTP/WS
┌─────────────────────────────────────────────┐
│  MG Daemon (W4)                            │
│  - /v1/mobile/command                      │
│  - /v1/mobile/status                       │
│  - /v1/mobile/pair                         │
│  - WS /v1/mobile/stream                    │
└─────────────────────────────────────────────┘
```

## 装 + 跑

```bash
# 装依赖
npm install
cd ios && pod install && cd ..

# iOS
npx react-native run-ios

# Android
npx react-native run-android

# 测试
npm test
```

## 打包

```bash
# iOS
./ios/build.sh  # 出 IPA

# Android
./android/build.sh  # 出 APK + AAB
```

## 集成测试

```bash
npm test
# Jest + mock 原生模块
```
