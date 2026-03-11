@echo off
title Stop Polymath Pro
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0PolymathPro.ps1" -Mode Stop
