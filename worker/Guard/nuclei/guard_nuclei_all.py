#!/usr/bin/env python3
import sys, os, subprocess, tempfile, json

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import *  # keep your existing imports (Subdomains, colors, etc.)

def run_command_in_zsh(command):
    """Run command with zsh -c, return list of stdout lines or raise on fatal error."""
    result = subprocess.run(["zsh", "-c", command], capture_output=True, text=True)
    if result.returncode != 0:
        # return stderr as part of exception info
        raise RuntimeError(f"Command failed ({command!r}) exit={result.returncode}: {result.stderr.strip()}")
    return result.stdout

def nuclei(subdomains_array):

    for subdomain in subdomains_array:
        
        command = f"echo {subdomain} | nuclei -config {config().get('GUARD_DIR')}nuclei/config/public-config.yaml"

        logger.log(f"{colors.gray} Executing {colors.Gold220}NUCLEI{colors.reset}{colors.gray} for:{colors.reset} {colors.reset}{colors.Beige223}{subdomain}{colors.reset}")

        results = run_command_in_zsh(command)

        if results != '':
            send_telegram_message('{results}') # DEBUG here # FIX here


    return True

if __name__ == "__main__":
    https_obj = http.objects().all()

    if https_obj:
        logger.log(f" running NUCLEI module for all HTTP services")

        nuclei([http_obj.url for http_obj in https_obj])