#!/usr/bin/env python3
import sys, os, subprocess
import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'database')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import * 

def chaos(domain):
    API_KEY = config().get("chaos_projectdiscovery_api") #  replace with your actual ProjectDiscovery Chaos API key
    url = f"https://dns.projectdiscovery.io/dns/{domain}/subdomains"
    
    headers = {
        "Authorization": API_KEY,
        "Connection": "close",
        "User-Agent": "guard/1.0"
    }

    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()  # Throw an error for bad responses
        
        data = response.json()
        subdomains = data.get("subdomains", [])
        count = data.get("count", len(subdomains))  # fallback if count missing
        domain_name = data.get("domain", domain)

        # Return full FQDNs (ignore wildcard entries)
        logger.log(f"{colors.Beige223} find {colors.reset}{colors.Gold220}'{count}'{colors.reset}{colors.Beige223} subdomain for{colors.reset}{colors.Gold220} '{domain_name}'{colors.reset}")
        return [f"{sub}.{domain}" for sub in subdomains if sub and sub != "*"]

    except requests.exceptions.RequestException as e:
        logger.log(f"[!] Error fetching subdomains for {domain}: {e}")
        return []

if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else False

    if domain is False or domain == 1:
        logger.log(f"Usage: guard_chaos domain")
        sys.exit()
 
    program = Programs.objects(scopes=domain).first()

    if program:
        
        logger.log(f" running chaos module for '{domain}'")

        subs = chaos(domain)

        for sub in subs:
            upsert_subdomain(program.program_name, sub, "chaos")
        
    else:
        logger.log(f" scope for '{domain}' does not exist in guard")

