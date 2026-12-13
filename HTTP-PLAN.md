# SurfaceX — HTTP Enumeration Long-Term Plan

Status: v2 — decisions resolved, ready to execute
Scope: HTTP web probing only
Owner: solo maintainer

Revision notes: v2 merges the old "align/baseline" and "result contract" phases,
resolves all seven open questions, and adds four operational topics that were
missing: the `httpx` binary name clash, wildcard/parked hosts, stale services,
and resource limits with cancellation.

## 1. Goal

Give each program a reliable, low-noise view of which in-scope, DNS-resolved
hosts expose an HTTP service on the standard web ports, with enough metadata
to decide what to look at manually.

HTTP enumeration answers one question: "which hosts have a reachable web
service, and what does it look like?" It is reconnaissance of hosts that are
already in scope, not exploitation and not content discovery.

## 2. Locked decisions

- Use the `httpx` binary as a subprocess and parse its JSON lines, the same
  pattern used for `dnsx`.
- Probe ports **80 and 443** by default. Keep the port list configurable so a
  future port stage can extend it.
- One service row per **host + port**. Store the scheme that answered and the
  final URL separately, so a redirect from 80 to 443 does not look like a
  duplicate.
- Only probe hostnames that have already **resolved via DNS**.
- HTTP is **default-on** for every program, like DNS. No per-program toggle in
  the first release.
- Build **worker and API first**, then the dashboard. The only dashboard change
  in the first release is one more button in the queue box.
- Web probing only. Directory/content discovery is a separate, much noisier
  stage and is out of scope.
