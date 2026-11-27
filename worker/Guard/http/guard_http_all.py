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

def httpx(subdomains_array, domain):

    for subdomain in subdomains_array:
        command = f"echo {subdomain} | httpx --silent --json --favicon --fhr --tech-detect --irh --include-chain --timeout 5 --retries 3 --threads 5 --rate-limit 4 --ports 443 --extract-fqdn -H 'User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:108.0) Gecko/20100101 Firefox/108.0' -H 'Referer: https://{subdomain}'"

        logger.log(f"{colors.gray} Executing httpx for: {colors.reset}{colors.Beige223}{subdomain}{colors.reset}")

        results = run_command_in_zsh(command)

        if not results:
            logger.log(f"{colors.Orange208} No HTTP(S) service detected for{colors.reset}: {subdomain}")
            continue

        json_obj = json.loads(results)

        upsert_http({
            "subdomain": subdomain,
            "scope": domain,
            "ips": json_obj.get('a', ''),
            "tech": json_obj.get('tech', ''),
            "title": json_obj.get('title', ''),
            "status_code": [json_obj.get('status_code')] if json_obj.get('status_code') else [], # not permit
            "headers": json_obj.get('header', ''),
            "url": json_obj.get('url'),
            "final_url": json_obj.get('final_url', ''),
            "favicon": json_obj.get('favicon', '')
        })

    return True

if __name__ == "__main__":
    programs = Programs.objects().all()

    for program in programs:
        for scope in program.scopes:
            domain = scope
            obj_lives = LiveSubdomains.objects(scope=domain)

            if obj_lives:
                logger.log(f"{colors.Gold220} running HTTPx module for{colors.reset}: '{domain}'")

                httpx([obj_live.subdomain for obj_live in obj_lives], domain)
            else:
                logger.log(f" domain '{domain}' does not exist in watchtower")
