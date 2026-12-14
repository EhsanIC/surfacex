# SurfaceX: Technical Roadmap Guide (v2)

Guide for the implementing AI. It covers everything on the roadmap after the chained scan, Phase 2 change tracking, Phase 4's TLS extras and Phase 5 search (all already done — see Current state). Read the whole thing before starting, then work one phase at a time.

This guide is the single source of truth. If the older roadmap checklist disagrees with it, this guide wins.

## How to work with this guide

- **Read the code first.** This guide describes intent, not exact schema. Before each phase, inspect the real tables, API routes, worker code and dashboard pages, then adapt names to what exists. Where this guide says "for example", follow the repo's own conventions.
- **One phase at a time, small commits.** Use the existing commit style (for example `feat(dashboard): ...`). Each phase ends with a working app, passing checks and a push to main.
- **Do not break what works.** Discovery, DNS, HTTP, the chained scan, the Queue page and the host modal with keyboard triage must keep working after every commit.
- **Ask before guessing.** If a decision is not covered here and it changes the schema or a public API shape, stop and ask the owner with a short recommendation.
- **Keep it simple.** The owner has said complexity is a concern. Prefer one extra column to one extra table, and one extra query to one extra service. Do not build anything listed under "Not now".

## Current state (assumed, verify in code)

- Stages: subdomains, dns, http, chained in order through the remaining stages stored on the job. The worker claims one pending job, runs one stage and posts results.
- Hosts: one row per hostname with sources, first and last seen, ips, cname, resolved, dns_checked_at and last_resolved_at.
- Services: one row per host+port from httpx (status, title, tech, headers, final URL, wildcard and stale flags). Ports are 80 and 443 only.
- HTTP eligibility is decided by the API: resolved, fresh within HTTP_DNS_RECENCY_DAYS (default 30) and in scope.
- Change tracking (Phase 2, done): `changes` event log written by the API during ingest, `stage_baselines` quiet-first-run markers (backfilled only where data exists), `pending_title`/`pending_tech` debounce on `http_services`, per-host `dns_status` from the worker (only NXDOMAIN flips `resolved`), events list/counts/acknowledge endpoints, Data page "New changes" filter, and a changes timeline in the host modal.
- Ports (Phase 3, done): `naabu` connect scans of unique eligible IPs between DNS and HTTP in the chain, per-program `ports_authorized` + `port_profile` (top100/top1000/full) plus the worker's global `PORTS_ENABLED` gate, CDN IPs limited to 80/443 with `is_cdn`, `open_ports` by IP and `ip_port_checks` recency (14d), baseline-gated `port_new` events. Queue button, program port settings, host-detail ports and Data port filter exist.
- TLS (Phase 4 partial, done): httpx `-tls-grab` in the existing HTTP run (worker `HTTPX_TLS_GRAB` + per-program `tls_enabled`), leaf cert stored on `http_services`, `cert_changed` only on subject/SAN changes (renewals quiet), in-scope SANs fed back as `tls`-tagged hosts. Screenshots and banner grab remain deferred.
- Search (Phase 5, done): one server-side `q` parser shared by hosts list/counts, a services-mode view, the program HTTP list and streamed CSV export; chips/search box compose into the same query string; native trigram/GIN indexes, no search engine; `finding:` reserved until a findings collector exists.
- Dashboard: Next.js (dashboard folder, bun), shadcn/ui, dark UI with a red accent. Pages: Programs, Queue, Jobs, Data. A centered host modal with keyboard triage exists.
- Phase 0 remainder: done. Claiming stamps a lease (`locked_at` / `lease_expires_at` / `worker_id`, migrations 0016-0017; 0017 repairs a deployed database whose recorded 0016 lacked `locked_at`/the lease index) and the worker heartbeats from a background thread (`POST /worker/jobs/{id}/heartbeat`, owner-checked); stuck-job recovery requeues on lease expiry, falling back to the legacy `started_at` timeout only for jobs claimed before leases.
- Passive discovery never contacts the target. DNS contacts resolvers, HTTP contacts the target, and a ports stage will contact the target heavily. Treat that difference as a first-class concept (see Safety and scope).

