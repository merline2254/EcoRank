@echo off
echo ========================================================
echo   EcoRank Recommender System - Single Command Launcher  
echo ========================================================
echo Starting FastAPI Backend and Svelte Frontend...
cd /d "%~dp0"
npm run dev:all
pause
