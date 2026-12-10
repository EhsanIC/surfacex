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
