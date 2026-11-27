#!/usr/bin/env python3
import sys, os, subprocess
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import * 

def extract_subdomain_brute_force(file_path):

    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    
    seen = set()
    subs = []
    with p.open("r", encoding="utf-8", errors="ignore") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                continue

            if line in seen:
                continue
            seen.add(line)
            subs.append(line)
    return subs


if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False
    file_path = sys.argv[2] if len(sys.argv) > 1 else False
    brute_force_type = sys.argv[3] if len(sys.argv) > 1 else False

    if file_path is False or file_path == 1 and domain is False or domain == 1 or brute_force_type not in ("brute_force_static", "brute_force_dynamic"):
        logger.log(f"Usage: guard_subfinder domain file_path brute_force_static-brute_force_dynamic")
        sys.exit()
    
 
    program = Programs.objects(scopes=domain).first()

    if program:
        
        logger.log(f" extracting data from dns brute force for '{domain}'")

        subs = extract_subdomain_brute_force(file_path)
        # TODO: save in file
        # TODO: save in guard database

        for sub in subs:
            upsert_subdomain(program.program_name, sub, brute_force_type) #brute_force_static #brute_force_dynamic
        
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")