## Principles for every phase

1. **Shared tables, shared vocabulary.** Every collector writes into the same entities (host, service, port) and records when it last checked.
2. **Detect changes in the API, not the worker.** The worker posts what it saw. The API compares it with what is stored, inside the same transaction, and writes the result. Workers stay dumb and replaceable.
3. **Idempotent upserts.** Posting the same results twice must not create duplicates or duplicate events. Use natural unique keys.
4. **Freshness windows per stage**, configurable through environment variables like the existing HTTP_DNS_RECENCY_DAYS.
5. **Server-side everything for lists.** Pagination, sorting and filtering happen in the database, never by loading all rows into the browser.
6. **Every stage can run alone and as part of the chain.**
7. **Visible reasons.** When a job does nothing, its message must say why (for example "0 hosts to check").
8. **Fail safe, not loud.** When a check is inconclusive (timeout, SERVFAIL, rate limit), keep the old state and do not emit an event.

## Phase 0: Operational basics (do first, small)

Goal: make the existing worker loop safe before adding more stages. This is a few columns and one query, not a new system.

- **Job lease.** When a worker claims a job, set `locked_at` (or `lease_expires_at`) and the worker id. The worker refreshes it periodically while running (heartbeat), or the lease is long enough for the slowest stage.
- **Stuck job recovery.** A job whose lease has expired while still `running` is put back to `pending`, with `attempts` incremented. Do this inside the claim query or a tiny periodic cleanup in the API.
- **Max attempts.** After a configurable number of attempts (default 3), mark the job `failed` with a clear message. A failed job in a chain stops the chain and says so in its message.
- **Idempotent re-run.** Because ingest is idempotent (principle 3), re-running a recovered job must be safe. Verify this with a test.
- **Services timestamps.** If the services table lacks `first_seen` and `last_seen`, add them now with a backward-compatible migration and backfill from existing data. Phase 2 then only needs logic, not schema work.

Acceptance:

- Killing a worker mid-job results in the job returning to `pending` after the lease timeout and finishing on retry, with no duplicate rows.
- A job that keeps failing ends as `failed` with a readable message after the maximum attempts.

## Phase 1: Data page redesign

Goal: replace the single wide table with layered views that are simpler and faster, inspired by Shodan's domain, host and service layers. This is a plan for what data to show and how to fetch it, not a visual design. Use the shadcn/ui components already in the project.

### Information layers

- **Domain layer (overview).** One card or row per scope domain of a program: total hosts, resolved hosts, hosts with web services, last discovery time, and counts of new things in the last 7 days. The "new" numbers come alive in Phase 2; hide them or show zero until then.
- **Host layer (main list).** One row per hostname with only the columns that help triage: host, status badge (pending, resolved, unresolved), first IP (+N more), number of web services, top technology, last seen. Everything else moves into the detail view.
- **Service layer (detail).** Inside the host detail: each service with port, status, title, technologies, final URL, and later TLS and screenshot. Reuse the existing centered host modal and its keyboard triage and extend it instead of rebuilding it.

### API design

- A summary endpoint per program: counts per domain (hosts, resolved, with web service) computed with grouped queries, not by fetching rows.
- A host list endpoint with cursor pagination (stable sort key such as last_seen then id), a limit with a sane maximum, and filters: program, domain, search text (host contains), DNS status, has web service, technology, port.
- A host detail endpoint returning the host plus its services in one call.
- List responses contain only what the list needs. Heavy fields (headers) come from the detail endpoint only.
- Add database indexes for the filters in use. Check query plans on a table with generated data (aim for 100k hosts) before calling the phase done. The target is a guide, not a gate: if the plans are clean and the page feels fast, move on.

