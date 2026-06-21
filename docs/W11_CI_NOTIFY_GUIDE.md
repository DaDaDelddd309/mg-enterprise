# W11 阶段交付 - 多 CI 集成 + 通知路由

## 范围
W11 把 W10 的 CI 网关从本地脚本,**接入云端 CI (GitHub Actions / GitLab CI / Jenkins)** + **失败自动推 IM 通知** (5 大平台)。

| 模块 | 文件 | 关键能力 |
|------|------|----------|
| GitHub Actions | `.github/workflows/ci.yml` | PR 触发 + 报告上传 + 自动评论 |
| GitHub Actions | `.github/workflows/nightly-audit.yml` | 每天凌晨 3 点跑 + commit trend |
| GitLab CI | `.gitlab-ci.yml` | MR + schedule + 通知 stage |
| Jenkinsfile | `Jenkinsfile` | Docker agent + 失败通知 |
| Notify | `scripts/notify.py` | 5 大平台失败推送 (Slack/DingTalk/Lark/TG/Discord) |
| Notify 测试 | `tests/test_notify.py` | 15/15 全过 |

**总测试: 15/15 全过**

---

## 1. CI 平台支持

### GitHub Actions (`.github/workflows/ci.yml`)

- **触发**: push / pull_request / manual
- **并发取消**: 同分支多次 push 只跑最新
- **步骤**: checkout → setup-python → install → run ci_gate → upload artifact → PR comment
- **超时**: 15 min
- **PR 自动评论**: 表格 + emoji + top findings
- **环境变量**: 从 GitHub Secrets 读 IM webhook

### GitLab CI (`.gitlab-ci.yml`)

- **3 stages**: audit + notify
- **MR + main + develop** 触发
- **schedule** 触发 (cron)
- **artifacts** 保留 30 天
- **notify-failure stage** 自动调 notify.py

### Jenkinsfile

- **Docker agent** python:3.12-slim
- **pollSCM** 每 15 分钟 / cron 每天 3 点
- **artifacts** + **fingerprint** 跟踪
- **post { failure }** 调 notify

---

## 2. 通知模块 (notify.py)

CI 失败时自动推送到 **5 大平台** (复用 W5/W6 已有 IM):

| 平台 | 模块 | 格式 | 触发条件 |
|------|------|------|----------|
| Slack | `mg.im_slack.SlackWebhook` | Block Kit (header + fields + actions) | `MG_SLACK_WEBHOOK_URL` |
| 钉钉 | `mg.im_dingtalk.DingTalkClient` | Markdown (标题 + 列表 + 链接) | `MG_DINGTALK_WEBHOOK_URL` |
| 飞书 | `mg.im_lark.LarkWebhookClient` | 纯文本 | `MG_LARK_WEBHOOK_URL` |
| Telegram | `mg.im_telegram.TelegramBot` | Markdown | `MG_TELEGRAM_BOT_TOKEN` + `MG_TELEGRAM_CHAT_ID` |
| Discord | `mg.im_discord.DiscordWebhook` | Embed (title + fields + footer) | `MG_DISCORD_WEBHOOK_URL` |

**智能路由**:
- 平台**未配置**自动跳过 (不报错)
- `--quiet` 模式只在失败时通知 (pass 静默)
- `--platform` 可指定单个 / all

**消息内容**:
```
MG CI FAIL 89/100
- Overall: 89/100 (FAIL)
- AEGIS: 100/100 | Cross: 81/100 | Tianji: 100/100 | Regression: 100/100
- Branch: main | Commit: abc12345 | Duration: 77900ms
- Top findings:
  - [high] ... 
- [View CI](https://...)
```

---

## 3. 用法

### 本地手动跑 + 通知
```bash
# 跑 CI 网关
python scripts/ci_gate.py

# 失败时推 Slack
python scripts/notify.py --platform slack --output outputs/qa_r3/ci_gate.json

# 推全部 (按 env 变量自动选)
python scripts/notify.py --platform all --output outputs/qa_r3/ci_gate.json --quiet
```

### CI 触发 (GitHub)
- 推 PR → 自动跑 + 评论
- 合并到 main → 跑
- 凌晨 3 点 → nightly audit + 推 trend

### 自托管 Jenkins
- 配 `mg-slack-webhook` + `mg-dingtalk-webhook` credentials
- 装 Jenkins Git plugin
- 配 webhook 触发

---

## 4. 通知路由示例 (Slack)

```python
# 实际发送的 Block Kit
{
  "blocks": [
    HeaderBlock(text="MG CI FAIL 89/100"),
    DividerBlock(),
    SectionBlock(fields=[
      TextBlock(text="*AEGIS*\n100/100"),
      TextBlock(text="*Cross*\n81/100"),
      TextBlock(text="*Tianji*\n100/100"),
      TextBlock(text="*Regression*\n100/100"),
    ]),
    DividerBlock(),
    SectionBlock(text=TextBlock(text="*Top findings:*\n• `[high]` ...")),
    ActionsBlock(elements=[ButtonElement(text="View CI", url="https://...")])
  ]
}
```

---

## 5. 关键设计决策

1. **复用 W5/W6 IM 集成** — 不重复造轮子, 5 大平台 100% 用现有 client
2. **平台未配置自动 skip** — 不强制, 单平台用户也能用
3. **Slack/Discord 走 webhook** — 无需 bot user, 1 个 URL 就够
4. **钉钉/飞书走加签 webhook** — 支持 secret 防伪
5. **Telegram 需要 chat_id** — bot token + chat_id 才能 push
6. **quiet 模式** — pass 静默, 只在 fail/regression 时推
7. **CI 报告自动 commit** — nightly 把 trend.json commit 回仓库, 长期可看

---

## 6. 关键 bug 修复 (这轮值得记)

1. **`DingTalkWebhook` / `LarkWebhook` 类名错** — 实际是 `DingTalkClient` / `LarkWebhookClient`
2. **emoji 在 Windows GBK 控制台崩** — `print("✅")` -> `UnicodeEncodeError`
3. **修法**: 类名跟实际对齐, 测试里 print emoji 改成断言 emoji 存在

---

## 7. 累计 (W1-W11)

- **165** 个 .py 模块
- **37** 个 test 文件 (新增 test_notify 15)
- **55** 个脚本 (新增 notify.py)
- **12** 个文档
- **507+** 测试零回归
- F 盘备份: **1270+ 文件 / 1.04GB**
- **3** 趋势快照
- **1** 个 HTML dashboard
- **4** 个 CI 配置 (GitHub Actions x 2 + GitLab CI + Jenkinsfile)

---

## 8. 后续 (W12+)

- W12: LLM Code Review Bot (拿 PR diff 给 LLM 评)
- W13: 性能回归跟踪 (perf 基准)
- W14: 安全扫描 (bandit + trivy 自研版)
- W15: 自动修复 (LGTM bot + patch 生成)
- W16: 跨项目 dashboard 平台
