# SurfaceX: Technical Roadmap Guide

Guide for the implementing AI. It covers everything on the roadmap after the chained scan (already done). Read the whole thing before starting, then work one phase at a time.

## How to work with this guide

- **Read the code first.** This guide describes intent, not exact schema. Before each phase, inspect the real tables, API routes, worker code and dashboard pages, then adapt names to what exists. Where this guide says 'for example', follow the repo's own conventions.
- **One phase at a time, small commits.** Use the existing commit style (for example `feat(dashboard): ...`). Each phase ends with a working app, passing checks and a push to main.
- **Do not break what works.** Discovery, DNS, HTTP, the chained scan, the Queue page and the host modal with keyboard triage must keep working after every commit.
- **Ask before guessing.** If a decision is not covered here and it changes the schema or a public API shape, stop and ask the owner with a short recommendation.
- **Keep it simple.** The owner has said complexity is a concern. Prefer one extra column to one extra table, and one extra query to one extra service. Do not build anything listed under 'Not now'.

## Current state (assumed, verify in code)

- Stages: subdomains, dns, http, chained in order through the remaining stages stored on the job. The worker claims one pending job, runs one stage and posts results.
- Hosts: one row per hostname with sources, first and last seen, ips, cname, resolved, dns\_checked\_at and last\_resolved\_at.
- Services: one row per host+port from httpx (status, title, tech, headers, final URL, wildcard and stale flags). Ports are 80 and 443 only.
- HTTP eligibility is decided by the API: resolved, fresh within HTTP\_DNS\_RECENCY\_DAYS (default 30) and in scope.
- Dashboard: Next.js (dashboard folder, bun), shadcn/ui, dark UI with a red accent. Pages: Programs, Queue, Jobs, Data. A centered host modal with keyboard triage exists.
- Passive discovery never contacts the target. DNS contacts resolvers, HTTP contacts the target, and a ports stage will contact the target heavily. Treat that difference as a first-class concept (see Safety and scope).

## Principles for every phase

1. **Shared tables, shared vocabulary.** Every collector writes into the same entities (host, service, finding) and records when it last checked.
2. **Detect changes in the API, not the worker.** The worker posts what it saw. The API compares it with what is stored, inside the same transaction, and writes the result. Workers stay dumb and replaceable.
3. **Idempotent upserts.** Posting the same results twice must not create duplicates or duplicate events. Use natural unique keys.
4. **Freshness windows per stage**, configurable through environment variables like the existing HTTP\_DNS\_RECENCY\_DAYS.
5. **Server-side everything for lists.** Pagination, sorting and filtering happen in the database, never by loading all rows into the browser.
6. **Every stage can run alone and as part of the chain.**
7. **Visible reasons.** When a job does nothing, its message must say why (for example 0 hosts to check).

## Phase 1: Data page redesign

Goal: replace the single wide table with layered views that are simpler and faster, inspired by Shodan's domain, host and service layers. This is a plan for what data to show and how to fetch it, not a visual design. Use the shadcn/ui components already in the project.

### Information layers

- **Domain layer (overview).** One card or row per scope domain of a program: total hosts, resolved hosts, hosts with web services, last discovery time, and counts of new things in the last 7 days. The 'new' numbers come alive in Phase 2; hide them or show zero until then.
- **Host layer (main list).** One row per hostname with only the columns that help triage: host, status badge (pending, resolved, unresolved), first IP (+N more), number of web services, top technology, last seen. Everything else moves into the detail view.
- **Service layer (detail).** Inside the host detail: each service with port, status, title, technologies, final URL, and later TLS and screenshot. Reuse the existing centered host modal and its keyboard triage and extend it instead of rebuilding it.

### API design

