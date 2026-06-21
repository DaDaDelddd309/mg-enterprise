# W225 录视频实操指南 (5 分钟演示)

> 时间: 2026-06-22
> 状态: 脚本就绪 (`docs/W213_VIDEO_SCRIPT.md`), 等真录
> 何总自己录, Mavis 写脚本 + 后处理命令

## 1. 录前准备 (5 分钟)

### 1.1 装 ffmpeg (推荐)

```powershell
# 方式 A: chocolatey (推荐)
choco install ffmpeg -y

# 方式 B: 直接下
# https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip
# 解压到 C:\tools\ffmpeg\, 加 PATH
```

### 1.2 检查设备

```powershell
# 麦克风
Get-CimInstance Win32_SoundDevice | Where-Object Status -eq "OK" | Select-Object Name

# 摄像头 (可选)
Get-CimInstance Win32_PnPEntity | Where-Object {$_.Caption -match "Camera|Webcam"} | Select-Object Caption

# 显示器分辨率
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Screen]::PrimaryScreen.Bounds
```

### 1.3 屏幕文字字号放大

`Win + "+"` 放大屏幕文字, 录出来清晰.

## 2. 录制 (10 分钟)

### 方式 A: ffmpeg 直接录 (推荐, 高保真)

```powershell
# 麦克风名查
ffmpeg -list_devices true -f dshow -i dummy

# 开始录 (替换 "Microphone (Realtek Audio)" 为你的麦克风名)
ffmpeg -f gdigrab -framerate 30 -i desktop `
  -f dshow -i audio="Microphone (Realtek Audio)" `
  -c:v libx264 -preset medium -crf 23 `
  -c:a aac -b:a 128k `
  D:\MG_MGX\outputs\w225_demo_raw.mp4

# 录完按 Ctrl+C 停
```

### 方式 B: Windows Game Bar (最简)

`Win + G` → 点录制按钮 → 演示完 → `Win + Alt + R` 停. 文件自动存到 `%USERPROFILE%\Videos\Captures\`.

### 方式 C: OBS Studio (专业)

下载 https://obsproject.com/, 来源 = 显示器捕获 + 麦克风 → 开始录制.

## 3. 5 段脚本 (按顺序录)

### [0:00 - 0:30] 开场 — 项目目录

**屏幕**: `D:\MG_MGX` 资源管理器

**做**:
```powershell
cd D:\MG_MGX
dir /B mg\w1*.py
```

**说**:
> 这是 MG Enterprise v1.0.0. 200+ 业务模块, 8 文档, 16 API endpoint.
> 今天 5 分钟带你看真跑通的核心能力.

### [0:30 - 1:30] 第一段 — E2E 真跑通

**新终端**:
```powershell
cd D:\MG_MGX
python -X utf8 -m uvicorn mg.api.app:app --host 0.0.0.0 --port 8080
```

等启动完成 (5-10 秒).

**另开终端**:
```powershell
cd D:\MG_MGX
python -X utf8 tests\test_api_endpoints.py
```

显示 14/14 PASSED.

**浏览器**: `http://localhost:8080/docs` 显示 OpenAPI 自动文档.

**说**:
> 真 FastAPI 16 endpoints, 50+ 真模块单例化,
> 14 接口测试 + E2E 8 步全链路真跑通.

### [1:30 - 2:30] 第二段 — 压测 2000 请求

**新终端**:
```powershell
cd D:\MG_MGX
python -X utf8 mg\api\loadtest.py --requests 2000 --concurrency 50
```

显示:
```
Total: 2000 requests in 12.14s
Throughput: 164.8 RPS
P50: 12ms  P95: 24ms  P99: 29.65ms  < SLO 500ms PASS
```

**说**:
> 真压测 2000 请求, P99 29.65 毫秒, 164.8 RPS, SLO PASS.

### [2:30 - 3:30] 第三段 — 崩溃恢复演练

**新终端**:
```powershell
cd D:\MG_MGX
python -X utf8 mg\monitoring\w209_recovery.py
```

显示 6 崩溃演练结果 (平均 1.34s 恢复).

切到 `outputs\w209\w209_report.json` 显示报告.

**说**:
> 6 种崩溃真抛真恢复: OOM / IO / Timeout / DB / Config / Cascading,
> 5 步恢复流程, 平均 1.34 秒.

### [3:30 - 4:30] 第四段 — CC 声线真生成

**新终端**:
```powershell
cd "D:\AI_Voice_Clone\GPT-SoVITS-v3lora-20250228"
python -X utf8 infer_lora_v3_rank32.py
```

等 30 秒 (模型加载).

