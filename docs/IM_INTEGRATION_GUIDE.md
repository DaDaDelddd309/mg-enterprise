# MG-MGX IM 集成 (飞书/钉钉/企业微信) 完整文档

> 国际第一梯队标准 · 3 大 IM 统一 API · 零外部依赖

## 1. 架构

```
┌─────────────────────┐
│ MG Core             │
│  - Operator 调用     │
│  - Hook 事件         │
│  - Plan Mode         │
└──────────┬──────────┘
           │ 推送通知 / 接收消息
           ▼
┌─────────────────────┐
│ IM Layer (mg/im_*)  │
│  - im_lark (飞书)     │
│  - im_dingtalk (钉钉)│
│  - im_wecom (企微)   │
└──────────┬──────────┘
           │
   ┌───────┼───────┐
   ▼       ▼       ▼
┌──────┐ ┌──────┐ ┌──────┐
│Lark  │ │DT    │ │WeCom │
│Open  │ │Open  │ │App   │
│API   │ │API   │ │API   │
└──────┘ └──────┘ └──────┘
```

## 2. 飞书 (Lark) - 跟 lark-oapi 1:1

### 2.1 配置
```bash
# .env
MG_LARK_APP_ID=cli_xxxx
MG_LARK_APP_SECRET=secret_xxxx
# 可选: 群机器人 webhook (无需 app)
MG_LARK_WEBHOOK=https://open.feishu.cn/open-apis/bot/v2/hook/xxxx
# 可选: 事件订阅
MG_LARK_VERIFY_TOKEN=verify_xxxx
MG_LARK_ENCRYPT_KEY=encrypt_xxxx
```

### 2.2 发消息 (按 user)
```python
from mg.im_lark import LarkClient, MessageType
client = LarkClient()  # 自动读 env

# 发文本
r = await client.send_text("ou_user_id", "Hello from MG-MGX")

# 发卡片
card = LarkClient.build_text_card(
    title="MG-MGX Alert",
    content="**Deploy success**\nVersion: 1.0.0",
    buttons=[{"text": "View", "type": "primary", "value": {"url": "https://..."}}],
)
r = await client.send_interactive("ou_user_id", card)

# 回复消息
r = await client.reply_message("om_message_id", MessageType.TEXT, {"text": "Got it!"})
```

### 2.3 群机器人 (无需 app, 仅 webhook)
```python
from mg.im_lark import LarkWebhookClient
client = LarkWebhookClient()  # 自动读 MG_LARK_WEBHOOK

r = await client.send_text("Hello group!", at_user_ids=["user_1", "user_2"])
r = await client.send_interactive(card)  # 卡片
```

### 2.4 接收事件 (webhook)
```python
from mg.im_lark import register_lark_webhook
from mg.daemon import create_app

app = create_app()
register_lark_webhook(app, path="/webhook/lark")
# 飞书发送 POST 到 /webhook/lark
# - URL 验证: {"type": "url_verification", "challenge": "xxx"} -> 返回 challenge
# - 事件: 自动触发 mg.hooks.ON_AEGIS_ALERT
```

## 3. 钉钉 (DingTalk)

### 3.1 配置
```bash
MG_DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=xxxx
MG_DINGTALK_SECRET=SECxxxx  # 加签 secret (可选)
# Open API (企业应用)
MG_DINGTALK_APP_KEY=appkey_xxxx
MG_DINGTALK_APP_SECRET=app_secret_xxxx
MG_DINGTALK_AGENT_ID=agent_id_xxxx
```

### 3.2 群机器人
```python
from mg.im_dingtalk import DingTalkClient
client = DingTalkClient()

# 发文本 (带 @)
r = await client.send_text("Deploy success!", at_mobiles=["13800138000"])

# 发 Markdown
r = await client.send_markdown("Alert", "# Server Down\n**Time**: 2026-06-17")

# 发 ActionCard (单按钮)
r = await client.send_action_card(
    title="MG-MGX Alert",
    text="**Production incident**\n[View logs](https://...)",
    single_title="Open Dashboard",
    single_url="https://dashboard.example.com",
)

# 发 Link (图文)
r = await client.send_link("Title", "Description", "https://example.com", "https://example.com/pic.png")
```

### 3.3 Open API (企业应用消息)
```python
from mg.im_dingtalk import DingTalkOpenClient
client = DingTalkOpenClient()

# 发工作通知
r = await client.send_corp_message(
    userid_list=["user123", "user456"],
    content="您的审批已通过",
    msg_type="text",
)
```

## 4. 企业微信 (WeCom)

### 4.1 配置
```bash
MG_WECOM_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxx
MG_WECOM_KEY=key_xxxx  # 加签 (可选, 跟在 URL ?key= 不同)
# 应用消息 (企业应用)
MG_WECOM_CORP_ID=corp_id_xxxx
MG_WECOM_CORP_SECRET=corp_secret_xxxx
MG_WECOM_AGENT_ID=agent_id_xxxx
```

### 4.2 群机器人
```python
from mg.im_wecom import WeComClient
client = WeComClient()

# 发文本 (带 @)
r = await client.send_text("Deploy success!", mentioned_list=["@all"])

# 发 Markdown
r = await client.send_markdown("# Status\n**All green**")

# 发图文
r = await client.send_news([
    {"title": "News 1", "description": "...", "url": "https://x.com", "picurl": ""},
])

# 发模板卡片
r = await client.send_template_card(
    card_type="text_notice",
    main_title="MG-MGX Alert",
    main_desc="Deploy success",
    sub_title_text="Just now",
    card_action={"type": 1, "url": "https://..."},
)
```

