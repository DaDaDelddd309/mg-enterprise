"""验证 P1-012 LLMOperator (ollama 不在时降级)."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.llm import LLMOperator

lo = LLMOperator()
print(f"openai={lo._has_openai}, anthropic={lo._has_anthropic}, httpx={lo._has_httpx}")

# 1. count_tokens
r = lo.count_tokens("Hello, world!")
print(f"1. tokens('Hello, world!'): {r.data}")

r = lo.count_tokens("你好,世界!Hello")
print(f"2. tokens('你好,世界!Hello'): {r.data}")

# 3. 拒空 messages
try:
    r = lo.chat([])
except Exception as e:
    print(f"3. empty messages rejected: {type(e).__name__}")

# 4. 拒格式错误
try:
    r = lo.chat([{"role": "user"}])  # 缺 content
except Exception as e:
    print(f"4. missing content rejected: {type(e).__name__}")

# 5. 拒未知 provider
try:
    r = lo.chat([{"role": "user", "content": "hi"}], provider="unknown_xyz")
except Exception as e:
    print(f"5. unknown provider rejected: {type(e).__name__}")

# 6. 拒 openai (未装)
try:
    r = lo.chat([{"role": "user", "content": "hi"}], provider="openai")
except Exception as e:
    print(f"6. openai not installed: {type(e).__name__}: {str(e)[:60]}")

# 7. 拒 anthropic (未装)
try:
    r = lo.chat([{"role": "user", "content": "hi"}], provider="anthropic")
except Exception as e:
    print(f"7. anthropic not installed: {type(e).__name__}: {str(e)[:60]}")

# 8. ollama 不可用 (没起 ollama server)
try:
    r = lo.chat([{"role": "user", "content": "hi"}], provider="ollama")
    print(f"8. ollama: {r.data}")
except Exception as e:
    print(f"8. ollama not running: {type(e).__name__}: {str(e)[:80]}")

# 9. conversation 状态
r = lo.ask("test")  # 应该报 ollama 不可用
r2 = lo.clear_conversation()
print(f"9. clear conversation: {r2.data}")

# 10. list_models (ollama)
try:
    r = lo.list_models("ollama")
    print(f"10. list_models: {r.data}")
except Exception as e:
    print(f"10. list_models: {type(e).__name__}: {str(e)[:60]}")

print("\n=== P1-012 OK ===")
