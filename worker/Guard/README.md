# Guard

Guard is a subdomain enumeration and management tool for security research. It syncs program scopes from JSON files, enumerates subdomains with `subfinder` and `crt.sh`, and stores everything in MongoDB.

## ✨ Features

- Sync programs and their scopes from JSON files
- Enumerate subdomains with `subfinder` and `crt.sh`
- Store programs and discovered subdomains in MongoDB through `mongoengine`
- Small Flask web interface for basic interaction
- Shell aliases so each step runs as a single command
<!-- verify: add nuclei scanning, DNS (ns/), or HTTP probing (http/) if they work -->

## 🚀 Quick start

Requires Python, Docker (for MongoDB), `jq`, and [`subfinder`](https://github.com/projectdiscovery/subfinder).

```bash
git clone https://github.com/EhsanIC/Guard
cd Guard
pip install -r requirements.txt
```

Start MongoDB with the compose file in `database/`:

```bash
cd database
docker compose up -d
```

Add the aliases to `~/.zshrc`:

```bash
alias guard_sync_programs="/path/to/Guard/programs/guard_sync_programs.py"
alias guard_subfinder="/path/to/Guard/enum/guard_subfinder.py"
alias guard_crtsh="/path/to/Guard/enum/guard_crtsh.py"
```

Add the `crtsh` helper to `~/.zshenv`:

```bash
crtsh() {
  curl -s "https://crt.sh/?q=%25.$1&output=json" \
    | jq -r '.[].name_value' \
    | sed 's/\*\.//g' \
    | tr '[:upper:]' '[:lower:]' \
    | sort -u
}
```

## 🧭 Usage

```bash
guard_sync_programs          # load programs and scopes from JSON into MongoDB
guard_subfinder domain.com   # enumerate with subfinder
guard_crtsh domain.com       # enumerate with crt.sh
python app.py                # start the Flask interface
```

## ⚙️ How it works

**Programs.** `programs/` reads JSON files that describe each program and its in-scope domains, and saves them as documents in MongoDB.

**Enumeration.** `enum/` runs `subfinder` and the `crt.sh` lookup for a domain, cleans and de-duplicates the results, and stores each subdomain under its program.

**Storage.** `database/` holds the `mongoengine` models and the Docker setup for MongoDB, so every tool writes to one shared store.

**Interface.** `app.py` serves a Flask app on top of the same database.

<!-- verify: describe nuclei/, ns/, http/, log/, colors/ in one line each -->

## 🗂️ Project structure

```
Guard/
├── app.py            # Flask web interface
├── config.py         # Configuration (database connection, paths)
├── guard.sh          # Shell helper
├── programs/         # Program sync from JSON
├── enum/             # Subdomain enumeration (subfinder, crt.sh)
├── database/         # MongoDB models and docker-compose
├── nuclei/           # <!-- verify -->
├── ns/               # <!-- verify -->
├── http/             # <!-- verify -->
├── log/              # Logging
├── colors/           # Terminal colors
├── test/             # Tests
└── requirements.txt
```

## 📦 Dependencies

Flask, mongoengine, pymongo, dnspython, tldextract

## ⚠️ Responsible use

This project is for research purposes only. Use it only on programs and domains you are authorized to test, and follow each program's scope and rules.

## ✍️ Authorship

Guard is completely handmade, written without AI.
