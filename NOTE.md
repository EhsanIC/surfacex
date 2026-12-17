- [ ] adding rate limit
- [ ] adding extra scan (active scan) dns, https, port
- [ ] adding catch
- [ ] custom enumration script . (chossing what provider to work , chose to what step get scan(subdomain , IP live check , port scan))
- [ ] get this ready to get online
- [ ] adding home page
- [ ] adding a domain to existing program
- [ ] fixing domain menu in queue page 
- [ ] fixing the status columns in queue page 


DNS (shuffledns + dnsx)	Wildcard filtering + resolve A records → "live" hosts with IPs	❌ Deferred. We store hostnames without DNS confirmation
HTTP (httpx --ports 443)	Status, title, tech, headers, URL, final URL, favicon	❌ Deferred. No HTTP probing
Nuclei	Run safe templates on stored HTTP URLs	❌ Deferred (we do plan to persist findings; Guard only sent them to Telegram)
Telegram alerts	Notify on new live subdomain, new HTTP service, and title/status/favicon changes	❌ Deferred. No notifications
Liveness/change tracking	"Online" = DNS-resolved; "web live" = 443 answered; diff vs last run	⚠️ Partial — we track new hostnames per scan, but have no live/service state



uv run uvicorn main:app --reload 
bun run dev
.\.venv\Scripts\python.exe main.py         # poll forever
.\.venv\Scripts\python.exe main.py --once  # claim one job, then exit

uv run uvicorn main:app --reload --reload-dir .


Check	What it tells you	Tool
DNS resolves	The name exists and points somewhere	dnsx / shuffledns
Port open	The IP answers on that port (e.g. 443)	naabu, nmap
HTTP responds	A web service is running	httpx

curl -fsSL https://bun.com/install | bash
~/.bun/bin/bun install -g --trust @opencode/cli
winget install -e --id Python.Python.3.13



~/.bun/bin/bun install -g --trust @opencode/cli
C:\Users\NvDAdmin\.bun\bin\opencode
C:\Users\NvDAdmin\.bun\bin\freebuff

another.net: No recently DNS-resolved hosts in scope; run DNS first. This HTTP job will complete with zero results.

powershell -c "irm bun.sh/install.ps1|iex"
C:\Users\NvDAdmin\.bun\bin\bun.exe install -g --trust @opencode/cli
gh auth login
C:\Users\NvDAdmin\.bun\bin\opencode

ok the next thing i want is the change the side bar , i want to chagne the Workspace to programs and add another of this and add the queue and jobs onther that 

#//
how is the flow of the app , the http run only on the url that have IP ? right ? and the port scan is the same thing right ?
and tell me how it work if the host don't have a ip ? what if the queue set for the just discovery and port scan ? it skip the dns step ? for now just tell me 

ok what you think about changing this http://localhost:3000/data?host=6442 to a modal that in center so it show more info 


i not open the ui but the api keep sending the request why ?
INFO:     127.0.0.1:52181 - "GET /data?limit=50&offset=0&view=live&search=acme.example HTTP/1.1" 200 OK
2026-12-13 11:41:20,746 INFO surfacex.timing: GET /data/counts 200 298.6 ms
INFO:     127.0.0.1:52188 - "GET /data/counts?search=acme.example HTTP/1.1" 200 OK
2026-12-13 11:41:20,903 INFO surfacex.timing: GET /data 200 457.3 ms
INFO:     127.0.0.1:52187 - "GET /data?limit=50&offset=0&view=live&search=acme.example HTTP/1.1" 200 OK
2026-12-13 11:41:36,085 INFO surfacex.timing: GET /data/counts 200 638.5 ms
INFO:     127.0.0.1:52255 - "GET /data/counts?search=acme.example HTTP/1.1" 200 OK
2026-12-13 11:41:36,971 INFO surfacex.timing: GET /data 200 1526.6 ms
INFO:     127.0.0.1:52254 - "GET /data?limit=50&offset=0&view=live&search=acme.example HTTP/1.1" 200 OK
2026-12-13 11:41:51,584 INFO surfacex.timing: GET /data/counts 200 1131.4 ms
INFO:     127.0.0.1:52261 - "GET /data/counts?search=acme.example HTTP/1.1" 200 OK
2026-12-13 11:41:52,149 INFO surfacex.timing: GET /data 200 1699.3 ms
INFO:     127.0.0.1:52260 - "GET /data?limit=50&offset=0&view=live&search=acme.example HTTP/1.1" 200 OK



