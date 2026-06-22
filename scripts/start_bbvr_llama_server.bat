@echo off
REM ============================================
REM BBVR 那边启动 llama.cpp server (OpenAI-compatible)
REM ============================================
REM 在 BBVR 那台电脑 (192.168.2.103) 上运行此脚本
REM 启动后, Mavis / MG 这边通过 BBVRClient 自动调用
REM ============================================

setlocal

REM 配置
set LLAMA_SERVER="D:\llama.cpp\build\bin\Release\llama-server.exe"
set MODEL_PATH="F:\LM_Studio_Models\lmstudio-community\Qwen3.5-9B-GGUF\qwen3.5-9b-q4_k_m.gguf"
set PORT=19998
set HOST=0.0.0.0
set CTX_SIZE=8192
set GPU_LAYERS=35
set THREADS=8

REM 备选模型 (按 GPU 选):
REM   7B Q4: F:\LM_Studio_Models\lmstudio-community\Qwen2.5-Coder-7B-Instruct-GGUF\qwen2.5-coder-7b-instruct-q4_k_m.gguf
REM   9B Q4: F:\LM_Studio_Models\lmstudio-community\Qwen3.5-9B-GGUF\qwen3.5-9b-q4_k_m.gguf
REM   7B Reasoning: F:\LM_Studio_Models\lmstudio-community\OREAL-DeepSeek-R1-Distill-Qwen-7B-GGUF\deepseek-r1-distill-qwen-7b-q4_k_m.gguf

echo ============================================
echo  BBVR llama.cpp server 启动器
echo  Model: %MODEL_PATH%
echo  Port:  %PORT%
echo  Host:  %HOST%
echo ============================================

if not exist %LLAMA_SERVER% (
    echo [ERROR] llama-server.exe 不存在: %LLAMA_SERVER%
    echo 下载: https://github.com/ggerganov/llama.cpp/releases
    pause
    exit /b 1
)

if not exist %MODEL_PATH% (
    echo [ERROR] GGUF 模型不存在: %MODEL_PATH%
    pause
    exit /b 1
)

REM 启动
%LLAMA_SERVER% ^
    -m %MODEL_PATH% ^
    --host %HOST% ^
    --port %PORT% ^
    -c %CTX_SIZE% ^
    -ngl %GPU_LAYERS% ^
    -t %THREADS% ^
    --api-key "" ^
    --jinja

echo ============================================
echo  llama-server 已启动
echo  Mavis 这边通过 BBVRClient 调: http://192.168.2.103:19998/v1/chat/completions
echo ============================================
pause