- A summary endpoint per program: counts per domain (hosts, resolved, with web service) computed with grouped queries, not by fetching rows.
- A host list endpoint with cursor pagination (stable sort key such as last\_seen then id), a limit with a sane maximum, and filters: program, domain, search text (host contains), DNS status, has web service, technology, port.
- A host detail endpoint returning the host plus its services in one call.
- List responses contain only what the list needs. Heavy fields (headers) come from the detail endpoint only.
- Add database indexes for the filters in use. Check query plans on a table with at least 100k generated hosts before calling the phase done.

### Dashboard

- URL state: filters and search live in the query string so views are shareable and survive reloads.
- Replace the many columns with the compact host row above. Keep sorting to two or three useful fields.
- Debounced search box, filter chips, and empty states that explain what to run (for example 'No DNS data yet. Run DNS.').
- Keyboard: keep the existing triage shortcuts and make the list support up/down selection and opening the modal.
- Loading: skeleton rows, and never block the page on counts.

### Acceptance

- The Data page loads its first page in well under a second on 100k hosts.
- No endpoint returns all rows. Filters and pagination work from the URL.
- The host modal shows all services for the host, and nothing is lost compared with the old table (title, tech, ports, last seen).

## Phase 2: Change tracking

Goal: answer 'what is new or different since last time' for hosts, services, titles and technologies. This is the base for alerts, so get it right before Phase 5.

### Data model

- Make sure every entity has first\_seen and last\_seen. Hosts already do. Add them to services if they are missing.
- Add one events table (for example `changes`): id, program id, entity type (host or service), entity id, kind, old value (JSON, nullable), new value (JSON, nullable), detected\_at, acknowledged\_at (nullable), notified\_at (nullable, used by Phase 5) and the id of the job that caused it.
- Event kinds for version one: host\_new, host\_became\_resolved, host\_became\_unresolved, ips\_changed, cname\_changed, service\_new, service\_status\_changed, service\_title\_changed, service\_tech\_changed. Later: port\_new, cert\_changed, finding\_new.
- Do not add a service\_gone kind in version one. 'Gone' needs consecutive-miss logic and is a source of false alarms.

### Detection rules

- Detect in the API ingest handlers, inside the same transaction as the upsert: read the existing row, compare relevant fields, then write the update and the events together.
- Compare normalized values. Normalize titles (trim, collapse whitespace), sort technology lists, ignore the order of IPs.
- Ignore volatile fields: response headers such as Date, Set-Cookie and ETag, content length, and anything that changes on every request. Do not create events for them.
- Baseline: the first time a stage ever runs for a program, store the data but do not emit events (or mark them as baseline and hide them from 'new' views). Otherwise the first scan produces thousands of useless events.
- An event is only created when a value truly changes. Re-posting identical data creates nothing.
- DNS nuance already in the code: when a host that resolved before returns NXDOMAIN, the old IPs are kept and only resolved flips. Emit host\_became\_unresolved once, not on every run.

### API and dashboard

- Events list endpoint: filter by program, domain, kind, acknowledged state and time range, with cursor pagination.
- Counts endpoint for badges: unacknowledged events in the last 7 days, grouped by kind.
- Acknowledge one event, many events, or all events for a program.
- Dashboard: a 'New' filter on the Data page (hosts or services with unacknowledged events), a badge on the domain layer cards, and an event timeline in the host modal showing what changed and when.
- Retention: keep events for a configurable number of days (default 90) with a simple cleanup.

### Acceptance

- Running the chain twice on an unchanged target creates zero events the second time.
- Changing a stored title in the database and re-running HTTP creates exactly one service\_title\_changed event.
- A new subdomain appears as host\_new once, and the Data page shows it under 'New'.
- No events are created during the baseline run of a new program.

## Phase 3: Ports stage

Goal: add a `ports` stage that finds open TCP ports on resolved hosts. This is the first stage that is clearly active scanning, so it ships opt-in.

### Tool and approach

