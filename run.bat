@echo off
rem MechPulse AI - one-command launcher (double-click or run from cmd).
rem Delegates to run.ps1, which starts only the processes it owns.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