read the md files in the road and tell what is next step ?

update the doc and make the plan for the next step , and also commit and push last changes . ask question if needed !

what you did for this part ? "Cheap extras only: TLS certificate info, screenshots, optional banner grab"

ok what the plan and tool for that ? 

just the tls is good for now forget the screen shot and Banner for now , make the plan for it "Search and filters across all data (tech, port, title, finding)"



for searching base of the port and etc we need a better UI to show the user it can do that stuff 
the new change button should be looking different for three other button next to it 

i want to add this app as a portfoliio project so recurter can come and see it and intract with it , for that remove the auth on panel , add a empty page for the landing(for now empty) , reset the database again and add add a lot of fake data for muchup(some part of this muckup data going to be on the landing page(maybe)) fake should be with real names like "ford bug bounty program" , "tesla company" , "sound cloud" "netflix" "proton vpn" and etc(anything make like it a real work)(related domains) , and i not going to run the worker ever so don't wory about it .  

hy remove the auth system to panel , and make the showing data more response in every page specall the list 

ok litsten , the change are greet , but the about the radar has still one more useless cercle inside it remove it that too . the glowing dots in radar are cool but add them in random place of cercle pls . 
remove this text "NINE SOURCES · NOTHING SENT TO THE TARGET" and remove this too "Passive recon.
Everything that changed." 
for this section "Passive recon in one place" remove the eyebrowe thing "About SurfaceX" and change the title too "About SurfaceX Passive recon" or something like that , commit and push

ok on the Scope control section , remove shild and x thing . 
and make the dot on the radar more random closer and fardhere the center and more random and when the radar line pass them insted of getting grey they disspier . and make the cetner orang on radar smaller , it make look better

ok , 1. the origan line on box 2 is don't go alway to right (line should get fill) and running tage , make a simple orang text .
2. the line that move on numbers , should be under the cercle numbers not on top of them , the line should be on top of gray line and under there cercle numbers 


you know what , the line moving on cercle is too much just remove it and that it push

hy sub my man (AI) , clone this project into a folder and read it 

ok , i want to you do some changes on ui for now , for now just change the html file in the desgin folder ,
remove the "Get in touch" section and build https://ai-social-automation.aura.build/ footer i also give you the a image of the section i want in design/footer.png
what you should do remove that part and add a cool footer , make sure it match rest of page 

hay can you give each component section a good space between eachothers ? any thing that standard


ok the design general of ui is done for now , but there is a issue . the shadcnui in dashbord is red with sharp angle element and design is orange with round agnle , you see ? we should make them look a like , i want the orang color but with the sharp angles , i want you change the our html file base of that and don't touch the real dashborad for now 

hy add the background footer pls to footer section and mabye move the pic a litel , and remove the usless parts of the footer , and aobout the round and eadge part that better to be round .
//======================================================================================================================

ok , now i want to you work on the mobil version , build another html next to this one , and make the mobil version on it same stuff but fix for mobile and in general response pls

it really good , but can you update the text content of the page speiccly on the box so it be more about the important stuff pls ? thing that are importnat and intersting about the project , the text shoudl match the visulal thing animation . push after getting done

then , footer still have too many uselless link , it  should be 1 for github repo . 2 for demo . 3 for my protfolio 4 . for my other website , oh add when you add the github link keep the github logo that atach to github rep too ____ i add link later but for now just add link

now footer is too empty , do redesign the element and one sigle github logo on the left is good enoght

under the link put the github repo , remove the extra text "Passive recon and change tracking for authorized security programs."