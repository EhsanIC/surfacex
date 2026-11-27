#!/usr/bin/env python3
import sys, os, requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import *

def virustotal(domain):
    API_KEY = config().get("virustotal_api")  #  store your VirusTotal API key in config
    url = "https://www.virustotal.com/vtapi/v2/domain/report"

    params = {
        "apikey": API_KEY,
        "domain": domain
    }

    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        return data.get("subdomains", [])  #  return only subdomains list

    except requests.exceptions.RequestException as e:
        logger.log(f"[!] Error fetching subdomains for {domain}: {e}")
        return []


if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False

    if domain is False or domain == 1:
        logger.log(f"Usage: guard_virustotal domain")
        sys.exit()
 
    program = Programs.objects(scopes=domain).first()

    if program:
        
        logger.log(f" running virustotal module for '{domain}'")

        subs = virustotal(domain)

        for sub in subs:
            upsert_subdomain(program.program_name, sub, "virustotal")
        
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")

