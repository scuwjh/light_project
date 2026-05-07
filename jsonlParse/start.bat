@echo off
echo Starting JSONL Analysis System...

REM Check if Python is installed
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo Python is not installed. Please install Python 3.8 or higher.
    exit /b 1
)

REM Check if Node.js is installed
where node >nul 2>nul
if %errorlevel% neq 0 (
    echo Node.js is not installed. Please install Node.js 16 or higher.
    exit /b 1
)

REM Start backend
echo Starting backend server...
cd backend
start "Backend Server" cmd /k "python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8888"

REM Wait for backend to start
timeout /t 3 /nobreak >nul

REM Start frontend
echo Starting frontend server...
cd ..\frontend
start "Frontend Server" cmd /k "npm run dev"

echo.
echo ================================
echo JSONL Analysis System is running!
echo Backend API: http://localhost:8888
echo API Docs: http://localhost:8888/docs
echo Frontend: http://localhost:3000
echo ================================
echo.
echo Press any key to stop all servers...
pause >nul

REM Kill all processes
taskkill /FI "WindowTitle eq Backend Server*" /T /F
taskkill /FI "WindowTitle eq Frontend Server*" /T /F
