#!/usr/bin/env python3
import sys, os, requests, json
import subprocess, json

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import *

import subprocess, json

def crtsh(domain):
    try:
        cmd = [
            "curl", "-s",
            f"https://crt.sh/?q=%25.{domain}&output=json"
        ]
        output = subprocess.check_output(cmd, text=True)

        data = json.loads(output)
    except subprocess.CalledProcessError as e:
        logger.log(f"[ERROR] curl failed: {e}")
        return []
    except json.JSONDecodeError:
        logger.log("[ERROR] Failed to parse crt.sh JSON")
        return []

    subdomains = set()
    for entry in data:
        for sub in entry.get("name_value", "").split("\n"):
            sub = sub.strip().lower().replace("*.", "")
            if sub:
                subdomains.add(sub)
    return sorted(subdomains)


if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False

    if domain is False or domain == 1:
        logger.log(f"Usage: guard_crtsh domain")
        sys.exit()
 
    program = Programs.objects(scopes=domain).first()

    if program:
        logger.log(f" running Crtsh module for '{domain}'")
        subs = crtsh(domain)

        for sub in subs:
            upsert_subdomain(program.program_name, sub, "crtsh")
        
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")


# crtsh() {
#   curl -s "https://crt.sh/?q=%25.$1&output=json" \
#     | jq -r '.[].name_value' \
#     | sed 's/\*\.//g' \
#     | tr '[:upper:]' '[:lower:]' \
#     | sort -u
# }