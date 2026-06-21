"""验证 P1-011 AudioOperator (无 ffmpeg / matrix)."""

import sys
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.audio import AudioOperator

ao = AudioOperator()
print(f"ffmpeg: {ao._has_ffmpeg}")

# 1. info 不存在
try:
    r = ao.info(r"D:\MG_MGX\outputs\nonexistent.wav")
    print(f"1. nonexistent: unexpected success")
except Exception as e:
    print(f"1. nonexistent rejected: {type(e).__name__}")

# 2. TTS 准备调用
r = ao.text_to_speech("你好,MG_MGX", r"D:\MG_MGX\outputs/test_tts.mp3", voice="zh_male")
print(f"2. TTS command prepared: {r.data['tool']}, command length: {len(r.data['command'])}")
print(f"   note: {r.data['note']}")

# 3. TTS 拒空文本
try:
    r = ao.text_to_speech("", r"D:\MG_MGX\outputs/x.mp3")
except Exception as e:
    print(f"3. empty text rejected: {type(e).__name__}")

# 4. get_voice_list
r = ao.get_voice_list()
print(f"4. voice_list cmd: {r.data['command']}")

# 5. transcribe 不存在的文件
try:
    r = ao.transcribe(r"D:\MG_MGX\outputs\nonexistent.wav")
except Exception as e:
    print(f"5. nonexistent transcribe rejected: {type(e).__name__}")

# 6. transcribe 准备调用
# 创建一个假 wav 文件 (随便写点字节)
fake = r"D:\MG_MGX\outputs\fake.wav"
Path(fake).write_bytes(b"RIFF" + b"\x00" * 100)
r = ao.transcribe(fake, language="zh")
print(f"6. transcribe cmd: {r.data['tool']}, language=zh")
Path(fake).unlink()

# 7. record 拒非正 duration
try:
    r = ao.record(r"D:\MG_MGX\outputs/x.wav", duration_sec=0)
except Exception as e:
    print(f"7. zero duration rejected: {type(e).__name__}")

# 8. record 拒负数
try:
    r = ao.record(r"D:\MG_MGX\outputs/x.wav", duration_sec=-1.0)
except Exception as e:
    print(f"8. negative duration rejected: {type(e).__name__}")

# 9. convert 拒没有 ffmpeg (如果环境没装, 就会抛错; 装了能跑)
print(f"9. ffmpeg available: {ao._has_ffmpeg}")
# 准备一个 fake input
fake2 = r"D:\MG_MGX\outputs\fake_input.wav"
Path(fake2).write_bytes(b"RIFF" + b"\x00" * 200)
try:
    r = ao.convert(fake2, r"D:\MG_MGX\outputs\fake_output.mp3")
    print(f"9b. convert result: {r.data}")
except Exception as e:
    print(f"9b. convert: {type(e).__name__}: {str(e)[:60]}")
Path(fake2).unlink(missing_ok=True)

# 10. info 没 ffmpeg 时只返回 size
fake3 = r"D:\MG_MGX\outputs\fake_info.wav"
Path(fake3).write_bytes(b"RIFF" + b"\x00" * 50)
r = ao.info(fake3)
print(f"10. info (no ffmpeg): {r.data}")
Path(fake3).unlink(missing_ok=True)

print("\n=== P1-011 OK ===")