### Dashboard

- URL state: filters and search live in the query string so views are shareable and survive reloads.
- Replace the many columns with the compact host row above. Keep sorting to two or three useful fields.
- Debounced search box, filter chips, and empty states that explain what to run (for example "No DNS data yet. Run DNS.").
- Keyboard: keep the existing triage shortcuts and make the list support up/down selection and opening the modal.
- Loading: skeleton rows, and never block the page on counts.

### Acceptance

- The Data page loads its first page quickly on a large generated dataset.
- No endpoint returns all rows. Filters and pagination work from the URL.
- The host modal shows all services for the host, and nothing is lost compared with the old table (title, tech, ports, last seen).

## Phase 2: Change tracking

Goal: answer "what is new or different since last time" for hosts, services, titles and technologies. This is the base for alerts, so get it right before the Telegram phase.

### Data model

- Every entity has `first_seen` and `last_seen` (services were handled in Phase 0).
- Add one events table (for example `changes`): id, program id, entity type (host, service or port), entity id, kind, old value (JSON, nullable), new value (JSON, nullable), detected_at, acknowledged_at (nullable), notified_at (nullable, used by the alerts phase) and the id of the job that caused it.
- Add a small **baseline marker**: one row per program, domain and stage with `baseline_completed_at` (a table with a unique key on those three, or an equivalent column set if the repo has a better place). See "Baseline" below.
- Event kinds for version one: `host_new`, `host_became_resolved`, `host_became_unresolved`, `ips_changed`, `cname_changed`, `service_new`, `service_status_changed`, `service_title_changed`, `service_tech_changed`. Later: `port_new`, `cert_changed`.
- Do not add a `*_gone` kind in version one. "Gone" needs consecutive-miss logic and is a source of false alarms.
- Findings are not part of this guide. No component here produces them. If the owner later wants vulnerability findings (for example from nuclei), that is a new stage and a new event kind, decided then.

### Detection rules

- Detect in the API ingest handlers, inside the same transaction as the upsert: read the existing row, compare relevant fields, then write the update and the events together.
- Compare normalized values. Normalize titles (trim, collapse whitespace), sort technology lists, ignore the order of IPs.
- Ignore volatile fields: response headers such as Date, Set-Cookie and ETag, content length, and anything that changes on every request. Do not create events for them.
- An event is only created when a value truly changes. Re-posting identical data creates nothing.

### Baseline (per program, domain and stage)

- A stage's first completed run for a given program and domain stores data but emits no events, then sets the baseline marker for that program, domain and stage.
- This means adding a new domain to an existing program, or enabling ports on an existing program, gets a quiet first run for that domain or stage instead of a flood.
- Baseline events are simply not created. Do not create them and hide them later.
- A run that fails or is cut short must not set the marker. The marker is set only when the stage completes for that domain.

### Avoiding event spam

- **Fold child events into the parent.** If a host is created in this job, emit only `host_new`. Do not also emit `host_became_resolved`, `service_new`, `service_tech_changed` and so on for that same host in the same job. The host modal still shows everything it has.
- The same rule applies later to ports: a brand new host does not produce separate `port_new` events in the same job.
- Events about an existing host (a new service, a new port) are emitted normally.

### Avoiding false alarms

- **DNS state.** Only a clean NXDOMAIN may flip a host to unresolved. Timeouts, SERVFAIL, refused queries and resolver errors mean "unknown": keep the stored state and emit nothing.
- **Old IPs on NXDOMAIN.** When a host that resolved before returns NXDOMAIN, the old IPs are kept and only `resolved` flips. Emit `host_became_unresolved` once, not on every run.
- **Debounce title and tech changes.** Titles and technologies often change on their own (challenge pages, A/B tests, rotating banners). Store the candidate new value on the row (one nullable column for title, one for tech, or one JSON column) and emit `service_title_changed` or `service_tech_changed` only when the same new value is seen on two consecutive checks. If the value goes back to the old one, clear the candidate and emit nothing.
- `service_status_changed` may use the same debounce if it turns out to be noisy. Start with it enabled and decide after real use.

