#!/usr/bin/env python3
import sys, os, subprocess


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import * 
from config import config

def run_command_in_zsh(command):
    try:
        result = subprocess.run(["zsh", "-c", command], capture_output=True, text=True)

        if result.returncode != 0:
            logger.log("Error occurred:", result.stderr)
            return False

        return result.stdout.splitlines()
        # return result.stdout.strip()
    except subprocess.CalledProcessError as exc:
       logger.log("Status : FAIL", exc.returncode, exc.output)

if __name__ == "__main__":
    programs = Programs.objects.all()

    for program in programs:
        logger.log(f"{colors.LimeGreen46} lets go for{colors.reset}{colors.SeaGreen85} '{program.program_name}'{colors.reset}{colors.LimeGreen46} program...{colors.reset}") # LimeGreen46, SeaGreen85 color 
        scopes = program.scopes

        for scope in scopes:
            logger.log(f"{colors.Beige223} enumerating subdomains for {colors.reset}{colors.Gold220} '{scope}'{colors.reset}{colors.Beige223} domain...{colors.reset}") # Beige223, Gold220 color 

            enum_path = config().get('GUARD_DIR') + 'enum'
            run_command_in_zsh(f"python3 {enum_path}/guard_subfinder.py {scope}")
            run_command_in_zsh(f"python3 {enum_path}/guard_crtsh.py {scope}")
            run_command_in_zsh(f"python3 {enum_path}/guard_wayback.py {scope}")
            run_command_in_zsh(f"python3 {enum_path}/guard_virusetotal.py {scope}")
            run_command_in_zsh(f"python3 {enum_path}/guard_chaos.py {scope}") 
            # run_command_in_zsh(f"python3 {enum_path}/guard_enum_module.py {scope}")

