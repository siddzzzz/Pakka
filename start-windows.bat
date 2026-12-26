@echo off
title Pakka - Ambient Hinglish Commitment Agent
echo Starting Pakka backend on http://localhost:8765 ...
start "Pakka API (8765)" cmd /k "uvicorn backend.main:app --reload --port 8765"

echo Starting Pakka frontend on http://localhost:5199 ...
start "Pakka UI (5199)" cmd /k "cd frontend && npm.cmd run dev"

timeout /t 3 /nobreak >nul
start http://localhost:5199
