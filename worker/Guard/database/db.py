from mongoengine import Document, StringField, DateTimeField, ListField, DictField , connect
from datetime import datetime
from config import config
import tldextract, requests,sys,os,requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'log')))
from logger import logger


# colors
class colors():
    gray = "\033[90m" #
    purple = "\033[35m" #
    BrightCyan96 = "\033[96m" #
    BrightBlue94 = "\033[94m" #
    BrightGreen92 = "\033[92m" # #
    Orange208 = "\033[38;5;208m" #
    Aqua51 = "\033[38;5;51m"
    BrightRed91 = "\033[91m"

    # red
    Red31 = "\033[31m"

    # green 
    LimeGreen46 = "\033[38;5;46m" #
    SpringGreen48 = "\033[38;5;48m"
    SeaGreen85 = "\033[38;5;85m" #

    # reset the color 
    reset  = "\033[0m"

    # new 
    Beige223 = "\033[38;5;223m"
    Gold220 = "\033[38;5;220m"

    # {colors.BrightGreen92} {colors.reset}



def get_domain_name(url):
    ext = tldextract.extract(url)
    return f"{ext.domain}.{ext.suffix}"




def send_telegram_message(message):
    if config().get('notify'):
        url = f"https://api.telegram.org/bot{config().get('TELEGRAM_TOKEN')}/sendMessage"
        payload = {
            "chat_id": config().get('CHAT_ID'),
            "text": message
        }
        response = requests.post(url, json=payload)
        
        if response.status_code == 200:
            logger.log("✅ Message sent successfully!")
        else:
            logger.log(f"❌ Failed to send message. Status code: {response.status_code}, response: {response.text}")



# Connect to MongoDB
connect(db='Guard', host='mongodb://127.0.0.1:27017/Guard')

class Programs(Document):
    program_name = StringField(required=True, unique=True)
    created_date = DateTimeField(default=datetime.utcnow)
    config = DictField()
    scopes = ListField(StringField(), default=list)
    ooscopes = ListField(StringField(), default=list)

    meta = {
    'indexes': [
        {'fields': ['program_name'], 'unique': True}   # unique index on program_name
    ]
}

class Subdomains(Document):
    program_name = StringField(required=True)
    subdomain = StringField(required=True)
    scope = StringField(required=True)
    providers = ListField(StringField())
    created_date = DateTimeField(default=datetime.utcnow)
    last_update = DateTimeField(default=datetime.utcnow)

    meta = {
        'indexes': [
            {'fields': ['program_name', 'subdomain'], 'unique': True}  # compound unique index one 'program_name' and 'subdomain'
    ]
}

# TODO : extend the model to store CNAME, TXT, etc
class LiveSubdomains(Document):
    program_name = StringField(required=True)
    subdomain = StringField(required=True)
    scope = StringField(required=True)
    ips = ListField(StringField())
    cdn = StringField()
    created_date = DateTimeField(default=datetime.now())
    last_update = DateTimeField(default=datetime.now())

    meta = {
        'indexes': [
            {'fields': ['program_name', 'subdomain'], 'unique': True} # compound unique index one 'program_name' and 'subdomain'
        ]
    } 

# TODO : extend the model to store CNAME, TXT, etc
class http(Document):
    program_name = StringField(required=True)
    subdomain = StringField(required=True)
    scope = StringField(required=True)
    ips = ListField(StringField())
    tech = ListField(StringField())
    title = StringField()
    status_code = ListField()
    headers = DictField()
    url = StringField()
    final_url = StringField()
    favicon = StringField()
    created_date = DateTimeField(default=datetime.now())
    last_update = DateTimeField(default=datetime.now())

    meta = {
        'indexes': [
            {'fields': ['program_name', 'subdomain'], 'unique': True} # compound unique index one 'program_name' and 'subdomain'
        ]
    } 



# ----------------------------------------------------------------------------------------------------------------------------------------


# Upsert Programs
def upsert_program(program_name, scopes, ooscopes, config):

    program = Programs.objects(program_name=program_name).first()

    if program:
        # Update existing program fields
        program.config = config
        program.scopes = scopes
        program.ooscope = ooscopes
        program.save()
        logger.log(f"{colors.LimeGreen46} Synced program{colors.reset}: {program.program_name}") # LimeGreen46 color 
    else:
        # Create new program
        new_program = Programs(
            program_name=program_name,
            created_date=datetime.now(),
            config=config,
            scopes=scopes,
            ooscopes=ooscopes
        )
        new_program.save()
        logger.log(f"{colors.BrightGreen92} Inserted new program{colors.reset}: {new_program.program_name}") # green color


