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

another.net: No recently DNS-resolved hosts in scope; run DNS first. This HTTP job will complete with zero results.


INFO:     Waiting for application startup.
2026-12-13 02:49:06,452 WARNING psycopg.pool: couldn't stop thread 'surfacex-api-worker-0' within 5.0 seconds
ERROR:    Traceback (most recent call last):
  File "C:\010011\projects\surfacex\api\.venv\Lib\site-packages\starlette\routing.py", line 661, in lifespan
    async with self.lifespan_context(app) as maybe_state:
               ~~~~~~~~~~~~~~~~~~~~~^^^^^
  File "C:\Users\KATANA\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\Lib\contextlib.py", line 214, in __aenter__
    return await anext(self.gen)
           ^^^^^^^^^^^^^^^^^^^^^
  File "C:\010011\projects\surfacex\api\.venv\Lib\site-packages\fastapi\routing.py", line 257, in merged_lifespan
    async with original_context(app) as maybe_original_state:
               ~~~~~~~~~~~~~~~~^^^^^
  File "C:\Users\KATANA\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\Lib\contextlib.py", line 214, in __aenter__
    return await anext(self.gen)
           ^^^^^^^^^^^^^^^^^^^^^
  File "C:\010011\projects\surfacex\api\.venv\Lib\site-packages\fastapi\routing.py", line 257, in merged_lifespan
    async with original_context(app) as maybe_original_state:
               ~~~~~~~~~~~~~~~~^^^^^
  File "C:\Users\KATANA\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\Lib\contextlib.py", line 214, in __aenter__
    return await anext(self.gen)
           ^^^^^^^^^^^^^^^^^^^^^
  File "C:\010011\projects\surfacex\api\.venv\Lib\site-packages\fastapi\routing.py", line 257, in merged_lifespan
    async with original_context(app) as maybe_original_state:
               ~~~~~~~~~~~~~~~~^^^^^
  File "C:\Users\KATANA\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\Lib\contextlib.py", line 214, in __aenter__
    return await anext(self.gen)
           ^^^^^^^^^^^^^^^^^^^^^
  File "C:\010011\projects\surfacex\api\main.py", line 25, in lifespan
    open_pool()
    ~~~~~~~~~^^
  File "C:\010011\projects\surfacex\api\db\pool.py", line 64, in open_pool
    pool.open(wait=True, timeout=timeout)
    ~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\010011\projects\surfacex\api\.venv\Lib\site-packages\psycopg_pool\pool.py", line 397, in open
    self.wait(timeout=timeout)
    ~~~~~~~~~^^^^^^^^^^^^^^^^^
  File "C:\010011\projects\surfacex\api\.venv\Lib\site-packages\psycopg_pool\pool.py", line 163, in wait
    raise PoolTimeout(f"pool initialization incomplete after {timeout} sec")
psycopg_pool.PoolTimeout: pool initialization incomplete after 30 sec

ERROR:    Application startup failed. Exiting. 