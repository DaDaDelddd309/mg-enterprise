# iOS 构建 (Xcode 命令行)
# 用 fastlane 自动化 (推荐), 或下面手动

# 1. 装依赖
npm install
cd ios && pod install && cd ..

# 2. Debug build (模拟器)
npx react-native run-ios

# 3. Release build (真机/上传)
xcodebuild \
  -workspace ios/MG.xcworkspace \
  -scheme MG \
  -configuration Release \
  -archivePath build/MG.xcarchive \
  archive

# 4. 出 IPA
xcodebuild \
  -exportArchive \
  -archivePath build/MG.xcarchive \
  -exportPath build \
  -exportOptionsPlist ios/ExportOptions.plist

# 5. 上传 App Store / TestFlight
xcrun altool --upload-app --type ios --file build/MG.ipa --apiKey $API_KEY --apiIssuer $ISSUER