- Use naabu (or a comparable fast scanner) in the worker, the same way dnsx and httpx are used. Run it with JSON output and parse the result.
- Scan **unique IPs**, not hostnames. Many hosts share an IP. Deduplicate IPs from eligible hosts, scan each once, and map results back to hosts through the stored IPs.
- Port profiles: a small default (for example top 100), an optional top 1000, and a full range only through an explicit setting. Make the profile a per-program setting with a sensible default.
- Rate limit, timeout and concurrency come from environment variables with conservative defaults. Never default to aggressive scan speeds.

### CDN and shared infrastructure

- Many hosts resolve to CDN or WAF IPs. A full port scan there is both useless and often outside the program's authorization.
- Detect these IPs (naabu has CDN detection, or use a cdncheck-style library). For them, only record 80 and 443 instead of scanning the full profile, and store a flag such as is\_cdn so the UI can explain why only two ports appear.

### Data model

- Open ports belong to an IP, not a hostname. Recommended: a table keyed by IP, port and protocol, with first\_seen, last\_seen, last\_checked and the program id. Hosts link to ports through their stored IPs.
- Keep the services table for HTTP services as it is. An open port is not necessarily a web service. If the repo's schema makes a different shape simpler (for example one row per host+port), choose that and explain why in the commit message.
- Closed ports are not stored. A port that was open and is no longer seen is handled only through last\_seen. No 'gone' event in version one.

### Chain and eligibility

- Add `ports` to the ordered stage list after `dns` and before `http`. A chain is still the program's enabled stages in that order.
- Eligibility: resolved in-scope hosts whose IPs have no ports check within PORTS\_RECENCY\_DAYS (default 14). Zero eligible IPs ends the job as completed with a clear message, like the other stages.
- **Ports is disabled by default for every program** and enabled per program. The All button on the Queue page only includes it when the program has it enabled.
- Add a Ports button to the Queue page side box, next to Discovery and DNSX.

### Integration

- Emit port\_new events through the Phase 2 mechanism (the first run per program is a baseline).
- Show open ports on the host detail (grouped by IP) and add a port filter to the host list.
- Natural follow-up, not part of this phase: let HTTP probe open web ports found here instead of only 80 and 443.

### Acceptance

- A chain with ports enabled runs discovery, dns, ports, http in order. With ports disabled it behaves exactly as before.
- Hosts that share an IP cause one scan of that IP.
- CDN IPs are not fully scanned and are marked as such.
- Re-running within the freshness window scans nothing and says so.

## Phase 4: Cheap extras

Order matters: free first, expensive last. Each extra is optional per program.

### TLS certificate information (first)

- httpx can already return TLS data. Store certificate subject, issuer, SANs, not\_before, not\_after and a fingerprint on the service row (or a small related table).
- Emit cert\_changed when the fingerprint changes. Show 'expires in N days' on the host detail.
- SAN names are a good source of new hostnames. Feed them back as host candidates with source 'tls', respecting scope rules, so discovery benefits without a new stage.

### Screenshots (second)

- Use httpx screenshot support or a dedicated tool. It is heavy: it needs a headless browser in the worker image.
- Store images on disk or object storage, not in the database. Keep a small thumbnail for lists and a full image for the modal. Keep only the latest and one previous image to limit storage.
- Opt-in per program, with a cap on screenshots per run.

### Banner grab (last, only if needed)

- Only for open non-web ports from Phase 3. Use a service-detection mode of a standard tool on a small port list, with strict timeouts and rate limits.
- Store product and version text on the port row. This is the most active and noisy step. Build it only when the owner asks.

### Acceptance

- Each extra can be turned off per program and does nothing when off.
- No extra changes scan speed or aggressiveness defaults.

## Phase 5: Telegram alerts

Goal: send useful, low-noise messages driven by Phase 2 events.

### Design

