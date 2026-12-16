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
//======================================================================================================================
hy clone this project http://github.com/ehsanIC/surfacex , and i give you some file in the design folder and i want to you create a good landing page , here is a propt for it (but still do what you think is best) (use our own design system as possible) -> 

Design a single-page portfolio case study for a personal project called SurfaceX, an attack surface scanner for authorized security programs. This is not a product page. No pricing, testimonials, fake stats, or "trusted by" logos. It should show how I think and build.

Style: dark, technical, minimal. Background #030303, accent orange #FF5F1F, muted gray #a3a3a3. Fonts: Orbitron for the hero headline, Sarpanch for everything else. Sharp corners, thin 1px borders, no gradients except a dark overlay on the hero. Use one orange accent moment per section at most.

Hero: full-bleed background image (placeholder slot I will fill) with a dark overlay. Headline: "See your whole surface. Touch it as little as possible." One-line description, a small "Personal project" tag, and two buttons: "View on GitHub" and "Watch demo".

Sections, in order:
1. Demo: large screenshot frame of the dashboard (placeholder) plus a 30 to 60 second video slot. Add two smaller screenshots for change tracking and search.
2. The idea: 2 to 3 sentences on why I built it. Most recon tools are fast, noisy scripts; I wanted a small, controlled system that keeps results organized over time.
3. Architecture: diagram of Dashboard (Next.js) -> API (FastAPI + Postgres) <- Worker (Python, my machine). One short note: the worker only makes outbound HTTPS calls and never holds database credentials.
4. Safety by design: 5 short items: scope checks on every result, opt-in active stages, low rate limits, ports need double authorization, full audit log.
5. Pipeline: 5 steps (Subdomains, DNS, HTTP probing, Ports, Vulnerabilities) with a label under each showing what it touches: third-party sources only, DNS servers only, target (rate limited), target (opt-in), target (opt-in, coming soon).
6. Engineering decisions: 3 to 4 short notes, e.g. only an explicit NXDOMAIN marks a host unresolved, redirects are followed only on the same host so scans never leave scope, three separate timestamps for seen/resolved/checked.
7. Tech stack: Next.js, TypeScript, Tailwind, shadcn/ui, FastAPI, PostgreSQL, Python, dnsx, httpx, naabu, Nuclei.
8. Search syntax: a small code-style box showing example queries like tech:wordpress port:443 new:7d.
9. Roadmap: shipped vs planned, two columns.
10. Footer: GitHub, LinkedIn, email, and one line: "For security testing you are authorized to perform."

Layout: left-aligned text, max width 1200px, generous spacing, responsive down to mobile. Plain sentence-case headings, no all-caps eyebrow labels above every heading, no emoji, no numbered markers except on the pipeline steps. Keep copy short and concrete.


the change are not good at all , forget and remove them  , i want exacly the landing page html as our page but change component , don't rebuild thing just use landing_page . after getting don commit and push


ok i add a new file SurfaceX Landing Page - SurfaceX portfolio page.hmtl , i want to rebuil the landing page by this with this prompt -> 
Build a single-page portfolio case study for my project SurfaceX (an attack surface scanner) using Next.js, TypeScript and Tailwind. Match the attached design exactly: dark #030303 background, orange accent #FF5F1F, muted gray #a3a3a3, Orbitron for the hero headline and Sarpanch for everything else, sharp corners, 1px #232323 borders.

