# SurfaceX dashboard

Next.js dashboard for programs, jobs, and subdomain results. It lives in the
root monorepo and follows atomic design only:

```text
app/            # routes/pages (compose, do not hold reusable UI)
components/
  atoms/        # shadcn/ui primitives and smallest elements
  molecules/    # small compositions with one purpose
  organisms/    # page sections
  templates/    # page shells and layouts
hooks/          # client-side data fetching/polling
lib/            # API client, types, formatting, cn()
  mock/         # bundled snapshot and local read-only mock API
```

shadcn/ui primitives install into `components/atoms` because
`components.json` sets `aliases.ui` to `@/components/atoms`.

## Mockup mode

This branch is a front-end-only mockup. It needs no backend, database, or
environment variables:

- `lib/mock/dataset.json` is a frozen snapshot exported from the database
  (programs, jobs, hosts, HTTP services, changes, and summaries).
- `lib/mock/backend.ts` serves the same GET endpoints as the FastAPI dashboard
  directly in the browser, including search syntax, filters, sorting, and
  pagination.
- `lib/api.ts` routes reads there instead of `/api/backend`; CSV export is
  generated locally from the same snapshot.
- Buttons and forms that would mutate the backend (creating programs, editing
  scope/settings, queueing/cancelling/removing jobs, acknowledging changes) are
  disabled. No requests leave the browser.

To refresh the snapshot, re-export the database tables into
`lib/mock/dataset.json` while keeping the existing top-level keys.

## Run

```bash
bun install
bun run dev
```

Open <http://localhost:3000>.

## Deploy on Vercel

Import the repository and set the Root Directory to `dashboard`. No
environment variables are required.

## Scripts

```bash
bun run dev
bun run lint
bun run build
bun run start
```