# Check if subdomain exists; if not insert, if yes update providers
def upsert_subdomain(program_name, subdomain_name, provider):

    program = Programs.objects(program_name=program_name).first()

    if get_domain_name(subdomain_name) not in program.scopes or subdomain_name in program.ooscopes:
        logger.log(f"{colors.Orange208} subdomain is not in scope{colors.reset}: {subdomain_name}") # orang
        return True
    
    # TODO
    # check the subdomain is exists or not, filter: domain.tld

    existing = Subdomains.objects(program_name=program_name, subdomain=subdomain_name).first()
    
    if existing:
        if provider not  in existing.providers:
            existing.providers.append(provider)
            existing.last_update = datetime.now()
            existing.save()
            logger.log(f"{colors.BrightCyan96} Updated subdomain{colors.reset}: {subdomain_name}") # BrightCyan96
        else:
            # pass
            logger.log(f"{colors.BrightBlue94} No update needed for subdomain{colors.reset}: {subdomain_name}") # BrightBlue94
    else:
        new_subdomain = Subdomains(
            program_name=program_name,
            subdomain=subdomain_name,
            scope=get_domain_name(subdomain_name),
            providers=[provider],
            created_date=datetime.now(),
            last_update=datetime.now()
        )
        new_subdomain.save()
        logger.log(f"{colors.BrightGreen92} Inserted new subdomain{colors.reset}: {subdomain_name}") # BrightGreen92

# insert live subdomain
def upsert_lives(obj):

    program = Programs.objects(scopes=obj['domain']).first()

    existing = LiveSubdomains.objects(subdomain=obj['subdomain']).first()

    if existing:
        
        existing.ips.sort()
        obj['ips'].sort()

        if obj['ips'] != existing.ips:
            existing.ips = obj['ips']
            logger.log(f"{colors.BrightBlue94} Updated live subdomain:{colors.reset} {obj['subdomain']}") # BrightGreen92

        existing.last_update = datetime.now()
        existing.save()


    else:
        new_subdomain = LiveSubdomains(
        program_name=program.program_name,
        subdomain=obj["subdomain"],
        scope=obj["domain"],
        ips=obj["ips"],
        cdn='', # TODO check ips are behind the cdn , add {'cdn': 'name_of_cnd'} or {'cnd': True}
        created_date=datetime.now(),
        last_update=datetime.now()
        )
        new_subdomain.save()

        # notify telegram
        send_telegram_message(f"'{obj['subdomain']}' (fresh live) has been added to '{program.program_name}' program")


        logger.log(f"{colors.BrightGreen92} Inserted new Live subdomain{colors.reset}: {obj['subdomain']}") # BrightGreen92

# insert live subdomain
def upsert_http(obj):

    program = Programs.objects(scopes=obj['scope']).first()

    existing = http.objects(subdomain=obj['subdomain']).first()

    # already exited http service 
    if existing:

        if existing.title != obj['title']:
            send_telegram_message(f"'{obj['subdomain']}' title has been changed from '{existing.title}' to '{obj['title']}'")
            existing.title = obj['title']
            logger.log(f"{colors.BrightGreen92} changed title for subdomain{colors.reset}: {obj['subdomain']}") # BrightGreen92


        if existing.status_code != obj['status_code']:
            (f"'{obj['subdomain']}' status_code has been changed from '{existing.status_code}' to '{obj['status_code']}'")
            existing.status_code = obj['status_code']
            logger.log(f"{colors.BrightGreen92} changed status_code for subdomain{colors.reset}: {obj['subdomain']}") # BrightGreen92

        if existing.favicon != obj['favicon']:
            send_telegram_message(f"'{obj['subdomain']}' favicon has been changed from '{existing.favicon}' to '{obj['favicon']}'")
            existing.favicon = obj['favicon']
            logger.log(f"{colors.BrightGreen92} changed favicon for subdomain{colors.reset}: {obj['subdomain']}") # BrightGreen92


        existing.ips = obj['ips']
        existing.tech = obj['tech']
        existing.headers = obj['headers']
        existing.url = obj['url']
        existing.final_url = obj['final_url']
        existing.last_update = datetime.now()
        existing.save()
        logger.log(f"{colors.BrightBlue94} Updated http subdomain:{colors.reset} {obj['subdomain']}") # BrightGreen92

            
    else:
        new_http = http(
            program_name = program.program_name,
            subdomain    = obj['subdomain'],
            scope        = obj['scope'],
            ips          = obj['ips'],
            tech         = obj['tech'],
            title        = obj['title'],
            status_code  = obj['status_code'],
            headers      = obj['headers'],
            url          = obj['url'],
            final_url    = obj['final_url'],
            favicon      = obj['favicon'],
            created_date = datetime.now(),
            last_update  = datetime.now()
        )
        new_http.save()

        send_telegram_message(f"'{obj['subdomain']}' (fresh http) has been added to '{program.program_name}' program")

        logger.log(f"{colors.BrightGreen92} Inserted new http subdomain{colors.reset}: {obj['subdomain']}") # BrightGreen92

