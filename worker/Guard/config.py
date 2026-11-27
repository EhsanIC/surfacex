# configuration, variables, etc
def config():
    return {
        'GUARD_DIR': '/home/katana/010011/Guard/',
        'TELEGRAM_TOKEN': "8494494722:AAFKX4Y_EnA6HxCsQo8KxBK_YgTjOE3tDEI",
        'CHAT_ID': "7976533921",
        'abuseipdb_api_key': "2e0a13296daea83dffa09b99e7d460663de3ed8c52de16c9361af280616e599675728ac74b303185",
        'virustotal_api': "62aa83d8411f8dd947036a411b54ba83ff7bc2956d4c8441d7f0c3d12c36171d",
        'chaos_projectdiscovery_api': "d029eb63-51ff-4a6e-87d4-3f344096a8f3",
        'debug_mode': True,
        'notify': False
        }

# virustotal_api useage
# curl https://www.virustotal.com/vtapi/v2/domain/report\?apikey\=62aa83d8411f8dd947036a411b54ba83ff7bc2956d4c8441d7f0c3d12c36171d\&domain\=time.ir

# d029eb63-51ff-4a6e-87d4-3f344096a8f3

# curl -X GET "https://dns.projectdiscovery.io/dns/time.ir/subdomains" \
#      -H "Authorization: d029eb63-51ff-4a6e-87d4-3f344096a8f3" \
#      -H "Connection: close"
# {"domain":"uber.com","subdomains":["*","*.cfe","1.dev",...],"count":9948}
# curl -X GET "https://dns.projectdiscovery.io/dns/time.ir/subdomains" \
#      -H "Authorization: d029eb63-51ff-4a6e-87d4-3f344096a8f3" \
#      -H "Connection: close"