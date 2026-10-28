"""
EcoRank Backend Server Launcher
Auto-loads models (trains automatically if missing) and launches FastAPI application.
"""
import sys
import os
import logging
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

def main():
    os.chdir(BACKEND_DIR)
    logger.info("🚀 Initializing EcoRank FastAPI Backend...")
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)

if __name__ == '__main__':
    main()
