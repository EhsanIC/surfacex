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

hy about the design of queue page i add a new design file i want something like that , don't chage the color or compoent of our project , build something like the design i give , insted chagne tabs for differetn stage i just  selete the items and then add them  to job base of the button 


~/.bun/bin/bun install -g --trust @opencode/cli
C:\Users\NvDAdmin\.bun\bin\opencode
C:\Users\NvDAdmin\.bun\bin\freebuff

another.net: No recently DNS-resolved hosts in scope; run DNS first. This HTTP job will complete with zero results.

powershell -c "irm bun.sh/install.ps1|iex"
C:\Users\NvDAdmin\.bun\bin\bun.exe install -g --trust @opencode/cli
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

