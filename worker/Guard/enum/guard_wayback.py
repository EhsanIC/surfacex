#!/usr/bin/env python3
import sys, os, re, urllib.parse, requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import *

def wayback(domain):
    cdx_url = "https://web.archive.org/cdx/search/cdx"
    params = {
        "url": f"*.{domain}",
        "fl": "original",
        "output": "txt"
    }

    try:
        resp = requests.get(cdx_url, params=params, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as e:
        logger.log(f"[ERROR] fetching Wayback data for '{domain}': {e}")
        return []  # return empty list to avoid TypeError

    hosts = set()
    for line in resp.text.splitlines():
        try:
            p = urllib.parse.urlparse(line)
            host = p.netloc.split(':')[0].lower()
            if re.search(rf'\.{re.escape(domain)}$', host, re.IGNORECASE):
                hosts.add(host)
        except Exception as e:
            logger.log(f"[WARN] failed parsing line: {line} -> {e}")
            continue

    res = sorted(hosts)
    res_num = len(res)
    logger.log(f"{colors.gray} done for {domain}, results: {res_num}{colors.reset}")
    return res



if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False

    if domain is False or domain == 1:
        logger.log(f"Usage: guard_wayback domain")
        sys.exit()
 
    program = Programs.objects(scopes=domain).first()

    if program:
        
        logger.log(f" running wayback module for '{domain}'")

        subs = wayback(domain)

        for sub in subs:
            upsert_subdomain(program.program_name, sub, "wayback")
        
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")
