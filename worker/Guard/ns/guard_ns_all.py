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
    return result.stdout.splitlines()

def dnsx_via_shuffledns(subdomain_array, domain,
                        shuffledns_bin="shuffledns",
                        massdns_bin=None,
                        dnsx_bin="dnsx"):
    """
    1) Run shuffledns to filter wildcards and get only live hostnames (JSONL).
    2) Run dnsx on those live hostnames to get A records (JSON).
    Returns list of dicts: {"host": ..., "a": [ ... ]}.
    """

    # Hardcoded resolvers
    hardcoded_resolvers = "8.8.4.4,129.250.35.251,208.67.222.222"

    if massdns_bin is None:
        massdns_bin = subprocess.run(["which", "massdns"], capture_output=True, text=True).stdout.strip() or "massdns"

    with tempfile.NamedTemporaryFile(delete=False, mode="w") as tmp_subs:
        for s in subdomain_array:
            tmp_subs.write(s.strip() + "\n")
        tmp_subs_path = tmp_subs.name

    # Run shuffledns
    shuffledns_cmd = (
        f"{shuffledns_bin} -list {tmp_subs_path} -d {domain} "
        f"-r ~/.resolvers -m {massdns_bin} -mode resolve -silent -j"
    )
    logger.log(f" {colors.gray}Running shuffledns for wildcard filtering on domain: {colors.BrightGreen92}{domain}{colors.reset}")
    shuffled_out_lines = run_command_in_zsh(shuffledns_cmd)

    hosts = []
    for line in shuffled_out_lines:
        try:
            obj = json.loads(line)
            host = obj.get("hostname")
            if host:
                hosts.append(host.strip().rstrip("."))
        except Exception as e:
            logger.log(f" {colors.Red31}[!] Error parsing shuffledns output: {e}{colors.reset}")
            continue

    unique_hosts = sorted(set(hosts))
    if not unique_hosts:
        logger.log(f" {colors.Red31}[!] No live subdomains found by shuffledns.{colors.reset}")
        return []

    with tempfile.NamedTemporaryFile(delete=False, mode="w") as tmp_live:
        for h in unique_hosts:
            tmp_live.write(h + "\n")
        tmp_live_path = tmp_live.name

    # Run dnsx
    dnsx_cmd = f"{dnsx_bin} -l {tmp_live_path} -silent -resp -json -r {hardcoded_resolvers}"
    logger.log(f" {colors.gray}Running dnsx to resolve A records for {colors.BrightGreen92}{len(unique_hosts)} subdomains{colors.reset}...")
    dnsx_out_lines = run_command_in_zsh(dnsx_cmd)

    results = []
    for line in dnsx_out_lines:
        try:
            obj = json.loads(line)
            host = obj.get("host")
            a_records = obj.get("a") or []
            if host:
                results.append({"host": host, "a": a_records})
        except Exception as e:
            logger.log(f" {colors.Red31}[!] Error parsing dnsx output: {e}{colors.reset}")
            continue

    # Insert into DB
    for obj in results:
        try:
            upsert_lives({
                "subdomain": obj.get("host"),
                "domain": domain,
                "ips": obj.get("a")
            })
        except Exception as e:
            logger.log(f" {colors.Orange208}[!] DB insert error for {obj.get('host')}: {e}{colors.reset}")

    # cleanup
    for path in (tmp_subs_path, tmp_live_path):
        try:
            os.unlink(path)
        except:
            pass

    # return results
    return True




if __name__ == "__main__":


    programs = Programs.objects().all()

    for program in programs:
        for scope in program.scopes:

            obj_subs = Subdomains.objects(scope=scope)
            subs = [obj_sub.subdomain for obj_sub in obj_subs]

            results = dnsx_via_shuffledns(subs, scope)
    # subs = [obj_sub.subdomain for obj_sub in obj_subs]

    # results = dnsx_via_shuffledns(subs, domain)
    # log(json.dumps(results, indent=2)) # print the output


