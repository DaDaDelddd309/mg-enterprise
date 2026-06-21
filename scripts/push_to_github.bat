@echo off
REM ============================================
REM MG_MGX GitHub 推送脚本 (W212 自动化)
REM ============================================
REM 用法:
REM   1. 在 GitHub 创建空 repo (https://github.com/new)
REM      - 名称: mg-enterprise (或自取)
REM      - 不勾 README/.gitignore/license (本地已有)
REM   2. 在 GitHub 生成 PAT (Settings → Developer settings
REM      → Personal access tokens → Tokens (classic)
REM      - 勾选: repo, write:packages, workflow
REM   3. 编辑下方变量:
REM      - GITHUB_USER: 你的 GitHub 用户名
REM      - GITHUB_REPO: repo 名称
REM      - GITHUB_TOKEN: 你的 PAT
REM   4. 双击运行
REM ============================================

setlocal

REM ============ 在这里改你的信息 ============
set GITHUB_USER=DaDaDelddd309
set GITHUB_REPO=mg-enterprise
set GITHUB_TOKEN=ghp_REPLACE_WITH_YOUR_TOKEN
set GITHUB_EMAIL=309195895@qq.com
REM ==========================================

set REPO_URL=https://%GITHUB_TOKEN%@github.com/%GITHUB_USER%/%GITHUB_REPO%.git

echo ============================================
echo  MG_MGX GitHub 推送
echo  Repo: %GITHUB_USER%/%GITHUB_REPO%
echo ============================================

REM 检查 git 状态
git status >nul 2>&1
if errorlevel 1 (
    echo [ERROR] 不是 git 仓库, 请先 cd 到 D:\MG_MGX
    pause
    exit /b 1
)

REM 检查 token
echo %GITHUB_TOKEN% | findstr "REPLACE" >nul
if not errorlevel 1 (
    echo [ERROR] 请先编辑 push_to_github.bat 设置 GITHUB_TOKEN
    echo 创建: https://github.com/settings/tokens/new
    pause
    exit /b 1
)

REM 配 user
git config user.name "Mavis" 2>nul
git config user.email "%GITHUB_EMAIL%" 2>nul

REM 加 remote
git remote remove origin 2>nul
git remote add origin %REPO_URL%

echo.
echo [1/4] 推送 master 分支...
git push -u origin master
if errorlevel 1 goto :fail

echo.
echo [2/4] 推送所有 tags (如果有)...
git push --tags
if errorlevel 1 goto :fail

echo.
echo [3/4] 创建 dev 分支 (可选)...
git checkout -b dev 2>nul
git push -u origin dev 2>nul
git checkout master 2>nul

echo.
echo [4/4] 设置默认分支...
gh repo edit %GITHUB_USER%/%GITHUB_REPO% --default-branch master 2>nul
if errorlevel 1 (
    echo [INFO] gh CLI 没装, 跳过. 默认分支到 GitHub UI 设置.
)

echo.
echo ============================================
echo  [OK] 推送完成!
echo  https://github.com/%GITHUB_USER%/%GITHUB_REPO%
echo  https://github.com/%GITHUB_USER%/%GITHUB_REPO%/actions
echo.
echo  GitHub Actions 将自动:
echo  - 跑 lint (ruff)
echo  - 跑 test (pytest)
echo  - 跑 security (bandit + trivy)
echo  - Build 多架构 Docker 镜像 (linux/amd64 + arm64)
echo  - Push 到 GHCR (ghcr.io/%GITHUB_USER%/%GITHUB_REPO%)
echo  - 创建 Release
echo.
echo  拉镜像: docker pull ghcr.io/%GITHUB_USER%/%GITHUB_REPO%:1.0.0
echo  跑容器: docker run -d -p 8080:8080 ghcr.io/%GITHUB_USER%/%GITHUB_REPO%:1.0.0
echo ============================================
pause
exit /b 0

:fail
echo.
echo [FAIL] 推送失败, 检查:
echo  1. PAT 是否有效 (repo + workflow 权限)
echo  2. repo 是否已创建 (空 repo, 无文件)
echo  3. 网络是否通 (github.com)
pause
exit /b 1