### API and dashboard

- Events list endpoint: filter by program, domain, kind, acknowledged state and time range, with cursor pagination.
- Counts endpoint for badges: unacknowledged events in the last 7 days, grouped by kind.
- Acknowledge one event, many events, or all events for a program.
- Dashboard: a "New" filter on the Data page (hosts or services with unacknowledged events), a badge on the domain layer cards, and an event timeline in the host modal showing what changed and when.
- Retention: keep events for a configurable number of days (default 90) with a simple cleanup.

### Acceptance

- Running the chain twice on an unchanged target creates zero events the second time.
- Changing a stored title in the database and re-running HTTP twice creates exactly one `service_title_changed` event (the second run confirms it). One run alone creates none.
- A DNS timeout on a resolved host creates no event and does not change its state.
- A new subdomain appears as `host_new` once, with no extra child events from the same job, and the Data page shows it under "New".
- No events are created during the baseline run of a new program, and none when a new domain is added to an existing program and scanned for the first time.

## Phase 3: Ports stage

Goal: add a `ports` stage that finds open TCP ports on resolved hosts. This is the first stage that is clearly active scanning, so it ships opt-in and behind an explicit authorization setting.

### Tool and approach

- Use naabu (or a comparable fast scanner) in the worker, the same way dnsx and httpx are used. Run it with JSON output and parse the result.
- Scan **unique IPs**, not hostnames. Many hosts share an IP. Deduplicate IPs from eligible hosts, scan each once, and map results back to hosts through the stored IPs.
- Port profiles: a small default (for example top 100), an optional top 1000, and a full range only through an explicit setting. Make the profile a per-program setting with a sensible default.
- Rate limit, timeout and concurrency come from environment variables with conservative defaults. Never default to aggressive scan speeds.

### Authorization and shared infrastructure

- Scope is defined by domain, but ports are scanned by IP. An IP found through DNS may belong to a cloud provider or a shared host and serve other people. Many programs also forbid port scanning outright.
- **Per-program authorization flag.** Add a setting such as `ports_authorized` (default false) that the owner turns on only after confirming the program allows port scanning. The ports stage refuses to run, and the Queue button is disabled with an explanation, while it is false.
- **CDN and WAF IPs.** Detect them (naabu has CDN detection, or use a cdncheck-style library). For them, only record 80 and 443 instead of scanning the full profile, and store a flag such as `is_cdn` so the UI can explain why only two ports appear.
- Only scan IPs belonging to in-scope, resolved hosts. IPs that came from out-of-scope hosts are never scanned.

### Data model

- Open ports belong to an IP, not a hostname. Use a table keyed by IP, port and protocol, with first_seen, last_seen, last_checked and the program id. Hosts link to ports through their stored IPs.
- Keep the services table for HTTP services as it is. An open port is not necessarily a web service. If the repo's schema makes a different shape simpler, choose that and explain why in the commit message.
- Closed ports are not stored. A port that was open and is no longer seen is handled only through last_seen. No "gone" event in version one.

### Chain and eligibility

- Add `ports` to the ordered stage list after `dns` and before `http`. A chain is still the program's enabled stages in that order.
- Eligibility: resolved in-scope hosts whose IPs have no ports check within PORTS_RECENCY_DAYS (default 14). Zero eligible IPs ends the job as completed with a clear message, like the other stages.
- **Ports is disabled by default for every program** and needs both "enabled" and "authorized". The All button on the Queue page only includes it when both are true.
- Add a Ports button to the Queue page side box, next to Discovery and DNSX.

### Integration