- Configuration: the bot token lives in environment variables only. Per program: chat id, an on/off switch, and a list of event kinds to alert on (defaults: host\_new, service\_new, port\_new, cert\_changed).
- **Outbox pattern.** Do not send messages inside the ingest transaction. A notifier loop (in the API or a small separate process) selects events with notified\_at null for alert-enabled programs, sends them, then sets notified\_at. If sending fails, nothing is lost and it retries.
- **Batching.** Group events per program and per scan completion into one message (for example 'example.com: 12 new hosts, 3 new services, 1 new port'), list only the top few items, and add a link to the Data page filtered by 'New'. Never send one message per event.
- **Rate limits.** Respect Telegram limits (about one message per second per chat). Space messages out. Cap the number of messages per hour per program and fold the rest into a digest.
- **Quiet baseline.** No alerts for baseline runs. This falls out of Phase 2 if baseline events are not created.
- Message format: plain text first, short lines, no secrets. Escape scraped content (titles) for the chosen Telegram parse mode.
- Add a 'Send test message' button in the program settings.

### Acceptance

- Two consecutive identical scans produce no messages.
- A new subdomain produces exactly one batched message after the scan completes.
- Killing the API mid-send and restarting results in the message being sent once, not zero times and not twice.

## Phase 6: Search and filters

Goal: Shodan-feel across all stored data, built on the same filters as Phase 1.

- A small query syntax in the search box, parsed on the server into structured filters. Free text matches host and title. Keys include `tech:wordpress`, `port:8080`, `status:200`, `title:login`, `domain:example.com`, `new:7d`, `cdn:false`. Quoted values for phrases. Multiple keys mean AND.
- The dashboard translates chips and the search box into the same query string, so there is one filtering path.
- Database support: indexes for technology lookups and text search on host and title. Check which database the project uses and choose its native option (for example trigram or full-text indexes). Do not add a separate search engine.
- Results can be shown as hosts or as services, with CSV export for the current filter.
- Saved searches are a later nice-to-have, not part of this phase.

### Acceptance

- Each filter key works alone and combined.
- Invalid syntax returns a friendly message instead of an error.
- Queries stay fast on 100k hosts.

## Phase 7: Only when needed

- **Stage dependency graph and parallel stages.** Do not start until there are at least five stages or a real need to run stages in parallel. When that day comes, replace the ordered stage list with a small registry (stage name, what it needs, freshness window) and let the API queue every stage whose needs are satisfied. The existing per-stage eligibility queries and the one-stage-per-job worker stay unchanged.
- Multiple workers and rate limits, users and teams, API access: only when the owner asks.

## Not now

- Internet-wide scanning. The product is scoped scanning of programs the owner cares about, with good change tracking.
- A separate search engine, message queue or microservices.
- Skipped or blocked job states, scan run history tables and recurring schedules.

## Safety and scope

- Scan only assets that are in scope for the program. Out-of-scope hosts and IPs found through DNS or TLS must be stored as such or dropped, never scanned.
- Active stages (ports, screenshots, banners) are opt-in per program, with conservative default rates.
- Secrets (bot tokens, API keys) live in environment variables only, never in the database or logs.
- The worker-to-API connection stays authenticated as it is today.

## Checklist for every phase

- Database changes go through migrations, are backward compatible, and are tested on a copy of realistic data.
- New environment variables are documented with their defaults.
- Each phase adds the acceptance checks from this guide as tests or as a short manual test script in the commit message.
- Job messages say why a stage did nothing.
- Existing features are retested before the push.

## Suggested order

1. Phase 1: Data page redesign (API endpoints first, then dashboard).
2. Phase 2: change tracking (schema and ingest logic first, then UI).
3. Phase 3: ports stage (worker, API, Queue button, UI).
4. Phase 4: TLS first, then screenshots; banners only on request.
5. Phase 5: Telegram alerts.
6. Phase 6: search and filters.
7. Phase 7: only when triggered.

## Questions to answer from the code before each phase

- Which database is used, and what do the hosts and services tables look like today?
- How do the ingest handlers upsert results, and where is the transaction boundary?
- Where are stage settings stored per program, and how does the chain read them?
- How large can a program realistically get (hosts and services)?