BACKGROUND (the most important part). Make one continuous background out of two layers:
1. Hero image: use hero_section_background.jpg as a full-width layer, 900px tall, positioned "60% 40%" with cover. On top of it add two gradients: a left-to-right one (rgba(3,3,3,.85) to transparent) so the headline stays readable, and a top-to-bottom one that fades to #030303 at the bottom so the image dissolves into the page.
2. Particle field: a fixed, full-viewport Three.js canvas (z-index 0, pointer-events none) behind all content, with about 12,000 orange points (PointsMaterial, size 1.5, additive blending, opacity .6, color #FF5F1F, FogExp2). It must render ABOVE the hero image and BELOW the text, so the particles appear to float inside the glow.
Scroll behavior: map scroll progress to camera z (600 to 150) and a slow rotation of the point cloud; lerp the progress (0.05) for smoothness. Fade particle opacity down toward the bottom of the page so the lower sections stay readable. Respect prefers-reduced-motion (no rotation, no scroll mapping). Dynamically import Three.js on the client only.

PAGE: sections in this order: hero (Personal project tag, headline "See your whole surface. Touch it as little as possible.", one paragraph, buttons View on GitHub and Watch demo), dashboard (large 16:8 media slot plus two 16:9 slots), why I built it plus a 3-box architecture diagram (Dashboard, API, Worker), safe by design (5 cards) and a 5-step pipeline strip, engineering decisions (3 cards), stack chips, a monospace search-syntax box, roadmap (Shipped, Next), footer.

Rules: container max-width 1200px with 64px side padding, collapsing to a single column below 768px. Cards are bg rgba(10,10,10,.8) with a 1px border. Use real <a> and <button> elements, 44px minimum tap targets, visible focus outlines, and text contrast of at least 4.5:1. Keep copy short; no pricing, testimonials, or fake stats. Replace media slots with next/image placeholders I can swap later.

the related file are in the design folder , the compnent i want to you change are the "Passive recon in one place" and "Built-in safety and search" parts and here is a prompt for it -> 
I already have a dark-mode landing page (the SurfaceX Portfolio page). 

I want you to add two new premium sections inspired by the Umbra Agency template. These sections should feel high-end, minimal, and modern. Match the existing dark aesthetic of my page (near-black backgrounds, subtle borders, clean typography).

### Section 1: Feature Cards Grid (4 cards)

Create a section with a 2x2 grid of large rounded cards on a pure black / very dark background.

Each card contains:
- A soft isometric line illustration (thin white/gray strokes on dark background)
- A bold white title
- A short muted description underneath

Here are the exact cards:

1. **The centred hero**
   Illustration: Browser window floating in space with a vertical line and a small rectangle above it (like a centered hero layout).
   Description: "One sentence, two buttons, dead centre. Forty times out of forty."

2. **Three feature cards**
   Illustration: Three cubes connected to a central node with thin lines (like a hierarchy diagram).
   Description: "Thin outlined icons, equal widths, and not one decision about hierarchy."

3. **The colour wash**
   Illustration: A browser window with a soft glowing violet/purple haze near the top and a small light source.
   Description: "A violet haze near the top, doing no work at all."

4. **Forty sites, one layout**
   Illustration: Multiple overlapping browser windows stacked in perspective (like a fan of pages).
   Description: "Ten studios, ten price points, and a client who cannot tell them apart until the invoice arrives."

Design requirements:
- Cards should have subtle border (1px solid #222 or similar)
- Soft rounded corners (16–24px)
- Equal height cards
- Generous padding
- Very subtle hover effect (slight lift + border brightness)
- The illustrations should feel clean, technical, and isometric (not cartoonish)

### Section 2: "One system. Everywhere you work." Diagram

Create a full-width dark section with a central glowing circular logo (a metallic/silver "U" or abstract mark).

Around the center, place 6 floating cards connected with thin glowing lines (like a network / constellation):

Left side:
- Your editor → "Edit it in whatever you already use."
- Figma → "Variables match the CSS tokens."
- Local files → "Plain HTML and CSS, no build."

Right side:
- Git → "Every edit is a readable diff."
- Static hosting → "Anywhere that serves plain files."
- In your browser → "No install. Open it and it runs."

At the bottom center, small text:
"One system. Everywhere you work."

Design requirements:
- Central logo should have a soft golden/yellow glow and subtle light rays
- Connecting lines should be thin, slightly glowing, and elegant
- Cards should be dark with soft borders and small icons
- Layout should feel balanced and premium
- On mobile, stack the cards nicely while keeping the central logo

### Animation Requirements (important)

Add subtle, high-quality animations:

1. On scroll into view:
   - Cards gently fade + rise up (staggered)
   - Connecting lines in the diagram draw themselves slowly
   - Central logo has a soft pulse / breathing glow

2. Hover states:
   - Feature cards lift slightly and border becomes slightly brighter
   - Diagram cards get a soft glow on hover

3. Keep animations smooth and elegant (not flashy). Prefer Framer Motion or pure CSS with good easing (ease-out / cubic-bezier).

### Technical Notes
- Use Tailwind CSS if possible
- Keep everything self-contained so it can be dropped into my existing page
- Match the existing font stack and color variables of my current page as closely as possible
- Make the sections fully responsive

Please implement both sections cleanly and make the animations feel premium and intentional.

the link of original website : https://umbra-agency-template.aura.build/

can yo open website ? 
ok you add this part , now make them be like the rest of the page and this stuff be about our app 
pull first and you design of this component are good but not close enoght , i add two pic of how they should look like in the deign folder , try to make them like it and make like our website system and color
