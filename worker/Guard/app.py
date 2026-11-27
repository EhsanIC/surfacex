from flask import Flask, request , jsonify
import sys, os, subprocess
from datetime import timedelta


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'database')))

from db import * 


app = Flask(__name__)

@app.route('/')
def hello():
    user_input = request.args.get('input','')

    return f'you entered: {user_input}'

# get all programs in database
@app.route('/api/programs/all')
def all_programs():

    programs = Programs.objects().all()

    response = {}
    for program in programs:
        response[program.program_name] = {
            'scopes': program.scopes,
            'ooscopes': program.ooscopes,
            'config': program.config,
            'created_date': program.created_date
        }

    return response

# subdomain -----------------------------------------------------------------------------------------------------------------------------------


# get all subdomains
@app.route('/api/subdomains/all')
def all_subdomains():

    obj_subdomains = Subdomains.objects().all()

    response = ''
    for sub in obj_subdomains:
        response += f"{sub.subdomain}\n" # or </br>

    return response




# get subdomain of programs
@app.route('/api/programs/subdomains/<program>')
def subdomain_of_program(program):
    obj_subdomains = Subdomains.objects(program_name=program)
    
    if obj_subdomains:

        response = ''
        for obj_sub in obj_subdomains:
            response += f"{obj_sub.subdomain}\n" # or </br>

        return response

    else:
        return 'program not found' # add color

# get subdomain of domain
@app.route('/api/domains/subdomains/<domain>')
def subdomain_of_domain(domain):
    obj_subdomains = Subdomains.objects(scope=domain)
    
    if obj_subdomains:

        response = ''
        for obj_sub in obj_subdomains:
            response += f"{obj_sub.subdomain}\n" # or </br>

        return response

    else:
        return 'domain not found' # add color 

# TODO , give the json result
@app.route('/api/subdomains/<domain>/json')
def subdomain_json(domain):
    pass
    # obj_subdomains = Subdomains.objects(scope=domain)
    
    # response = ''
    # for obj_sub in obj_subdomains:
    #     response += f"{obj_sub.subdomain}</br>"

    # return response

# live ----------------------------------------------------------------------------------------------------------------------------------------

# '/api/lives/all'
@app.route('/api/lives/all')
def all_lives():

    twelve_four_hours_ago = datetime.utcnow() - timedelta(hours=24)

    obj_lives = LiveSubdomains.objects(last_update__gte=twelve_four_hours_ago).all()

    response = ''
    for live in obj_lives:
        response += f"{live.subdomain}\n" # or </br> 

    return response

# '/api/lives/fresh'
@app.route('/api/lives/fresh')
def all_lives_fresh():
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)

    obj_fresh_lives = LiveSubdomains.objects(created_date__gte=twenty_four_hours_ago)

    res_array = [f"{obj_fresh_live.subdomain}" for obj_fresh_live in obj_fresh_lives]
    return '\n'.join(res_array)

# '/api/lives/provider/<provider>'
# TODO IMPORTANT  : only last 24 hours lives (last_update=24)
@app.route('/api/lives/provider/<provider>')
def all_lives_provider(provider):

    twelve_four_hours_ago = datetime.utcnow() - timedelta(hours=24)

    obj_subs = Subdomains.objects(providers=[provider])

    resp = ''
    for sub in obj_subs:
        live = LiveSubdomains.objects(subdomain=sub.subdomain, last_update__gte=twelve_four_hours_ago).first()
        if live:
            resp += live.subdomain + "\n"

    return resp

# '/api/lives/domain/<domain>'
@app.route('/api/lives/domain/<domain>')
def all_lives_domain(domain):

    twelve_four_hours_ago = datetime.utcnow() - timedelta(hours=24)

    obj_subs = Subdomains.objects(scope=domain)


    resp = ''
    for sub in obj_subs:
        live = LiveSubdomains.objects(subdomain=sub.subdomain, last_update__gte=twelve_four_hours_ago).first()
        if live:
            resp += live.subdomain + "\n"

    return resp

# '/api/programs/lives/<program>'
@app.route('/api/lives/program/<program>')
def all_lives_program(program):

    twelve_four_hours_ago = datetime.utcnow() - timedelta(hours=24)

    obj_subs = Subdomains.objects(program_name=program)

    resp = ''
    for sub in obj_subs:
        live = LiveSubdomains.objects(subdomain=sub.subdomain, last_update__gte=twelve_four_hours_ago).first()
        if live:
            resp += live.subdomain + "\n"

    return resp

# http -----------------------------------------------------------------------------------------------------------------------------------------

# /api/http/all
@app.route('/api/http/all')
def all_http():
    twelve_hours_ago = datetime.now() - timedelta(hours=24)
    https_obj = http.objects(last_update__gte=twelve_hours_ago).all()

    response = ''
    for http_obj in https_obj:
        response += f"{http_obj.url}\n"

    return response

# '/api/http/fresh'
@app.route('/api/http/fresh')
def all_http_fresh():

    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)

    fresh_https = http.objects(created_date__gte=twenty_four_hours_ago)

    res_array = [f"{fresh_http.url}" for fresh_http in fresh_https]
    return '\n'.join(res_array)

# '/api/http/provider/[provider]'
@app.route('/api/http/provider/<provider>')
def all_http_provider(provider):
    twelve_hours_ago = datetime.now() - timedelta(hours=24)

    subs_obj = Subdomains.objects(providers=[provider])

    resp = ''
    for sub_obj in subs_obj:
        http = Http.objects(subdomain=sub_obj.subdomain, last_update__gte=twelve_hours_ago).first()
        if http:
            resp += f"{http.url}\n"

    return resp

# '/api/http/program/program'
@app.route('/api/http/provider/<program>')
def all_http_program(program):
    twelve_hours_ago = datetime.now() - timedelta(hours=24)

    subs_obj = Subdomains.objects(providers=program)

    resp = ''
    for sub_obj in subs_obj:
        http = Http.objects(subdomain=sub_obj.subdomain, last_update__gte=twelve_hours_ago).first()
        if http:
            resp += f"{http.url}\n"

    return resp


if __name__ == '__main__':
    app.run(debug=True)