- Emit `port_new` events through the Phase 2 mechanism. The first run for each program, domain and ports stage is a baseline, and ports on a host created in the same job fold into `host_new`.
- Show open ports on the host detail (grouped by IP) and add a port filter to the host list.
- Natural follow-up, not part of this phase: let HTTP probe open web ports found here instead of only 80 and 443.

### Acceptance

- A chain with ports enabled and authorized runs discovery, dns, ports, http in order. With ports disabled it behaves exactly as before.
- With `ports_authorized` false, the ports stage does not run and says why.
- Hosts that share an IP cause one scan of that IP.
- CDN IPs are not fully scanned and are marked as such.
- Re-running within the freshness window scans nothing and says so.

## Phase 4: Cheap extras

Order matters: free first, expensive last. Each extra is optional per program.

### TLS certificate information (first)

- httpx can already return TLS data. Store certificate subject, issuer, SANs, not_before, not_after and a fingerprint on the service row (or a small related table).
- Emit `cert_changed` when the fingerprint changes. Certificates renew regularly, so compare the subject and SANs as well, and do not alert on a plain renewal with the same names.
- Show "expires in N days" on the host detail.
- SAN names are a good source of new hostnames. Feed them back as host candidates with source "tls", respecting scope rules, so discovery benefits without a new stage.

### Screenshots (second)

- Use httpx screenshot support or a dedicated tool. It is heavy: it needs a headless browser in the worker image.
- Store images on disk or object storage, not in the database. Keep a small thumbnail for lists and a full image for the modal. Keep only the latest and one previous image to limit storage.
- Opt-in per program, with a cap on screenshots per run.

### Banner grab (last, only if needed)

- Only for open non-web ports from Phase 3, and only on programs with `ports_authorized` true. Use a service-detection mode of a standard tool on a small port list, with strict timeouts and rate limits.
- Store product and version text on the port row. This is the most active and noisy step. Build it only when the owner asks.

### Acceptance

- Each extra can be turned off per program and does nothing when off.
- No extra changes scan speed or aggressiveness defaults.
- A certificate renewed with the same names does not produce an alert-worthy event.

## Phase 5: Search and filters

Goal: Shodan-feel across all stored data, built on the same filters as Phase 1. This comes before Telegram on purpose: it improves daily use immediately, while alerts only pay off once scans run often, and scheduled scans are listed under "Not now".

- A small query syntax in the search box, parsed on the server into structured filters. Free text matches host and title. Keys include `tech:wordpress`, `port:8080`, `status:200`, `title:login`, `domain:example.com`, `new:7d`, `cdn:false`. Quoted values for phrases. Multiple keys mean AND.
- The dashboard translates chips and the search box into the same query string, so there is one filtering path.
- Database support: indexes for technology lookups and text search on host and title. Check which database the project uses and choose its native option (for example trigram or full-text indexes). Do not add a separate search engine.
- Results can be shown as hosts or as services, with CSV export for the current filter. CSV cells that start with `=`, `+`, `-` or `@` must be escaped so scraped titles cannot act as spreadsheet formulas.
- Saved searches are a later nice-to-have, not part of this phase.

### Acceptance

- Each filter key works alone and combined.
- Invalid syntax returns a friendly message instead of an error.
- Queries stay fast on a large generated dataset.

## Phase 6: Telegram alerts

Goal: send useful, low-noise messages driven by Phase 2 events.

### Design

