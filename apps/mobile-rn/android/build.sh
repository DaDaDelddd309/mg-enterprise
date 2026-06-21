# Android 构建 (Gradle)
# 需要 JDK 17 + Android SDK

# 1. 装依赖
npm install

# 2. Debug build
npx react-native run-android

# 3. Release APK (签名)
cd android
./gradlew assembleRelease
# 输出: app/build/outputs/apk/release/app-release.apk

# 4. Release AAB (Play Store)
./gradlew bundleRelease
# 输出: app/build/outputs/bundle/release/app-release.aab

# 5. 安装到设备
adb install app/build/outputs/apk/release/app-release.apk

# 6. 上传 Play Store
# 用 Play Console UI 或 fastlane supply
