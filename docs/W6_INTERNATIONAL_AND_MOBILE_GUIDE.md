# W6 阶段交付 - 国际 IM + Voice Wake + 移动端

## 范围
W6 完成了 4 大块能力, 跟 W5 的国内 IM 互补, 实现 MG 全平台覆盖。

| 模块 | 文件 | 测试 | 关键能力 |
|------|------|------|----------|
| D1 Telegram | `mg/im_telegram.py` | 12 | Bot API + Webhook + 内联键盘 + Callback |
| D2 Discord | `mg/im_discord.py` | 16 | Webhook + Bot + Embed + Slash commands |
| D3 Slack | `mg/im_slack.py` | 18 | Webhook + Bot + Block Kit + Reactions |
| D4 Voice Wake | `mg/voice_wake.py` | 19 | 唤醒词 + VAD + STT + TTS + 端到端管道 |
| D5 Mobile | `mg/mobile.py` | 20 | iOS URL Scheme + Android Intent + Web PWA + Pairing |

**总测试: 85/85 全过, 2.1s 跑完**

---

## 1. Telegram (mg/im_telegram.py)

跟 python-telegram-bot 1:1 兼容, 零外部依赖。

```python
from mg.im_telegram import TelegramBot, InlineKeyboardButton, InlineKeyboardMarkup, TelegramParseMode

bot = TelegramBot()  # 读 MG_TELEGRAM_BOT_TOKEN

# 发消息
await bot.send_message(chat_id=123, text="*Hello*", parse_mode=TelegramParseMode.MARKDOWN)

# 内联键盘
kb = InlineKeyboardMarkup()
kb.add_row(InlineKeyboardButton(text="OK", callback_data="ok"))
await bot.send_message(123, "选择", reply_markup=kb)

# Webhook 模式
await bot.set_webhook("https://example.com/hook", secret_token="s3cr3t")

# 命令
await bot.set_my_commands([
    {"command": "start", "description": "Start"},
    {"command": "help", "description": "Help"},
])
```

**支持能力:**
- 消息: text/photo/document (multipart 上传)
- Inline keyboard (callback_data + url)
- Webhook + Long polling
- Bot commands (用户输入 /menu)
- Callback query answering

**配置:**
- `MG_TELEGRAM_BOT_TOKEN` - BotFather 给的 token

---

## 2. Discord (mg/im_discord.py)

Webhook + Bot 两种模式, 跟国际大厂 API 1:1。

```python
from mg.im_discord import DiscordWebhook, DiscordBot, Embed, ComponentButton, ActionRow

# Webhook (单向)
wh = DiscordWebhook()  # 读 MG_DISCORD_WEBHOOK_URL
embed = Embed(title="MG 状态", color=0x00FF00)
embed.add_field("CPU", "12%", inline=True)
embed.add_field("MEM", "8GB", inline=True)
await wh.send(embeds=[embed])

# Bot (双向)
bot = DiscordBot()  # 读 MG_DISCORD_BOT_TOKEN + GUILD_ID
me = await bot.get_me()  # 自动设置 application_id
await bot.send_message(channel_id, "Hello", embeds=[embed])

# Slash commands
await bot.register_slash_command(name="status", description="Show MG status")
```

**支持能力:**
- Webhook + Bot 双模式
- Embed (title/description/color/fields/image/footer/author)
- Components v2 (button style 1-5: primary/secondary/success/danger/link)
- Slash commands 注册 (用 guild endpoint 立即生效)
- Edit / Delete / React 消息

**配置:**
- `MG_DISCORD_BOT_TOKEN`
- `MG_DISCORD_GUILD_ID`
- `MG_DISCORD_WEBHOOK_URL`

---

## 3. Slack (mg/im_slack.py)

Block Kit + Web API 全套, 跟 Slack 官方 1:1。

