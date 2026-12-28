@echo off
rem Butterfly (the Start menu entry): start the bundled brain in its own window
rem unless one already answers, then ask for tasks and run each one with the
rem Windows client in its default mode, dry-run: nothing is clicked or typed.
rem No program of its own: cmd.exe runs this, and the brain runs through
rem butterfly-brain.cmd (python.exe -I -B).
setlocal EnableExtensions DisableDelayedExpansion
title Butterfly
set "HERE=%~dp0"
set "CLIENT=%HERE%bin\butterfly-windows.exe"

echo Windows preview: Butterfly plans each task and shows what it would do.
echo It does not click or type yet.
echo.

rem Is a brain answering? --fake: fake backends, so the check installs no
rem input hooks and captures nothing from the screen; without --text it only
rem connects, and exits 0 when the brain answers and 1 when none does. Any
rem other code (2, 4 and up, or negative when Windows cannot load or stops the
rem client) means the client itself failed: stop and say so, never "ready".
rem An ERRORLEVEL variable in the environment would hide the real code.
set "ERRORLEVEL="
rem The owner token of the brain this launcher starts (below). One left in
rem the environment from elsewhere would make the client refuse every brain.
set "BUTTERFLY_OWNER_TOKEN="
set "BUTTERFLY_OWNER_BRAIN="
if not exist "%CLIENT%" goto no_client
"%CLIENT%" --fake >nul 2>&1
set "CODE=%errorlevel%"
if "%CODE%"=="0" goto ready
rem 3: another Butterfly's brain answers and serves only the Butterfly that
rem started it. A second brain could not get the port: say so instead.
if "%CODE%"=="3" goto other_butterfly
if not "%CODE%"=="1" goto client_failed
rem No brain answers: start one, but only when its files are there. A brain
rem that already answers needs none of them.
set "MISSING=%HERE%butterfly-brain.cmd"
if not exist "%MISSING%" goto missing
set "MISSING=%HERE%brain\python\python.exe"
if not exist "%MISSING%" goto missing
rem A fresh 32-byte owner token for the brain started here. The brain reads
rem it once (BUTTERFLY_OWNER_TOKEN) and every client run below proves it holds
rem the same token and checks the brain's answer before anything is sent, so
rem a program that only holds the port gets nothing (same handshake as the
rem Mac app). The check below waits for that proof, not for any reply.
for /f "delims=" %%t in ('call "%MISSING%" -I -B -c "import secrets; print(secrets.token_hex(32))"') do set "BUTTERFLY_OWNER_TOKEN=%%t"
if not defined BUTTERFLY_OWNER_TOKEN goto no_token
set "BUTTERFLY_OWNER_BRAIN=ws://127.0.0.1:8765/v1/session"
echo Starting the Butterfly brain in its own window...
rem --only-named-hosted: a key in the environment alone never picks a hosted
rem safety checker or speech-to-text (as the client's own brain start).
start "Butterfly brain" /min "%HERE%butterfly-brain.cmd" --only-named-hosted
for /l %%i in (1,1,60) do (
  timeout /t 1 /nobreak >nul
  "%CLIENT%" --fake >nul 2>&1 && goto ready
)
echo The brain did not answer within a minute. Open the "Butterfly brain"
echo window on the taskbar to see why.
pause
exit /b 1

:other_butterfly
echo Butterfly is already running: its brain serves only the Butterfly that
echo started it. Close the "Butterfly brain" window on the taskbar (and the
echo other Butterfly window), then start Butterfly again.
goto stop

:no_token
echo Butterfly cannot start its brain: the bundled Python made no owner token:
echo   "%MISSING%"
echo Reinstall Butterfly to put it back.
goto stop

:no_client
echo Butterfly cannot start: the Windows client is missing:
echo   "%CLIENT%"
echo Reinstall Butterfly to put it back.
goto stop

:client_failed
echo Butterfly cannot start: the Windows client exited with code %CODE%:
echo   "%CLIENT%"
echo Run that file in a terminal to see the error, or reinstall Butterfly.
goto stop

:missing
echo Butterfly cannot start its brain: this file is missing:
echo   "%MISSING%"
echo Reinstall Butterfly to put it back.
goto stop

:stop
pause
exit /b 1

:ready
echo Butterfly is ready. Esc twice stops a task.
echo The brain keeps running in its own window; close that window to stop it.
echo.

rem Use the installed task window when present. The console remains available
rem for troubleshooting and for older installations without the app icon.
if defined BUTTERFLY_CONSOLE goto ask
if not exist "%HERE%Butterfly.ico" goto ask
"%CLIENT%" --panel
if not errorlevel 1 exit /b 0
echo The task window did not open. Continuing in this console.

:ask
set "TASK="
set /p "TASK=What should Butterfly do? "
if not defined TASK goto ask
rem Delayed expansion keeps & | < > ^ in the task as text; quotes are dropped
rem so the task stays one argument.
setlocal EnableDelayedExpansion
set "TASK=!TASK:"=!"
"!CLIENT!" --text "!TASK!"
endlocal
echo.
goto ask
