#!/usr/bin/env python3
import os, json, glob, sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import upsert_program
from config import config

# Define the directory path
dir_path = config().get("GUARD_DIR") + 'programs'

# Scan for *.json files in the directory
json_files = glob.glob(os.path.join(dir_path, '*.json'))

# For each JSON file, read and parse it
for file_path in json_files:
    try:
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        upsert_program(data.get('program_name'), data.get('scopes'), data.get('ooscopes'), {})
    except json.JSONDecodeError as e:
        logger.log(f"Error parsing {file_path}: {e}")
    except FileNotFoundError:
        logger.log(f"File not found: {file_path}")
    except Exception as e:
        logger.log(f"Unexpected error with {file_path}: {e}")