#!/usr/bin/env python3
import sys, os, json
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import *

def c99(file_path):
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    
    seen = set()
    subs = []

    with p.open("r", encoding="utf-8", errors="ignore") as fh:
        try:
            data = json.load(fh)  #  Load JSON file
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON file: {e}")
        
        for entry in data:
            sub = entry.get("subdomain")
            if not sub or sub in seen:
                continue
            seen.add(sub)
            subs.append(sub)
    
    return subs


if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False
    file_path = sys.argv[2] if len(sys.argv) > 1 else False

    if domain is False or domain == 1 or file_path is False or file_path == 1:
        logger.log(f"Usage: guard_c99 domain file_path")
        sys.exit()
    
    program = Programs.objects(scopes=domain).first()

    if program:
        logger.log(f" extracting data from c99 json for '{domain}'")
        subs = c99(file_path)

        for sub in subs:
            upsert_subdomain(program.program_name, sub, "c99")
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")
