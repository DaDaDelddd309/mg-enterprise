"""W40: Whisper + 12 Operator + VAD + Self-Healing (18)."""
from __future__ import annotations

import sys

# ========== Whisper ==========

def test_whisper_model_info():
    from mg.whisper_local import MODEL_INFO
    assert len(MODEL_INFO) > 0
    print(f"  [OK] Whisper {len(MODEL_INFO)} models")

def test_whisper_mock_transcribe():
    from mg.whisper_local import WhisperTranscriber, WhisperConfig
    c = WhisperConfig(model="tiny")
    t = WhisperTranscriber(config=c)
    # 看接口存在
    has = hasattr(t, "transcribe") or hasattr(t, "transcribe_file") or hasattr(t, "transcribe_bytes")
    assert has
    print("  [OK] Whisper transcribe interface exists")

def test_whisper_model_size():
    from mg.whisper_local import MODEL_INFO
    keys = list(MODEL_INFO.keys())
    # 至少 4 个 model: tiny/base/small/medium/large
    assert len(keys) >= 4
    print(f"  [OK] Whisper models: {keys[:5]}")

# ========== 12 Operator 真 SDK ==========

def test_op_clipboard():
    from mg.operators_extra import ClipboardOperator
    c = ClipboardOperator()
    assert c is not None
    print("  [OK] ClipboardOperator")

def test_op_notification():
    from mg.operators_extra import NotificationOperator
    n = NotificationOperator()
    assert n is not None
    print("  [OK] NotificationOperator")

def test_op_zip():
    from mg.operators_extra import ZipOperator
    z = ZipOperator()
    assert z is not None
    print("  [OK] ZipOperator")

def test_op_tar():
    from mg.operators_extra import TarOperator
    t = TarOperator()
    assert t is not None
    print("  [OK] TarOperator")

def test_op_http():
    from mg.operators_extra import HTTPOperator
    h = HTTPOperator()
    assert h is not None
    print("  [OK] HTTPOperator")

def test_op_dns():
    from mg.operators_extra import DNSOperator
    d = DNSOperator()
    assert d is not None
    print("  [OK] DNSOperator")

def test_op_who_is():
    from mg.operators_extra import WhoisOperator
    w = WhoisOperator()
    assert w is not None
    print("  [OK] WhoisOperator")

def test_op_geoip():
    from mg.operators_extra import GeoIPOperator
    g = GeoIPOperator()
    assert g is not None
    print("  [OK] GeoIPOperator")

def test_op_pdf():
    from mg.operators_extra import PDFOperator
    p = PDFOperator()
    assert p is not None
    print("  [OK] PDFOperator")

def test_op_word():
    from mg.operators_extra import WordOperator
    w = WordOperator()
    assert w is not None
    print("  [OK] WordOperator")

# ========== VAD ==========

def test_vad_energy():
    from mg.voice_wake import EnergyVAD, AudioConfig
    c = AudioConfig()
    v = EnergyVAD(config=c)
    assert v is not None
    print("  [OK] EnergyVAD")

def test_vad_audio_config():
    from mg.voice_wake import AudioConfig
    c = AudioConfig()
    assert c is not None
    print("  [OK] AudioConfig")

# ========== Self-Healing ==========

def test_heal_state_machine():
    from mg.heal import Healer, HealStatus, HealConfig
    pub = [Healer, HealStatus, HealConfig]
    assert all(p is not None for p in pub)
    print(f"  [OK] heal components")

def test_heal_max_rounds():
    from mg.heal import HealConfig
    c = HealConfig(max_rounds=3)
    assert c.max_rounds == 3
    print("  [OK] heal max_rounds=3")

def test_heal_5_states():
    from mg.heal import HealStatus
    states = [s.value for s in HealStatus] if hasattr(HealStatus, "__members__") else []
    assert len(states) >= 5
    print(f"  [OK] heal {len(states)} states: {states[:5]}")

# ========== Main ==========

def main() -> int:
    tests = [
        test_whisper_model_info, test_whisper_mock_transcribe, test_whisper_model_size,
        test_op_clipboard, test_op_notification, test_op_zip, test_op_tar,
        test_op_http, test_op_dns, test_op_who_is, test_op_geoip, test_op_pdf, test_op_word,
        test_vad_energy, test_vad_audio_config,
        test_heal_state_machine, test_heal_max_rounds, test_heal_5_states,
    ]
    print("=" * 60)
    print("MG W40: Whisper + 12 Op + VAD + Self-Heal (18)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W40 tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