- Configuration: the bot token lives in environment variables only. Per program: chat id, an on/off switch, and a list of event kinds to alert on.
- **Default alert kinds:** `host_new`, `service_new`, `port_new`, `cert_changed` (only for real name or SAN changes). Title, tech and status changes are available but **off by default**, because they are the noisiest.
- **Outbox pattern.** Do not send messages inside the ingest transaction. A notifier loop (in the API or a small separate process) selects events with `notified_at` null for alert-enabled programs, sends them, then sets `notified_at`. If sending fails, nothing is lost and it retries.
- **Delivery guarantee: at-least-once.** If the process dies after Telegram accepts a message but before `notified_at` is saved, that message is sent again on restart. This is accepted. A rare duplicate is better than a missed alert. Do not try to build exactly-once delivery.
- **Batching.** Group events per program and per scan completion into one message (for example "example.com: 12 new hosts, 3 new services, 1 new port"), list only the top few items, and add a link to the Data page filtered by "New". Never send one message per event.
- **Rate limits.** Respect Telegram limits (about one message per second per chat). Space messages out. Cap the number of messages per hour per program and fold the rest into a digest.
- **Quiet baseline.** No alerts for baseline runs. This falls out of Phase 2 because baseline events are never created.
- Message format: plain text first, short lines, no secrets. Escape scraped content (titles) for the chosen Telegram parse mode.
- Add a "Send test message" button in the program settings.

### Acceptance

- Two consecutive identical scans produce no messages.
- A new subdomain produces exactly one batched message after the scan completes, with no separate messages for its services or ports.
- Killing the API mid-send and restarting results in the message being sent at least once. A single duplicate is acceptable, zero is not.
- A scraped title containing Telegram markup characters does not break the message.

## Phase 7: Only when needed

- **Stage dependency graph and parallel stages.** Do not start until there are at least five stages or a real need to run stages in parallel. When that day comes, replace the ordered stage list with a small registry (stage name, what it needs, freshness window) and let the API queue every stage whose needs are satisfied. The existing per-stage eligibility queries and the one-stage-per-job worker stay unchanged.
- Multiple workers and rate limits, users and teams, API access: only when the owner asks.

## Not now

- Internet-wide scanning. The product is scoped scanning of programs the owner cares about, with good change tracking.
- A separate search engine, message queue or microservices.
- Skipped or blocked job states, scan run history tables and recurring schedules. (The `failed` state and lease recovery from Phase 0 are the only job-state additions allowed.)
- Vulnerability findings and a findings table, until the owner asks for a collector that produces them.
- "Gone" events for hosts, services or ports.

## Safety and scope

- Scan only assets that are in scope for the program. Out-of-scope hosts and IPs found through DNS or TLS must be stored as such or dropped, never scanned.
- Active stages (ports, screenshots, banners) are opt-in per program, with conservative default rates. Ports and banners additionally need the per-program authorization flag.
- Secrets (bot tokens, API keys) live in environment variables only, never in the database or logs.
- The worker-to-API connection stays authenticated as it is today.
- Treat all scraped content (titles, headers, banners) as untrusted text. Escape it on output in the dashboard, in Telegram messages and in CSV exports.

## Checklist for every phase

- Database changes go through migrations, are backward compatible, and are tested on a copy of realistic data.
- New environment variables are documented with their defaults.
- Each phase adds the acceptance checks from this guide as tests or as a short manual test script in the commit message.
- Job messages say why a stage did nothing.
- Existing features are retested before the push.

## Suggested order

0. Phase 0: operational basics (leases, retries, services timestamps). Done: stuck-job timeout/attempts, service timestamps, and job lease/heartbeat (migrations 0016-0017).
1. Phase 1: Data page redesign (API endpoints first, then dashboard). Done.
2. Phase 2: change tracking (schema and ingest logic first, then UI). Done.
3. Phase 3: ports stage (worker, API, authorization flag, Queue button, UI). Done.
4. Phase 4: TLS first, then screenshots; banners only on request. TLS done; screenshots/banner deferred.
5. Phase 5: search and filters. Done.
6. Phase 6: Telegram alerts. Next.
7. Phase 7: only when triggered.

## Questions to answer from the code before each phase

- Which database is used, and what do the hosts, services and jobs tables look like today?
- How do the ingest handlers upsert results, and where is the transaction boundary?
- Where are stage settings stored per program, and how does the chain read them?
- How does the worker claim a job today, and what happens if it dies mid-run?
- How large can a program realistically get (hosts and services)?