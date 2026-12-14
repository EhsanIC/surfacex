# SurfaceX Roadmap

Order of work: make the data trustworthy first, then add collectors, then add automation.

## 1. Data foundation (now)

- [x] Chained scan: Discovery -> DNS -> HTTP with one click (see the chained scan plan)
- [x] Data page redesign with domain -> host -> service layers (simpler, Shodan-style)
- [x] Change tracking: first_seen / last_seen and "new since last scan" for hosts, ports, titles and tech

## 2. More collectors (next)

Each new stage writes to the shared tables (host, service, finding) and records "last checked".

- [x] Ports stage (naabu, connect scan): reads resolved IPs, one row per host+port
- [x] Cheap extras only: TLS certificate info (done, via httpx `-tls-grab`)
- [ ] Screenshots (deferred)
- [ ] Optional banner grab (only if requested)

## 3. Automation (after that)

- [ ] Telegram alerts driven by change tracking (new host, new open port, new critical finding)
- [x] Search and filters across all data (tech, port, title, status, domain, new, cdn; finding deferred until a findings collector exists)

## 4. Only when needed

- [ ] Stage dependency graph and parallel stages (when there are 5+ stages)

## Rules

- Every collector writes to the same shared tables and reports "last checked".
- Do not build more stages than the Data page can display clearly.
- Stay focused on scoped program scanning with good change tracking, not internet-wide scanning.
