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
```

shadcn/ui primitives install into `components/atoms` because
`components.json` sets `aliases.ui` to `@/components/atoms`.

## Run

```bash
cp .env.example .env.local   # API_URL=http://localhost:8000
bun install
bun run dev
```

Open <http://localhost:3000>. The dashboard proxies `/api/backend/*` to the
FastAPI server, so the HttpOnly admin session cookie is first-party.

## Scripts

```bash
bun run dev
bun run lint
bun run build
bun run start
```

The API must be running with the same admin credentials used on the login page.
The worker is separate; start it when you want queued jobs to complete.