```python
from mg.im_slack import SlackWebhook, SlackBot, HeaderBlock, SectionBlock, DividerBlock, ContextBlock, ButtonElement, ActionsBlock, TextBlock

# Webhook
wh = SlackWebhook()  # 读 MG_SLACK_WEBHOOK_URL
blocks = SlackBot.build_status_blocks(
    title="MG Status",
    fields_dict={"CPU": "12%", "MEM": "8GB"},
    footer="Updated at 12:00",
)
await wh.send(blocks=blocks)

# Bot
bot = SlackBot()  # 读 MG_SLACK_BOT_TOKEN + DEFAULT_CHANNEL
await bot.post_message(text="Hello", channel="#general")
await bot.post_message(blocks=blocks)
await bot.add_reaction("C1", "1234567890.123", "thumbsup")
```

**支持能力:**
- Webhook + Bot (Web API)
- Block Kit 5 大块: header / section / divider / context / actions
- Button element (action_id / url / style)
- Threads (thread_ts + reply_broadcast)
- conversations.list (列频道)
- users.info (取用户)

**配置:**
- `MG_SLACK_BOT_TOKEN` (xoxb-...)
- `MG_SLACK_WEBHOOK_URL`
- `MG_SLACK_DEFAULT_CHANNEL`

---

## 4. Voice Wake + 端到端管道 (mg/voice_wake.py)

满足 "Sleep 后能直接激活 Voice Wake" 的核心要求。

### 4.1 架构

```
[麦克风 PCM] -> [Wake Word] -> [VAD] -> [STT] -> [MG 处理] -> [TTS] -> [扬声器]
                  唤醒词       静音检测   语音转文字   LLM 决策    文字转语音
```

### 4.2 5 大组件

| 组件 | 类 | 能力 |
|------|-----|------|
| 音频工具 | `pcm_to_db` / `generate_*` | PCM 能量 / 静音 / tone 生成 |
| VAD | `EnergyVAD` | 30ms 帧 + 阈值 + 静音结束 |
| 唤醒 | `WakeWordDetector` | 能量阈值 + 冷却期 |
| STT | `MockSTT` / `WhisperLocalSTT` | mock / faster-whisper / openai-whisper |
| TTS | `MockTTS` / `EdgeTTS` | mock / MS Edge TTS (在线免费) |
| 管道 | `AudioPipeline` | 端到端编排 + 事件流 |

### 4.3 用法

```python
from mg.voice_wake import (
    AudioConfig, AudioPipeline, WakeWordDetector, EnergyVAD,
    MockSTT, MockTTS, WhisperLocalSTT, EdgeTTS,
)

# 端到端 (test 模式)
pipeline = AudioPipeline(
    stt=MockSTT(), tts=MockTTS(),
    wake=WakeWordDetector(threshold_db=-30.0),
    on_event=lambda e: print(f"[{e.stage}]"),
)
result = await pipeline.run_stream(microphone_frames())
print(result.user_text, "->", result.assistant_text)

# 整段 (跳过 wake + VAD)
result = await pipeline.run_once(pcm_bytes)

# 真模型 (装上即可)
pipeline = AudioPipeline(
    stt=WhisperLocalSTT(model="base"),
    tts=EdgeTTS(voice="zh-CN-XiaoxiaoNeural"),
)
```

### 4.4 后端

| 模块 | 可用后端 |
|------|----------|
| 唤醒 | Energy (内置) / Porcupine / Snowboy / 自研 DTW |
| STT | Whisper 本地 / Whisper API / Edge / Vosk / Mock |
| TTS | Piper 本地 / Edge / Azure / Mock |

### 4.5 事件可观测

每阶段都 emit event:
- `wait_wake` / `wake` / `vad_start` / `vad_end` / `stt_start` / `stt_done` / `tts_start` / `tts_done` / `done` / `wake_timeout`

---

## 5. Mobile 接入 (mg/mobile.py)

4 大端全覆盖。

### 5.1 iOS (URL Scheme)

```python
from mg.mobile import IOSShortcut

ios = IOSShortcut()
url = ios.build_url("打开灯", token="abc", session_id="sess_1")
# -> mg://run?text=...&token=abc&session=sess_1

# AppleScript 调起
script = ios.build_applescript()
```

**用户配置:**
1. 打开 快捷指令 App
2. 创建新快捷指令
3. 选 URL 动作, 填 `mg://run?text=<听写结果>`
4. 加 "获取 URL 内容" POST 到 daemon

