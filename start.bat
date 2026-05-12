@echo off
chcp 65001 >nul
echo ========================================
echo AgentKit - 启动脚本
echo ========================================
echo.

REM 检查 Python 是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python！
    echo 请先安装 Python 3.11 或更高版本
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [1/4] 检查 Python 环境... OK
python --version

REM 检查虚拟环境
if not exist "venv" (
    echo.
    echo [2/4] 创建虚拟环境...
    python -m venv venv
)

echo.
echo [3/4] 激活虚拟环境...
call venv\Scripts\activate.bat

REM 检查依赖
echo.
echo [4/4] 安装依赖...
pip install -r requirements.txt

REM 复制环境配置
if not exist ".env" (
    echo.
    echo 复制配置文件...
    copy .env.example .env
    echo.
    echo ========================================
    echo 重要提示:
    echo 请编辑 .env 文件，填入你的 API 密钥！
    echo ========================================
    echo.
    notepad .env
    echo.
    pause
)

echo.
echo ========================================
echo 启动服务中...
echo ========================================
echo.
echo API 地址: http://localhost:8000
echo 前端界面: http://localhost:8501
echo.
echo 按 Ctrl+C 停止服务
echo.

REM 启动两个服务（使用 start 命令在新窗口打开）
start "AgentKit API" cmd /k "call venv\Scripts\activate.bat && python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000"

timeout /t 3 /nobreak >nul

start "AgentKit Dashboard" cmd /k "call venv\Scripts\activate.bat && python -m streamlit run src/dashboard/app.py"

echo.
echo 两个服务都已启动！
echo 请在浏览器中打开: http://localhost:8501
echo.
pause
