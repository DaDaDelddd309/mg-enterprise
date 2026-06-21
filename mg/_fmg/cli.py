"""
MG命令行交互界面 V3.0
因果DAG执行 · 流式输出 · 天机OS · 混合推理
"""
import os
import sys
import time
try:
    import readline  # Unix命令行编辑支持
except ImportError:
    try:
        import pyreadline3 as readline  # Windows替代
    except ImportError:
        readline = None  # 回退到无编辑支持
from typing import Optional

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mg.core import MGCore


class MGCLI:
    """MG命令行交互界面 V3.0"""

    WELCOME = r"""
╔══════════════════════════════════════════════════════════╗
║                    MG v3.0.0                             ║
║         Machine Genius - 因果DAG Agent引擎                ║
║    天机OS调度 · 因果DAG · 混合推理 · 真实流式输出           ║
╚══════════════════════════════════════════════════════════╝
"""

    HELP_TEXT = """
MG V3.0 命令:
  /help        显示帮助
  /status      查看系统状态
  /agent       切换到Agent模式 (ReAct工具调用)
  /dag         切换到因果DAG模式 (默认, 智能规划执行)
  /chat        切换到对话模式
  /task        使用Task模型 (重型推理)
  /worker      使用Worker模型 (轻量快速)
  /stream      切换流式输出
  /remember    保存到长期记忆: /remember <内容>
  /recall      搜索长期记忆: /recall <关键词>
  /clear       清除对话历史
  /plan        Plan-then-Execute模式
  /quit        退出MG

执行模式:
  DAG模式 (默认): 因果DAG引擎, 自动规划+执行+回滚
  Agent模式: ReAct循环, 逐步推理+工具调用
  对话模式: 简单问答

💡 输入 /dag 开启最强模式, 不再轻易说做不到
"""

    def __init__(self, config_path: Optional[str] = None):
        self.core = MGCore(config_path)
        self.use_agent = True       # V3.0默认Agent模式
        self.use_task_model = False
        self.use_dag = True         # V3.0默认DAG模式
        self.use_streaming = True   # V3.0默认流式
        self.use_plan = False
        self._fallback_mode = False  # 降级模式标记

        # 命令处理器
        self._commands = {
            "/help": self._cmd_help,
            "/status": self._cmd_status,
            "/agent": self._cmd_agent,
            "/dag": self._cmd_dag,
            "/chat": self._cmd_chat,
            "/task": self._cmd_task,
            "/worker": self._cmd_worker,
            "/stream": self._cmd_stream,
            "/remember": self._cmd_remember,
            "/recall": self._cmd_recall,
            "/clear": self._cmd_clear,
            "/plan": self._cmd_plan,
            "/quit": self._cmd_quit,
            "/q": self._cmd_quit,
        }

    def run(self):
        """运行交互式CLI"""
        print(self.WELCOME)
        print("  正在启动MG V3.0...")

        if not self.core.start():
            print("❌ MG启动失败!")
            print(self.core.brain.get_diagnostic_report())
            return

        self.core.print_status()

        # V3.0功能提示
        features = []
        if self.core.tianji:
            features.append("天机OS✅")
        if self.core.causal_dag:
            features.append("因果DAG✅")
        if self.core.cloud_router and self.core.cloud_router.enabled:
            features.append("云桥接✅")

        # 降级模式提示
        if self.core.brain.is_fallback_mode:
            self._fallback_mode = True
            print(f"\n  ⚠️ 无模型降级模式 — 工具可用, AI推理不可用")
            print(f"  💡 将 .gguf 模型放到 ./models/ 目录启用完整功能")
        else:
            if features:
                print(f"\n  🚀 V3.0 功能: {' · '.join(features)}")

        print(f"\n  当前模式: {'🎯DAG' if self.use_dag else '🤖Agent' if self.use_agent else '💬Chat'} | 流式: {'开' if self.use_streaming else '关'}")
        print("  💡 输入 /help 查看命令, 直接输入开始对话\n")

        try:
            while self.core.is_running:
                mode = "🎯DAG" if self.use_dag else ("🤖Agent" if self.use_agent else "💬Chat")
                model = "Task" if self.use_task_model else "Worker"
                stream = "⚡" if self.use_streaming else "📦"

                try:
                    prompt = f"\n[{mode}|{model}|{stream}]> "
                    user_input = input(prompt).strip()
                except (EOFError, KeyboardInterrupt):
                    print("\n👋 再见!")
                    break

                if not user_input:
                    continue

                # 检查是否是命令
                if user_input.startswith("/"):
                    parts = user_input.split(maxsplit=1)
                    cmd = parts[0]
                    arg = parts[1] if len(parts) > 1 else ""

                    handler = self._commands.get(cmd)
                    if handler:
                        if handler(arg):
                            break
                    else:
                        print(f"未知命令: {cmd}")
                else:
                    # 普通对话
                    self._handle_message(user_input)

        finally:
            self.core.shutdown()

    def _handle_message(self, message: str):
        """处理用户消息"""
        print()  # 空行
        start = time.time()

        try:
            if self.use_plan and self.core.tianji:
                # Plan-then-Execute 模式
                if self.use_streaming:
                    print("📋 [Plan-Execute] 规划中...")
                    # 先通过天机生成计划
                    plan_result = self.core.tianji.plan_and_execute(
                        message, self.core.agent
                    )
                    plan = plan_result.get("plan", {})
                    if plan and plan.get("steps"):
                        print(f"  📋 执行计划 ({len(plan['steps'])}步):")
                        for i, step in enumerate(plan["steps"], 1):
                            print(f"    {i}. {step}")
                    answer = plan_result.get("answer", "")
                    print(f"\n📝 回答:\n{answer}")
                else:
                    print("📋 [Plan-Execute] 规划中...")
                    plan_result = self.core.tianji.plan_and_execute(
                        message, self.core.agent
                    )
                    answer = plan_result.get("answer", "")
                    print(answer)

            elif self.use_dag and self.use_streaming:
                # DAG + 流式输出
                print("🧠 [因果DAG] 执行中...")
                for event in self.core.chat_streaming(message, use_agent=True, use_task_model=self.use_task_model):
                    event_type = event.get("type", "")

                    if event_type == "strategy":
                        print(f"  📋 策略: {event['strategy']}")
                    elif event_type == "clarify":
                        print(f"  🔍 意图: {event['intent']} (置信度: {event['confidence']:.0%})")
                    elif event_type == "dag_built":
                        print(f"  🏗️ DAG构建完成: {event['nodes']}个节点")
                    elif event_type == "node_start":
                        print(f"  ⚙️ [{event['node_type']}] {event['node']}")
                    elif event_type == "node_execute":
                        if event.get("attempt", 1) > 1:
                            print(f"    ↻ 重试 {event['attempt']}")
                    elif event_type == "node_output":
                        output = event.get("output", "")
                        if output:
                            print(f"    ✓ {output[:150]}")
                    elif event_type == "node_retry":
                        print(f"    ✗ 失败, 换工具重试...")
                    elif event_type == "node_failed":
                        print(f"    ❌ 节点失败: {event.get('error', '')[:100]}")
                    elif event_type == "answer":
                        print(f"\n📝 回答:\n{event['content']}")
                    elif event_type == "clarification_needed":
                        print(f"\n🤔 在开始之前, 我需要确认:")
                        for q in event["questions"]:
                            print(f"  - {q}")
                    elif event_type == "fallback":
                        print(f"  ⚠️ DAG不可用, 退化为 {event['strategy']}")
                    elif event_type == "token":
                        print(event["content"], end="", flush=True)
                    elif event_type == "done":
                        pass

            elif self.use_agent and self.use_streaming:
                # Agent + 流式
                print("🧠 [Agent] 思考中...")
                for event in self.core.chat_streaming(message, use_agent=True, use_task_model=self.use_task_model):
                    event_type = event.get("type", "")
                    if event_type == "token":
                        print(event["content"], end="", flush=True)
                    elif event_type == "action":
                        print(f"\n  🔧 调用工具: {event['tool']}")
                    elif event_type == "observation":
                        print(f"  📋 观察: {event['content'][:150]}...")
                    elif event_type == "answer":
                        print(f"\n📝 回答:\n{event['content']}")
                    elif event_type == "thinking":
                        print("  🧠 思考中...", end="", flush=True)

            elif self.use_agent or self.use_dag:
                # Agent/DAG 同步模式
                if self.use_dag:
                    print("🧠 [因果DAG] 执行中...")
                else:
                    print("🧠 思考中...")

                answer = self.core.chat(message, use_agent=True, use_task_model=self.use_task_model)
                print(answer)

            else:
                # 简单对话
                answer = self.core.chat(message, use_agent=False)
                print(answer)

            elapsed = time.time() - start
            print(f"\n⏱  {elapsed:.1f}s")

        except Exception as e:
            print(f"❌ 错误: {e}")

    def _cmd_help(self, arg: str) -> bool:
        print(self.HELP_TEXT)
        return False

    def _cmd_status(self, arg: str) -> bool:
        self.core.print_status()
        if self.core.tianji:
            print(f"\n天机OS: {self.core.tianji.get_status()}")
        if self.core.causal_dag:
            print(f"因果DAG: {self.core.causal_dag.get_status()}")
        if self.core.cloud_router:
            print(f"Cloud桥接: {self.core.cloud_router.get_status()}")
        return False

    def _cmd_agent(self, arg: str) -> bool:
        self.use_agent = True
        self.use_dag = False
        self.use_plan = False
        print("✅ 已切换到Agent模式 (ReAct工具调用)")
        return False

    def _cmd_dag(self, arg: str) -> bool:
        self.use_agent = True
        self.use_dag = True
        self.use_plan = False
        print("✅ 已切换到因果DAG模式 (智能规划+执行+回滚)")
        if not self.core.causal_dag:
            print("⚠️ 因果DAG模块未加载, 将退化为Agent模式")
        return False

    def _cmd_chat(self, arg: str) -> bool:
        self.use_agent = False
        self.use_dag = False
        self.use_plan = False
        print("✅ 已切换到对话模式")
        return False

    def _cmd_task(self, arg: str) -> bool:
        self.use_task_model = True
        print("✅ 已切换到Task模型 (重型推理)")
        return False

    def _cmd_worker(self, arg: str) -> bool:
        self.use_task_model = False
        print("✅ 已切换到Worker模型 (轻量快速)")
        return False

    def _cmd_stream(self, arg: str) -> bool:
        self.use_streaming = not self.use_streaming
        state = "开" if self.use_streaming else "关"
        print(f"✅ 流式输出: {state}")
        return False

    def _cmd_plan(self, arg: str) -> bool:
        self.use_plan = True
        self.use_dag = False
        print("✅ 已切换到Plan-then-Execute模式")
        return False

    def _cmd_remember(self, arg: str) -> bool:
        if arg:
            self.core.remember(arg)
            print(f"✅ 已保存到长期记忆")
        else:
            print("用法: /remember <内容>")
        return False

    def _cmd_recall(self, arg: str) -> bool:
        if arg:
            results = self.core.recall(arg)
            if results:
                for r in results:
                    print(f"  • {r['content'][:100]}")
            else:
                print(f"未找到关于 '{arg}' 的记忆")
        else:
            print("用法: /recall <关键词>")
        return False

    def _cmd_clear(self, arg: str) -> bool:
        self.core.short_memory.clear()
        if self.core.agent:
            self.core.agent.clear_history()
        print("✅ 对话历史已清除")
        return False

    def _cmd_quit(self, arg: str) -> bool:
        print("👋 再见!")
        return True


def main():
    """CLI入口"""
    import argparse

    parser = argparse.ArgumentParser(description="MG V3.0 - Machine Genius CLI")
    parser.add_argument("--config", "-c", help="配置文件路径")
    parser.add_argument("--query", "-q", help="单次查询 (非交互)")
    parser.add_argument("--agent", "-a", action="store_true", help="Agent模式")
    parser.add_argument("--dag", "-d", action="store_true", help="因果DAG模式 (默认)")
    parser.add_argument("--task", "-t", action="store_true", help="使用Task模型")

    args = parser.parse_args()

    cli = MGCLI(args.config)

    if args.query:
        # 单次查询模式
        cli.core.start()
        if args.dag or not args.agent:
            cli.use_dag = True
        print(cli.core.chat(args.query, use_agent=True, use_task_model=args.task))
        cli.core.shutdown()
    else:
        # 交互模式
        cli.run()


if __name__ == "__main__":
    main()
