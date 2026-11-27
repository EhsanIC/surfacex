#!/usr/bin/env python3
import os
from pathlib import Path  # ✅ Missing import
from datetime import datetime
from config import config  # Assuming your config() returns a dict with dev_mod
import re

class colors():
    purple = "\033[35m" 
    reset  = "\033[0m"

def currents_time():
    return f"{colors.purple}{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}{colors.reset}"

ANSI_ESCAPE = re.compile(r'\x1B\[[0-?]*[ -/]*[@-~]')

class Logger:
    def __init__(self):
        self.dev_mode = config().get("debug_mode", True)
        self.log_folder = Path(__file__).parent / "logs"
        self.log_folder.mkdir(parents=True, exist_ok=True)
        self.log_file = self._get_log_file()

    def _get_log_file(self):
        date_str = datetime.now().strftime("%Y-%m-%d")
        return self.log_folder / f"{date_str}.log"

    def log(self, message):
        timestamped_msg = f"[{currents_time()}]{message}"
        
        if self.dev_mode:
            print(timestamped_msg)
        else:
            # Strip ANSI color codes before writing to file
            clean_msg = ANSI_ESCAPE.sub('', timestamped_msg)
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write(clean_msg + "\n")


# Create a global logger instance
logger = Logger()
