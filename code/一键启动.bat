@echo off
rem Legal consult system launcher: QA engine (8090) + backend (8080) + frontend (5180).
rem Keep this file ASCII-only: cmd.exe misparses batch files that contain UTF-8/GBK text
rem when the console code page does not match the file encoding.
setlocal
cd /d "%~dp0"

rem Find a working Java 17+: JAVA_HOME first, then every java.exe on PATH
rem (a broken launcher such as a stale Oracle javapath entry is skipped).
set "JAVA_EXE="
if defined JAVA_HOME if exist "%JAVA_HOME%\bin\java.exe" set "JAVA_EXE=%JAVA_HOME%\bin\java.exe"
if not defined JAVA_EXE (
  for /f "delims=" %%J in ('where java 2^>nul') do (
    if not defined JAVA_EXE (
      "%%J" -version >nul 2>&1 && set "JAVA_EXE=%%J"
    )
  )
)
if not defined JAVA_EXE set "JAVA_EXE=java"
"%JAVA_EXE%" -version >nul 2>&1
if not "%errorlevel%"=="0" (
  echo Java not found or not working: "%JAVA_EXE%"
  echo Please install JDK 17 or later and set JAVA_HOME to its folder, then run this file again.
  pause
  exit /b 1
)
rem mvnw.cmd (first-run build) needs JAVA_HOME; derive it from the java.exe found above.
if not defined JAVA_HOME if not "%JAVA_EXE%"=="java" for %%I in ("%JAVA_EXE%") do set "JAVA_HOME=%%~dpI.."

echo [1/3] Starting QA engine on port 8090 ...
if not exist "qa-engine\.venv\Scripts\python.exe" (
  echo First run: creating Python venv and installing requirements, Python 3.10+ required ...
  start "QA-Engine-8090" cmd /k "cd /d qa-engine && python -m venv .venv && .venv\Scripts\python -m pip install -r requirements.txt && .venv\Scripts\python -m uvicorn service.app:app --host 127.0.0.1 --port 8090"
) else (
  start "QA-Engine-8090" cmd /k "cd /d qa-engine && .venv\Scripts\python -m uvicorn service.app:app --host 127.0.0.1 --port 8090"
)

echo [2/3] Starting backend on port 8080 ...
if not exist "legal-consult-server\target\legal-consult-server.jar" (
  echo First run: building backend jar, JDK 17+ required ...
  start "Backend-8080" cmd /k "cd /d legal-consult-server && mvnw.cmd -DskipTests package && "%JAVA_EXE%" -jar target\legal-consult-server.jar"
) else (
  start "Backend-8080" cmd /k "cd /d legal-consult-server && "%JAVA_EXE%" -jar target\legal-consult-server.jar"
)

echo [3/3] Starting frontend on port 5180 ...
if not exist "legal-consult-web\node_modules" (
  echo First run: installing frontend dependencies ...
  start "Frontend-5180" cmd /k "cd /d legal-consult-web && npm install && npm run dev"
) else (
  start "Frontend-5180" cmd /k "cd /d legal-consult-web && npm run dev"
)

echo Waiting for services to start ...
timeout /t 25 /nobreak >nul
start http://localhost:5180
echo Browser opened. Close the three console windows to stop the system.
endlocal
