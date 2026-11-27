#!/usr/bin/env python3
import sys, os, subprocess


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import * 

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

def subfinder(domain):

    command = f"subfinder -d {domain} -all"
    logger.log(f"{colors.gray}Executing commands: {command}{colors.reset}")
    res = run_command_in_zsh(command)

    res_num = len(res) if res else 0
    logger.log(f"{colors.gray}done for {domain}, results: {res_num}{colors.reset}")

    return res

if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False

    if domain is False or domain == 1:
        logger.log(f" Usage: guard_subfinder domain")
        sys.exit()
 
    program = Programs.objects(scopes=domain).first()

    if program:
        
        logger.log(f" running Subfinder module for '{domain}'")

        subs = subfinder(domain)
        # TODO: save in file
        # TODO: save in guard database

        for sub in subs:
            upsert_subdomain(program.program_name, sub, "subfinder")
        
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")

