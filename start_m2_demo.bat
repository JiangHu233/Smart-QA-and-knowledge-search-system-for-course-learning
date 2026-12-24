@echo off
setlocal
set "PY=F:\Users\JH\.conda\envs\ApplicationDevelop\python.exe"
set "PYTHONNOUSERSITE=1"
set "ROOT=%~dp0"

echo ==============================================
echo  M2 demo launcher: backend 8000 + frontend 5173
echo ==============================================

if not exist "%PY%" (
  echo [ERROR] conda python not found: %PY%
  pause
  exit /b 1
)

rem ---------- backend setup ----------
cd /d "%ROOT%backend"

if not exist .env (
  echo [init] generating backend\.env with random JWT_SECRET ...
  "%PY%" -c "import secrets; src=open('.env.example',encoding='utf-8').read().replace('JWT_SECRET=','JWT_SECRET='+secrets.token_urlsafe(48)); open('.env','w',encoding='utf-8').write(src)"
)

if not exist data mkdir data
echo [init] running database migration ...
"%PY%" -m alembic upgrade head
if errorlevel 1 ( echo [ERROR] migration failed & pause & exit /b 1 )

echo [init] seeding synthetic demo data (idempotent) ...
"%PY%" scripts\dev_seed_m2.py
if errorlevel 1 ( echo [ERROR] seed failed & pause & exit /b 1 )

rem ---------- launch backend window ----------
echo [run] starting backend at http://localhost:8000 (separate window)
start "M2-Backend-8000" cmd /k ""%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000"

rem ---------- launch frontend window ----------
cd /d "%ROOT%frontend"
if not exist node_modules (
  echo [init] installing frontend dependencies ...
  call npm install
)
echo [run] starting frontend at http://localhost:5173 (separate window)
start "M2-Frontend-5173" cmd /k npm run dev

echo.
echo Both services are starting in their own windows.
echo After the frontend window shows "Local ready":
echo   1. Open http://localhost:5173
echo   2. Press F12, paste the sessionStorage.setItem(...) line
echo      printed above by the seed script into the Console
echo   3. Refresh, then visit /courses/1/materials and /courses/1/search
echo.
echo You can close this window. Stop services by closing the two
echo service windows (M2-Backend-8000 / M2-Frontend-5173).
pause
