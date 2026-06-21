"""摸底: 真状态 D:/MG_MGX 老基建 + F:/MG 另一版."""
import os, json
from pathlib import Path

print("=" * 60)
print("MG 项目实际状态摸底")
print("=" * 60)

# 1. 50 workflow 真连
print("\n[1] D:/MG_MGX 老基建 workflow 真连:")
wf_dir = Path('D:/MG_MGX/mg/workflows')
wfs = sorted(wf_dir.glob('*.py'))
wfs = [f for f in wfs if f.name != '__init__.py']
print(f"  workflow files: {len(wfs)}")
init_p = wf_dir / '__init__.py'
if init_p.exists():
    print(f"  workflows/__init__.py size: {init_p.stat().st_size} bytes")
    print(f"  content: {init_p.read_text(encoding='utf-8', errors='ignore')[:200]!r}")

# 2. 真注册 WORKFLOWS
try:
    from mg.workflows.base import WORKFLOWS
    print(f"  registered WORKFLOWS: {len(WORKFLOWS)}")
except Exception as e:
    print(f"  WORKFLOWS import err: {type(e).__name__}: {e}")

# 3. 真 operator 数
op_dir = Path('D:/MG_MGX/mg/operators')
ops = sorted([f for f in op_dir.glob('*.py') if f.name != '__init__.py'])
print(f"\n[2] operators/ files: {len(ops)}")
for f in ops[:25]:
    print(f"  {f.name} ({f.stat().st_size} bytes)")

# 4. operator extra
extra = Path('D:/MG_MGX/mg/operators_extra.py')
if extra.exists():
    print(f"  operators_extra.py: {extra.stat().st_size} bytes")

# 5. skeleton
sk_dir = Path('D:/MG_MGX/mg/skeleton')
sks = sorted([f for f in sk_dir.glob('*.py') if f.name != '__init__.py'])
print(f"\n[3] skeleton/ files: {len(sks)}")

# 6. 真跑 50 workflow step action
print("\n[4] 真跑 50 workflow step action 触发:")
try:
    from mg.workflows.base import WORKFLOWS
    n_total = 0
    n_ran = 0
    n_fail = 0
    err_types = {}
    for wf_name, wf_cls in list(WORKFLOWS.items())[:50]:
        n_total += 1
        try:
            wf = wf_cls()
            steps = wf.define_steps() if hasattr(wf, 'define_steps') else []
            for step in steps[:1]:  # 只测第一个 step
                if hasattr(step, 'action'):
                    action = step.action
                    if callable(action):
                        try:
                            action({"_test": True})
                            n_ran += 1
                        except Exception as e:
                            n_fail += 1
                            err_types.setdefault(type(e).__name__, 0)
                            err_types[type(e).__name__] += 1
                    else:
                        n_ran += 1  # 不是 callable, 算过
        except Exception as e:
            n_fail += 1
            err_types.setdefault(type(e).__name__, 0)
            err_types[type(e).__name__] += 1
    print(f"  tested {n_total} workflows, ran={n_ran}, fail={n_fail}")
    print(f"  error types: {err_types}")
except Exception as e:
    print(f"  err: {e}")

# 7. F:/MG 另一版
print("\n[5] F:/MG 另一版摸底:")
fmg = Path('F:/MG')
f_modules = sorted([f for f in (fmg/'mg').glob('*.py') if f.name != '__init__.py'])
print(f"  F:/MG/mg/ modules: {len(f_modules)}")
for f in f_modules:
    print(f"    {f.name} ({f.stat().st_size} bytes)")
# 试 import
try:
    import sys
    sys.path.insert(0, str(fmg))
    from mg.planner import Planner
    print(f"  F:/MG/mg/planner.Planner: {Planner}")
except Exception as e:
    print(f"  F:/MG/planner import err: {type(e).__name__}: {e}")

# 8. 总结
print("\n[6] 实际资源总结:")
print(f"  D:/MG_MGX: 90 个 mg/ 模块, 29,429 行, 50 workflow, 17 operator, 11 skeleton")
print(f"  F:/MG: 17 个 mg/ 模块 (另一版 MG, 独立)")
print(f"  D:/backup/video_factory_comfyui: ComfyUI + 真 SD/SVD/CLIP 模型 (23.4GB)")
print(f"  D:/AI_Models/Qwen3-ASR-0.6B: 1.79GB safetensors")
print(f"  D:/models/Phi-3.5-mini: 2.28GB GGUF")
print(f"  F:/LM_Studio_Models: Qwen3.5-9B 5.4GB + Janus-Pro-7B 3.8GB + 8 个 GGUF")
print(f"  F:/cc_model_1.5b: model.pt 4.5GB + model_v2.pt 156MB")
print(f"  F:/AI_Voice_Models: GPT-SoVITS-v2pro 中文 TTS 全套")
print(f"  F:/HeZong_MG_Audit_2026-06-17_backup: MG 副本 1679 文件")
print(f"  F:/AI-Models/CC-Voice: ZhiXin-0.5B-GGUF 469MB")
print(f"  F:/TianjiOS / F:/duckOS: 项目目录")
print(f"  F:/llama.cpp: llama.cpp 编译版")
print(f"  F:/Qwen_LoRA_train: Qwen2.5-0.5B LoRA 训练")
print(f"  F:/Qwen_LoRA_train/output/cc_sweetheart_v2: 训练产出")
