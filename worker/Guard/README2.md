# watchtower
welcome to my watchtower, Guard :)

## zshrc configurations
add following lines to your `~/.zshrc` file:
```bash
alias guard_sync_programs="/home/katana/010011/Guard/programs/guard_sync_programs.py" # all
alias guard_subfinder="/home/katana/010011/Guard/enum/guard_subfinder.py"
alias guard_crtsh="/home/katana/010011/Guard/enum/guard_crtsh.py"
alias guard_abuseipdb="/home/katana/010011/Guard/enum/guard_c99.py"
alias guard_abuseipdb="/home/katana/010011/Guard/enum/guard_virusetotal.py"
alias guard_abuseipdb="/home/katana/010011/Guard/enum/guard_chaos.py"
alias guard_abuseipdb="/home/katana/010011/Guard/enum/guard_wayback.py"
alias guard_enum_all="/home/katana/010011/Guard/enum/guard_enum_all.py" # all
alias guard_ns="/home/katana/010011/Guard/ns/guard_ns.py"
alias guard_ns="/home/katana/010011/Guard/ns/guard_brute.py"
alias guard_ns_all="/home/katana/010011/Guard/ns/guard_ns_all.py" # all
alias guard_http="/home/katana/010011/Guard/http/guard_http.py"
alias guard_http_all="/home/katana/010011/Guard/http/guard_http_all.py" # all
alias guard_nuclei_all="/home/katana/010011/Guard/nuclei/guard_nuclei_all.py"

```

guard_abuseipdb

## zshenv configurations
add following lines to your `~/.zshenv` file:
```bash
# crt.sh
crtsh() {
  curl -s "https://crt.sh/?q=%25.$1&output=json" \
    | jq -r '.[].name_value' \
    | sed 's/\*\.//g' \
    | tr '[:upper:]' '[:lower:]' \
    | sort -u
}
```

## functions
Guard_sync_progams
// insert or update new data to the data form json file in *programs* folder

guard_subfinder
// run a subfinder on given domain

guard_crtsh
// run a custom bash function on given domain

guard_enum_all
// run all enumeration method for all program and scopes 

## tools
subfinder
crtsh custom function

## Dependencies
Flask
mongoengine
pymongo
dnspython
tldextract

## final
guard_enum_all
guard_name_resolution_all
guard_http_all
guard_nuclei_all

## provider 
chaoes 
subfinder # added
chrsh     # added
wayback
abuseipdb

## setup the guard
1. inside of database folder `docker compose up -d` 
2. modify `config.py` and put your own directory 
3. configure zsh alias variables