- Hosts that do not answer are **counted, not stored** ("N checked, M
  responded" on the job).
- If both HTTP and HTTPS answer on one host+port, there is still one row.
  Store the scheme that actually answered.
- **TLS details are deferred.** The useful follow-up later is the certificate's
  alternative hostnames, not the full TLS summary.
- Store **latest state only**, plus first seen, last seen, and the previous
  title, status and favicon/body hash. No history table.
- Design for **5,000 hosts per domain**. The worker must stream work, not load
  everything into memory.
- HTTP can be queued **before DNS has ever run**. It produces a clean
  zero-result job and a visible message, not a silent empty result.
- Later dashboard columns: **host first**, then status, title, technologies and
  final URL, with the non-host columns sortable.

## 3. Operational notes (new in v2)

### 3.1 The `httpx` name clash

Python's `httpx` package installs its own `httpx` command. If the worker's
`requirements.txt` pulls it in, that command can end up first on PATH instead
of ProjectDiscovery's tool, and the stage would silently fail or misbehave.

- Never call the bare name `httpx`.
- Resolve the binary from an explicit setting (full path) with a documented
  default.
- On startup, run the binary's version output and verify it is the
  ProjectDiscovery build. Fail the stage loudly with a clear message if not.

### 3.2 Wildcards and parked pages

Many hosts under one wildcard DNS record (or a parking page) return the same
content and would otherwise look like dozens of distinct services.

- Store a **body hash** with each service.
- Hash a **capped prefix** (first ~64 KB) so large or streaming pages stay
  cheap while the same page still hashes the same every time.
- If many hosts in a domain share one body hash, treat that as a wildcard or
  parked signature: do not present them as many interesting services.
- Record the decision per domain so the operator can see why hosts were treated
  as wildcard/parked.

### 3.3 Stale services

A service that answered last month and is dark today should not vanish from the
dataset.

- Never delete a service because one check failed.
- After **3 consecutive failed checks** (configurable), mark it **stale/down**
  and keep the row, with last seen and last checked intact.
- Stale services are visible but de-emphasised, and return to live when they
  answer again.
- The failure threshold is a setting, with a sensible default.

### 3.4 Limits and cancellation

- Per-request timeout, request rate limit and a maximum whole-run duration.
- Batched/streamed input and output so 5,000 hosts stay within memory.
- A cancelled or superseded job must **stop the subprocess**, not leave it
  running in the background.
- Partial results from a stopped run are not posted as a complete result; the
  job ends as cancelled/failed with a clear reason.

## 4. Definition of done (first release)

- A user can select domains in Queue and queue HTTP alongside Discovery/DNS.
- The worker probes only in-scope, DNS-resolved hosts on ports 80 and 443.
- Every reachable service is stored once per host+port with scheme, status,
  title, technology, final URL, headers, favicon and body hash.
- A redirect from port 80 to 443 updates that row's final URL and does not
  create a second row for the same host+port.
- HTTP jobs complete even when they find zero services, and report
  "N checked, M responded".
- Queueing HTTP before DNS has run yields a clear zero-result job, not a
  silent empty run.
- Wildcard/parked hosts sharing one signature are flagged, not presented as
  many services.
- Services that stop answering are marked stale after the threshold, never
  deleted.
- Job counts are accurate and scoped; no out-of-scope host is ever probed.
- The queue box shows an HTTP action with the same behavior as Discovery/DNS.
- Every run is bounded by timeout, rate limit and maximum duration.
- Tests pass, and the run is verified against a controlled target.

## 5. Phases and milestones

### Phase 0 — Contract and baseline (merged, 3–5 days)

Purpose: define the record from real output instead of theory.

- Run `httpx` by hand against `ford.com`'s 3,217 known hosts.
- Inspect the actual JSON lines: fields present, fields missing, field shapes.
- Define the service record and its identity (host + port) from what is seen.
- Define redirect handling, the scheme field, and job counts (found, new,
  updated, checked, responded, no-response).
- Define the wildcard/parked signature rule and the stale threshold default.
- Confirm every run is bounded by timeout, rate, and maximum duration.

Gate: a written result contract matching observed output, signed off by the
solo maintainer.

### Phase 1 — Worker capability (about 1 week)

Purpose: make the worker able to enumerate HTTP on its own.

- Add HTTP as a job stage next to discovery and DNS.
- Fetch only DNS-resolved, in-scope hostnames for the job.
- Resolve the real `httpx` binary from the setting, verify its version at
  startup, and fail clearly on a mismatch.
- Run `httpx` with conservative concurrency, rate, timeout, and a maximum run
  time.
- Stream hosts in and parse JSON lines with tolerance for malformed output.
- Emit a result per reachable service; count the rest.
- Stop the subprocess when the job is cancelled.
- Unit-test the parser, the binary check and the stage with saved fixtures; no
  network needed.

Gate: controlled-target run shows the expected services, correct counts, no
out-of-scope traffic, bounded runtime, and a working cancel.

### Phase 2 — API ingestion and read model (about 1 week)

Purpose: store HTTP results safely and make them queryable.

- Accept HTTP results for a running HTTP job, including the checked/responded
  counts and the wildcard/parked evidence.
- Enforce scope and normalize hosts/URLs on the server.
- Upsert one service per host+port; store scheme and final URL.
- Track first seen, last seen, last checked and previous title/status/hash for
  change detection later.
- Apply the stale rule on ingest; never delete.
- Compute found/new/updated counts for the job.
- Allow HTTP jobs to be queued once the stage exists.
- Provide the read data the dashboard will later consume.
- Cover duplicates, redirects, out-of-scope results, wildcard hosts, stale
  marking and zero-result jobs in tests.

Gate: queue → worker → API works end to end and data is inspectable.

### Phase 3 — Queue button (2–3 days)

Purpose: make the stage reachable without building the results UI.

- Add one HTTP action in the queue box next to Discovery and DNS.
- Keep counts, disabled states and "already queued" behavior consistent.
- Same toast feedback as the other stages, including the "no resolved hosts
  yet, run DNS first" case.

Gate: a user can queue HTTP only, with no regressions in the queue.

### Phase 4 — Dashboard results experience (later, 1–2 weeks)

Purpose: turn stored data into something a person can triage.

- Add an HTTP services table to the program page.
- Columns in priority order: host, status, title, technologies, final URL.
- Non-host columns sortable.
- Filters for port, status, technology and stale/hidden.
- Summary card derived from the same counts as the job.
- Mark new and changed services from the latest HTTP job.
- Link services back to their subdomain.

Gate: an operator can review web services without reading the database.

### Phase 5 — Hardening and operations (ongoing)

Purpose: keep the stage trustworthy over time.

- Tune rate, timeout and max-duration from real runs.
- Monitor long jobs, error rates, wildcard-heavy domains and sudden zero-result
  runs.
- Document what HTTP enumeration covers and what it deliberately misses.
- Later: change alerts using the stored previous title/status/hash, and
  certificate alternative names from TLS.

Gate: several stable runs, documented limits, no recurring surprises.

## 6. Functional rules

- A **service** is a host plus a port. Scheme, protocol and final destination
  are attributes of that service.
- The **final URL** is where requests ended after redirects. It is stored on
  the same host+port row.
- One port speaks one protocol: store whichever scheme answered.
- Both 80 and 443 are probed. Port 80 is not skipped.
- Only hosts that resolved in a previous DNS run are eligible.
- Hosts outside the job domain are never probed, even if they are in program
  scope; one job covers one domain.
- A host with no HTTP response is not stored as a service, but the job records
  that it was checked.
- Wildcard/parked hosts are identified by a shared body hash and flagged.
- A service that stops answering is marked stale after 3 consecutive failed
  checks (configurable) and is never deleted.
- Multiple IPs for one host are recorded with the service.
- Technology and favicon details are best-effort and advisory.
- HTTP detection never sends exploit payloads and never attempts
  authentication.

## 7. Limits and safety

- Standard web ports only in the first release: 80 and 443.
- Conservative concurrency, request rate, per-request timeout and maximum run
  duration.
- One active HTTP job per program+domain at a time.
- Cancelling a job stops the subprocess.
- No directory brute force, no content discovery, no payloads, no login
  attempts.
- Human review of results; tech detection is not treated as proof of a
  vulnerability.

## 8. Success metrics

- Coverage: share of resolved hosts actually probed.
- Hit rate: reachable services per 100 resolved hosts.
- Job duration: median and p95, against the maximum runtime.
- Error rate: timeouts, tool failures, binary/version problems.
- Duplicate rate: services that should have collapsed into one host+port row.
- Wildcard rate: hosts folded into wildcard/parked signatures per domain.
- Stale rate: services marked stale and whether they recovered.
- Zero-result jobs: how often, and whether they are genuine.

## 9. Risks and mitigations

- **Wrong `httpx` binary on PATH.** Full-path setting, startup version check,
  loud failure.
- **False negatives from DNS-only targeting.** Documented; the next run picks
  up hosts that resolve later.
- **Only 80/443.** Services on other ports are missed; a future port stage
  covers them.
- **WAF/CDN blocking or rate limiting.** Low rates and honest status records,
  no aggressive retries.
- **Redirect confusion.** Host+port identity, scheme field, separate final URL.
- **Wildcard/parked noise.** Body hash signature, flagged and de-emphasised.
- **Stale-data drift.** Threshold-based stale marking with recovery, no
  deletion.
- **Large domains.** Streaming, batching, maximum runtime, re-runnable jobs.
- **Runaway subprocess.** Maximum duration plus cancel that terminates the
  child.
- **Technology false positives.** Advisory only, shown as such.
- **Scope mistakes.** Scope enforced by the API, not only the worker.

## 10. Resolved questions

| # | Question | Decision |
|---|---|---|
| 1 | Hosts with no HTTP response | Counts only: "N checked, M responded" |
| 2 | HTTP and HTTPS on same host+port | One row; store the scheme that answered |
| 3 | TLS summary | Deferred; certificate alternative names later |
| 4 | State vs history | Latest state + first seen, last seen, previous title/status/favicon-hash |
| 5 | Sizing | ~5,000 hosts per domain, streamed |
| 6 | HTTP before DNS | Allowed; zero-result job plus "run DNS first" message |
| 7 | Dashboard columns | Host first; status, title, technologies, final URL; sortable |

## 11. Defaults chosen in review

- Stale threshold: **3 consecutive failed checks**, configurable.
- Body hash: **capped prefix, first ~64 KB**.
- Wildcard/parked rule: a meaningful share of hosts in one domain sharing the
  same body hash (not a fixed count); the exact share to be tuned on the
  `ford.com` baseline.
- Commit target: repo root as `HTTP-PLAN.md`, committed on `main`.

## 12. Explicitly out of scope

- Port scanner and extra ports.
- Directory/content discovery (ffuf, gobuster, and similar).
- Nuclei or any vulnerability scanning.
- Screenshots, full response-body storage, or authentication testing.
- Per-program HTTP opt-in toggle.
- TLS summary and certificate alternative names (later).
- Change notifications (later; the stored fields make them possible).
- HTTP enrichment beyond the agreed first-release fields.
Fix before building

1. Following redirects can break your scope guarantee.
The plan says "no out-of-scope host is ever probed", but a default httpx run with redirect following will happily hit SSO providers, third-party domains and so on. Decide now:

Follow only same-host redirects (-fhr, with a -maxr cap), or
Don't follow off-host redirects, and just record the Location as the final URL.

Check in Phase 0 whether the 80→443 hop counts as "same host" for that flag.

2. The stale rule needs negative evidence, and the plan doesn't say where it comes from.
httpx only outputs hosts that responded. Stale marking needs to know which hosts were checked and didn't respond, yet non-responders are "counted, not stored". Simplest fix: the API receives the checked-host set (or the worker sends non-responders) and treats "existing service row for a checked host, absent from results" as one failed check. Related gaps:

Hosts that drop out of DNS eligibility are never checked, so they never go stale. Decide whether DNS loss marks them stale directly.
Cancelled, timed-out or max-duration runs must not count as failures. Hosts never reached are "not checked", not "failed". Positive evidence from a partial run is safe to upsert, but failure counting should apply only to completed runs.
Failure type matters. A timeout or WAF block is weaker evidence than connection refused. At minimum, store the failure reason.

3. "Default-on", "All" and "queue HTTP only" aren't fully reconciled.
Is HTTP included in the All button? If so, it must run after DNS finishes, otherwise All produces a zero-result HTTP job. The fix is to snapshot eligible hosts when the job starts, not when it's queued. Also write down the dependency or chaining rule.

4. Exact body-hash matching is fragile for wildcard detection.
Parked and wildcard pages often embed nonces, timestamps or the hostname itself, so the hashes differ. Consider a composite signature (status + title + content length bucket + favicon hash), and reuse any wildcard flag your shuffledns/DNS stage already produces. Also verify that httpx's own hash respects your 64 KB cap (check -rstr and the hash flags). Storing bodies is out of scope, so you can't recompute it yourself.

5. Verify these httpx behaviors in Phase 0 rather than assuming them:

Whether -ports 80,443 tries both schemes on each port, and how -no-fallback changes that.
A deterministic tiebreak for "both schemes answer on one port" (e.g. https on 443, http on 80).
Any 4xx/5xx or WAF block counts as "responded" and is a real service. Write that down explicitly.
Pin a minimum httpx version, not just "is it ProjectDiscovery's". JSON field names and flags shift between releases.
Smaller notes
Port 80 and 443 rows often share a final URL. That's intended, but flag the 80 row as "redirects to sibling" so the future table can de-emphasise it.
Pass hostnames via stdin or a file, never shell interpolation, and validate them first, since they come from your DB.
Default-on for every program ignores programs with rate caps, required headers or "no automated scanning" rules. You decided against a per-program toggle, which is fine, but a global kill switch and a per-program rate override would be cheap insurance.
Add a recency window for "resolved via DNS", so a host that resolved eight months ago isn't probed forever.
The first release has no way to view results beyond the DB. That's acceptable, but even a service count on the job row, or a simple read-only endpoint, makes Phase 2 verification much less painful.
Define the unique key explicitly (probably program + host + port) before writing the migration, and normalise final URLs now, since the nuclei stage will consume them.
Suggested controlled target for Phase 1

Your gate needs a local target that exercises every rule. A small docker-compose with nginx vhosts would cover:

an 80→443 redirect
an off-host redirect
a wildcard or parked pair with dynamic content in the body
a slow host
a dark host
a large streaming body
a TLS-only host and a 403 host
