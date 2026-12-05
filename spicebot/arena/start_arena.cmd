@echo off
rem Spice Arena: starts the arena web app (and opens the browser). Run from anywhere.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Creez mediul Python cu uv...
  uv sync || (echo Instaleaza uv: https://docs.astral.sh/uv/ & pause & exit /b 1)
)
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m arena.server %*
