import logging
import os
from datetime import datetime
from pathlib import Path

class V34Logger:
    def __init__(self, run_id: str = None, log_dir: str = "logs"):
        self.run_id = run_id or datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.log_dir / f"run_{self.run_id}.log"
        
        self.logger = logging.getLogger(f"v34_{self.run_id}")
        self.logger.setLevel(logging.INFO)
        
        # File Handler
        fh = logging.FileHandler(self.log_file, encoding='utf-8')
        fh.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)
        
        # Console Handler (Optional, keeps stdout clean if needed)
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        ch.setFormatter(formatter)
        self.logger.addHandler(ch)
        
        self.logger.info(f"Logger initialized. File: {self.log_file}")

    def info(self, msg):
        self.logger.info(msg)

    def warning(self, msg):
        self.logger.warning(msg)

    def error(self, msg):
        self.logger.error(msg)
        
    def critical(self, msg):
        self.logger.critical(msg)

# Singleton instance placeholder
_SCREENER_LOGGER = None

def get_logger(run_id=None):
    global _SCREENER_LOGGER
    if _SCREENER_LOGGER is None:
        _SCREENER_LOGGER = V34Logger(run_id)
    return _SCREENER_LOGGER