### 4.3 应用消息
```python
from mg.im_wecom import WeComAppClient
client = WeComAppClient()

# 按 user 发
r = await client.send_app_message(
    touser="UserID1|UserID2",  # 或 "@all"
    content="您的审批已通过",
    msg_type="text",
)
```

## 5. 跟 MG 集成 (Hooks + Plan Mode)

### 5.1 自动推送
```python
# 在 Hook 里自动推 IM
from mg.hooks import register, emit, HookEvent
from mg.im_lark import LarkWebhookClient

lark = LarkWebhookClient()

@register(HookEvent.POST_TOOL)
async def notify_lark(ctx):
    if not ctx.data.get("result", {}).get("success"):
        await lark.send_text(f"[ALERT] {ctx.data['tool']} failed: {ctx.data['result'].get('error')}")
```

### 5.2 Plan Mode 审批
```python
from mg.plan_mode import PlanMode, PlanStep
from mg.im_lark import LarkClient

pm = PlanMode()
lark = LarkClient()

plan = pm.create_plan([
    PlanStep(operator="shell", params={"command": ["rm", "-rf"]}, description="危险"),
], auto_approve=False)

# 推送审批卡片到飞书
card = LarkClient.build_text_card(
    title="MG-MGX Plan 审批",
    content=f"**Plan**: {plan.name}\n**Steps**: {len(plan.steps)}",
    buttons=[
        {"text": "Approve", "type": "primary", "value": {"plan_id": plan.id, "decision": "approve"}},
        {"text": "Reject", "type": "danger", "value": {"plan_id": plan.id, "decision": "reject"}},
    ],
)
await lark.send_interactive("ou_admin", card)
```

### 5.3 Daemon 集成 (Operator -> IM)
```python
# 在 daemon.py 的 run_operator 端点加 IM 通知
@app.post("/v1/operators/{name}/run")
async def run_operator(name, body, _):
    result = ...
    if not result["success"]:
        # 自动推告警到飞书
        from mg.im_lark import LarkWebhookClient
        lark = LarkWebhookClient()
        await lark.send_text(f"[MG] {name} failed: {result['error']}")
    return result
```

## 6. 错误码

### 飞书
| Code | 含义 |
|------|------|
| 0 | 成功 |
| 230001 | invalid token |
| 230002 | token expired |
| 230020 | message too long |
| 230040 | rate limit |

### 钉钉
| Code | 含义 |
|------|------|
| 0 | 成功 |
| 310000 | invalid signature |
| 43004 | invalid webhook URL |
| 45001 | message too long |
| 45009 | rate limit (20/min) |

### 企业微信
| Code | 含义 |
|------|------|
| 0 | 成功 |
| 40001 | invalid credential |
| 40003 | invalid userid |
| 45001 | message too long |
| 45009 | rate limit (20/min) |

## 7. 最佳实践

### 7.1 不要 spam
- 加 rate limit (5/min 友好, 20/min 是 IM 厂商上限)
- 同类消息合并 (1 条 > 10 条)
- 失败重试用指数退避

### 7.2 敏感信息
- token 不进 IM 消息
- URL 短链 (避免暴露内部 IP)
- 密码 / 密钥 脱敏 (mg.feedback.ask_user 询问)

### 7.3 错误处理
- 全部 try/except + 失败 log
- 不让 IM 失败影响主流程
- 配置缺失时 fail-soft (return False, 不 raise)

## 8. 性能

| 操作 | 延迟 | 频率限制 |
|------|------|----------|
| 飞书 webhook | < 200ms | 100/min |
| 飞书 Open API | < 500ms | 50/min |
| 钉钉 webhook | < 200ms | 20/min |
| 钉钉 Open API | < 500ms | 50/min |
| 企微 webhook | < 200ms | 20/min |
| 企微应用 | < 500ms | 50/min |

## 9. 集成测试

```bash
# 单元测试 (mocked)
python tests/test_im_lark.py
python tests/test_im_dt_wc.py

# 真网络测试 (需配置)
export MG_LARK_WEBHOOK=https://...
python -c "import asyncio; from mg.im_lark import LarkWebhookClient; print(asyncio.run(LarkWebhookClient().send_text('test')))"
```

## 10. 常见问题

**Q: 飞书消息发不出去 (230001)?**
A: 检查 app_id/secret, access_token 自动刷新 (1h49min 周期)

**Q: 钉钉加签 (timestamp + sign) 失败?**
A: 检查 secret, 重新生成, 机器人安全设置要选 "加签"

**Q: 企微群 webhook 显示 "invalid webhook url"?**
A: 检查 URL 中 key 是否完整, 不能含 +/ 等特殊字符

**Q: 怎么避免消息丢失?**
A: 用 Open API (更稳), 失败重试 + 死信队列

## 11. 未来扩展

- W6: Telegram / Discord / Slack (跟 3 大国内 IM 同样模式)
- W7: Voice Wake / Live Canvas (跟 IM 集成)
- W8: iOS / Android (IM SDK)

## 12. 一键推送 SDK (推荐)

```python
# 通用接口 (自动检测可用 IM)
class IMNotifier:
    def __init__(self):
        self.lark = LarkWebhookClient() if LarkWebhookClient().is_configured else None
        self.dt = DingTalkClient() if DingTalkClient().is_configured else None
        self.wc = WeComClient() if WeComClient().is_configured else None
    
    async def notify(self, text: str) -> list[dict]:
        results = []
        if self.lark:
            results.append(("lark", await self.lark.send_text(text)))
        if self.dt:
            results.append(("dt", await self.dt.send_text(text)))
        if self.wc:
            results.append(("wc", await self.wc.send_text(text)))
        return results
```