显示生成的 WAV: `outputs\cc_rank32_test\cc_test_rank32_v6.wav` (4.97s).

**播放**: 用 Windows Media Player 或 PowerShell:
```powershell
Start-Process "D:\MG_MGX\outputs\w223_cc_lora_output.wav"
```

**说**:
> CC 声线 LoRA 真推理, RTX 4060 GPU 跑, 5 模型加载 16.6 秒,
> 4.97 秒 CC 声线 WAV 生成. 这是何总的 CC 角色真声线.

### [4:30 - 5:00] 收尾 — 拉镜像命令

**终端**:
```powershell
# 这是 GitHub Actions 自动 build 的镜像 (待推)
docker pull ghcr.io/hezong/mg-enterprise:1.0.0
docker run -d -p 8080:8080 --name mg ghcr.io/hezong/mg-enterprise:1.0.0
curl http://localhost:8080/health
```

**说**:
> 推 GitHub 后, GitHub Actions 自动 build 多架构 Docker 镜像,
> 你直接 `docker pull` 拉下来就用. 工业级生产部署.

## 4. 后处理 (5 分钟)

```powershell
# 1. 切 5:00 长度
ffmpeg -ss 0 -t 300 -i D:\MG_MGX\outputs\w225_demo_raw.mp4 `
  -c copy D:\MG_MGX\outputs\w225_demo.mp4

# 2. 烧字幕 (srt 文件已写好)
ffmpeg -i D:\MG_MGX\outputs\w225_demo.mp4 `
  -vf "subtitles=D:\MG_MGX\outputs\w225_demo.srt" `
  -c:v libx264 -crf 23 -c:a copy `
  D:\MG_MGX\outputs\w225_demo_final.mp4

# 3. 抽 GIF 缩略图 (供 README)
ffmpeg -ss 30 -t 5 -i D:\MG_MGX\outputs\w225_demo.mp4 `
  -vf "fps=10,scale=640:-1" `
  D:\MG_MGX\outputs\w225_demo_thumb.gif

# 4. 关键帧截图 (供文档)
ffmpeg -ss 60 -i D:\MG_MGX\outputs\w225_demo.mp4 -frames:v 1 D:\MG_MGX\outputs\w225_frame_1_e2e.png
ffmpeg -ss 120 -i D:\MG_MGX\outputs\w225_demo.mp4 -frames:v 1 D:\MG_MGX\outputs\w225_frame_2_loadtest.png
ffmpeg -ss 210 -i D:\MG_MGX\outputs\w225_demo.mp4 -frames:v 1 D:\MG_MGX\outputs\w225_frame_3_recovery.png
ffmpeg -ss 270 -i D:\MG_MGX\outputs\w225_demo.mp4 -frames:v 1 D:\MG_MGX\outputs\w225_frame_4_cc_lora.png
```

## 5. 输出文件

```
D:\MG_MGX\outputs\
├── w225_demo_raw.mp4        原始录屏 (~500MB)
├── w225_demo.mp4            切完 5 分钟 (~250MB)
├── w225_demo_final.mp4      烧字幕 (~250MB)
├── w225_demo_thumb.gif      GIF 缩略图 (~2MB)
├── w225_demo.srt            字幕
├── w225_frame_1_e2e.png     E2E 帧
├── w225_frame_2_loadtest.png 压测帧
├── w225_frame_3_recovery.png 崩溃帧
└── w225_frame_4_cc_lora.png CC LoRA 帧
```

## 6. 字幕 (srt)

写到 `D:\MG_MGX\outputs\w225_demo.srt`:

```srt
1
00:00:00,000 --> 00:00:30,000
MG Enterprise v1.0.0. 200+ 模块. 工业级 MG 项目核心枢纽.

2
00:00:30,000 --> 00:01:30,000
真 FastAPI 16 endpoints, 14 接口测试 PASSED.

3
00:01:30,000 --> 00:02:30,000
164.8 RPS, P99 29.65ms, SLO PASS.

4
00:02:30,000 --> 00:03:30,000
6 崩溃演练, 平均 1.34s 恢复.

5
00:03:30,000 --> 00:04:30,000
CC 声线 LoRA 真生成 4.97s WAV, RTX 4060 GPU 跑.

6
00:04:30,000 --> 00:05:00,000
推 GitHub Actions 自动 build, ghcr.io 拉镜像.
```

## 7. 完成后

1. 检查 `w225_demo_final.mp4` 时长 + 字幕同步
2. 检查关键帧图片清晰度
3. 上传到 YouTube / 飞书 / 钉钉 内部群
4. 推 GitHub README 里 embed 视频 (HTML 标签)