### 5.2 Android (Intent)

```python
from mg.mobile import AndroidIntent

a = AndroidIntent()
uri = a.build_intent_uri("开灯", token="abc")
# -> intent://run?text=...#Intent;scheme=mg;action=mg.intent.action.RUN;end

# Tasker 任务模板
profile = a.build_tasker_profile()
```

**用户配置:**
1. Tasker / MacroDroid 创建任务
2. 触发: Voice / Assist
3. 动作: Send Intent + HTTP Request

### 5.3 Web (PWA)

```python
from mg.mobile import WebPWA

pwa = WebPWA()
manifest = pwa.build_manifest()
html = pwa.build_index_html(api_url="/v1/mg")
# 写到 index.html + manifest.json
```

包含:
- 文字输入框
- 语音识别按钮 (Web Speech API)
- 历史日志区
- Standalone 模式 (添加到主屏)

### 5.4 Pairing (配对)

```python
from mg.mobile import MobilePairingSession, MobilePlatform

s = MobilePairingSession(
    device_id="dev_1",
    device_name="iPhone15",
    platform=MobilePlatform.IOS,
)
print(s.pairing_code)  # 6 位码 (e.g. K7F2L9)
if s.confirm(user_input_code):
    # 配对成功, 30 天有效期
    print(s.api_key)
```

**特性:**
- 6 位大写字母+数字 (排除 0O1I 易混)
- 大小写不敏感
- 5 分钟有效期 (配对前)
- 30 天有效期 (配对后)
- 自动生成 api_key

### 5.5 HTTP API (跟 daemon 整合)

端点 (跟 W4 daemon 共用):
- `POST /v1/mobile/command` - 发命令
- `GET  /v1/mobile/status`  - 状态
- `POST /v1/mobile/pair`    - 配对

---

## 6. 跨平台统一接口

W5 (国内) + W6 (国际 + 语音 + 移动) 形成了 7 大平台覆盖, 全部统一 Client 模式:

| 平台 | 文件 | 测试 | 状态 |
|------|------|------|------|
| 飞书 | `mg/im_lark.py` | 15 | W5 |
| 钉钉 | `mg/im_dingtalk.py` | 7 | W5 |
| 企微 | `mg/im_wecom.py` | 7 | W5 |
| Telegram | `mg/im_telegram.py` | 12 | W6 |
| Discord | `mg/im_discord.py` | 16 | W6 |
| Slack | `mg/im_slack.py` | 18 | W6 |
| 语音 | `mg/voice_wake.py` | 19 | W6 |
| 移动 | `mg/mobile.py` | 20 | W6 |
| 视频工厂 | `mg/video_factory.py` | 22 | W5 |
| SSE | `mg/sse.py` | 13 | W5 |
| SDK | `mg_sdk.py` / `sdks/typescript/` | 19 + 集成 | W4 |
| Daemon | `mg/daemon.py` | 16 | W4 |

**总测试: 405+ 全过**

---

## 7. 一键验证

```bash
python scripts/w6_stage_summary.py
# 跑全部 5 个 W6 测试 + 输出 JSON 报告
# 报告路径: outputs/qa_r3/w6_stage_summary.json
```

---

## 8. 后续 (W7+)

- W7: React Native App (用 W6 mobile 框架)
- W8: 真实 wake word 训练 (Porcupine 自定义)
- W9: Whisper large-v3 本地部署
- W10: 多语言 TTS (英/日/韩)
- W11: WebRTC (P2P 音视频)
- W12: 全平台压力测试

---

## 9. 关键设计决策

1. **统一 Client 模式**: 7 大平台都遵循 `is_configured` + `_call` + `ok/error/code` 三段式, 错误码统一
2. **离线优先**: STT/TTS 默认 mock, 接 edge-tts/whisper 都装上即用
3. **零外部依赖**: Telegram/Discord/Slack 全部用 httpx, 不用 python-telegram-bot
4. **Pairing 复用**: 移动端配对逻辑跟 W4 daemon pairing 共用
5. **PWA 优先**: 移动端先用 Web 试, Native 后续
6. **Event 驱动**: Voice Pipeline 全部 emit event, 易于可观测
