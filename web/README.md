# Web apps

pnpm + Turborepo workspace for the three Next.js apps (App Router, TypeScript strict, Tailwind, TanStack Query) and their shared packages.

```
web/
  apps/
    admin/            admin console, port 3001: email + password, admins only, English only
    customer-web/     customer site, port 3000: phone code or Google, customers only, en/am/om
    merchant-portal/  merchant portal, port 3002: phone code or Google, merchant owners and staff, en/am/om
  e2e/                Playwright end-to-end tests against a running stack (see "End-to-end tests")
  packages/
    api-client/       generated API types (openapi-typescript) + openapi-fetch client, error envelope, auth kit for Next.js
    ui/               shadcn/ui-style components on the AdamaGo tokens, app shell (providers, error/not-found/loading, login form), shared messages
    config/           tsconfig bases, ESLint flat configs, env schema (zod), security headers
```

## Getting started

Node 22 (`.nvmrc`) and pnpm 10 (`packageManager` in `package.json`; `corepack enable` picks it up).

```sh
cd web
pnpm install                                  # also copies design tokens and fonts into packages/ui
cp apps/customer-web/.env.example apps/customer-web/.env.local   # same for admin, merchant-portal
make up                                       # from the repo root: the API on http://localhost:8000
pnpm dev                                      # all three apps
```

In dev the API's fake SMS adapter accepts code `000000` for `0900000000`, the seeded customer (see `backend/app/db/seed.py`).

| Command | What it does |
| --- | --- |
| `pnpm dev` | `next dev` for every app |
| `pnpm build` | production build of every app (fails on a missing or invalid env variable) |
| `pnpm lint` | ESLint, type-aware, zero warnings |
| `pnpm typecheck` | `tsc --noEmit` in every package |
| `pnpm test` | Vitest unit tests (`packages/api-client`, `packages/ui`) |
| `pnpm gen:api` | regenerate `packages/api-client` from the backend's OpenAPI schema |

## API client (`pnpm gen:api`)

`packages/api-client/openapi.json` and `src/schema.d.ts` are generated and committed. Never edit them. After changing a backend route or schema, run `pnpm gen:api` and commit both files; CI regenerates them and fails on any difference.

The schema comes from `python -m app.openapi_export` in `backend/` (fixed placeholder settings, no database). `gen:api` runs it with `uv` if it is installed, otherwise in the running dev `api` container (`make up`), or reads a saved file: `pnpm gen:api --from path/to/openapi.json`.

## Auth

Tokens never reach browser JavaScript and never go into `localStorage` (ESLint forbids it).

- **Route handlers** `/api/auth/*` call the API and set the access and refresh tokens as `httpOnly; Secure; SameSite=Lax` cookies, named per app (`ag_admin_*`, `ag_cust_*`, `ag_merch_*`, because apps on localhost share one cookie jar). customer-web and merchant-portal offer `otp/request`, `otp/verify` and `google`; admin offers `login`. All three have `refresh`, `logout` and `session`. They refuse cross-origin posts (`Sec-Fetch-Site`/`Origin`), and sign out again any role the app does not serve (403 `ROLE_NOT_ALLOWED`).
- **`src/proxy.ts`** guards pages. Next.js 16 renamed `middleware.ts` to `proxy.ts`; it is the same mechanism. Pages are private unless listed in `publicPaths` (`src/lib/auth.ts`). The proxy refreshes an access token that has expired or will expire within 30 s, passes the new cookies to the page being rendered, enforces the app's roles, and sends everyone else to `/login?next=…`. It reads the role from the token without checking the signature: the apps do not hold the secret, and the API checks every call.
- **Server components** use `src/lib/server-auth.ts`: `getSession()`, `requireSession()`, and `getApi()`, a typed client that calls the API directly with the access token (a 401 redirects to the login page).
- **Client components** use `createBrowserApi({ loginPath })` from `@adamago/api-client/next/browser`. It calls `/api/backend/api/v1/…`, a route handler that adds the token from the cookie and forwards to the API. On a 401 it calls `/api/auth/refresh` once (shared by concurrent calls) and retries once; if that fails, it goes to the login page.

```ts
const api = createBrowserApi({ loginPath: "/login" });
const query = useQuery({ queryKey: ["me"], queryFn: () => unwrap(api.GET("/api/v1/me")) });
```

"Continue with Google" uses Google Identity Services. Create a *Web application* OAuth client, add each app's origin to its authorised JavaScript origins, set `GOOGLE_CLIENT_ID` in the app and add the same ID to the API's `GOOGLE_CLIENT_IDS`. Step by step: [docs/GOOGLE_SIGNIN.md](../docs/GOOGLE_SIGNIN.md).

## Errors, loading, i18n

- Failures are `ApiError`s (the backend error envelope, or `NETWORK_ERROR`/`TIMEOUT`). `describeApiError` maps the code, or the HTTP status, to a message key in the `errors` namespace, with the same wording as the mobile apps. Users never see the server's English `message`; only admin falls back to it for codes without a key.
- Failed mutations, and background refetches of queries that already have data, show a toast. Pass `meta: { silent: true }` to handle the error yourself. A first load that fails shows the page's error state.
- Every app has `error.tsx`, `global-error.tsx`, `not-found.tsx` and a root `loading.tsx` skeleton.
- next-intl without locale prefixes: the `NEXT_LOCALE` cookie (language switcher), else `Accept-Language`, else English. Shared messages live in `packages/ui/messages`, app messages in `apps/<app>/messages`; a test checks that `am` and `om` have the same keys and ICU arguments as `en`. Strings new to the web apps (not taken from the mobile ARBs) need review by a native speaker.

## Customer site (customer-web)

**Rendering and caching.** Pages live under `src/app/[locale]/`. `src/proxy.ts` runs the auth guard, then rewrites every page request internally to `/<locale>/…`; the locale comes from the `NEXT_LOCALE` cookie or `Accept-Language`, and visible URLs never contain it. The home page is rewritten to `/<locale>/home/<cell>`, where the cell is the chosen delivery location rounded to about 110 m ("default" is central Adama). Public pages read no cookies, so they are rendered once per locale (and per cell for the home page) and regenerated in the background at most every 60 s (ISR, `revalidate = 60`): home, `/m/[slug]` and `/m/[slug]/p/[productId]`, which has OpenGraph/Twitter tags with the product images. Search and the cart are static shells that load in the browser. Signed-in pages (checkout, orders, tracking, account) are rendered per request. The header learns about the session from `/api/auth/session`, and the theme is applied before first paint by a small inline script, because the cached HTML is the same for everyone.

**Location.** The header's picker (browser geolocation, a map pin, or a saved address) stores `{lat, lng, label}` in the `ag_loc` cookie. It holds no secret and is the only location an anonymous visitor has. The merchant page computes its distance in the browser.

**Cart.** Signed out, the cart is kept in `localStorage` (`src/lib/cart/local-cart.ts`, the one place the lint rule against browser storage is waived: it holds product choices, never tokens). Once a customer is signed in (dialog, sign-in page or Google), `CartMerge` posts each line to `POST /cart/items` with the line's own key as `Idempotency-Key`, so an interrupted merge cannot add a line twice. Lines the API refuses are dropped, with a toast.

**Checkout and payment.** Quote (`POST /checkout/quote`, re-quoted before it expires) → place (`Idempotency-Key` per quote and payment method) → `POST /payments/initiate` → the provider's page. The payment id is kept in the `ag_cust_pay` cookie. `/checkout/return` (set the API's `PAYMENT_RETURN_URL` to it) polls `GET /payments/{id}/status` until it is final, and never reads the provider's query parameters.

**Live tracking.** `/orders/[id]` opens the API's WebSocket with a one-time ticket from `POST /api/v1/realtime/tickets` (through `/api/backend`), so the access token stays in its cookie. On `order.updated` it reloads the order; `courier.location` moves the courier on the map (Leaflet + OpenStreetMap tiles from `MAP_TILE_HOSTS`). It reconnects with backoff and a new ticket, and polls every 5 s while the socket is down (every 30 s while it is up).

## End-to-end tests

`web/e2e` (`@adamago/e2e`) is its own package because `@playwright/test` is an optional peer of `next`. It runs the main customer path: browse, add to cart signed out, sign in with the dev code (cart merge), checkout, fake payment, and the tracking page showing `payment_confirmed` over a live socket. It needs the API with `ENV=dev`, `PAYMENT_PROVIDER=fake` and the dev seed (`make up`), and customer-web running (`pnpm --filter @adamago/customer-web build && … start`, or `dev`).

```sh
cd web/e2e
pnpm e2e:install                      # once: Playwright's Chromium
pnpm e2e                              # E2E_CUSTOMER_WEB_URL (default http://localhost:3000), E2E_API_URL (default http://localhost:8000)
```

The test picks a seeded merchant that is open now and skips when none is (seed opening hours, Africa/Addis_Ababa). The dev phone may request 5 codes an hour; the test waits out the 60 s resend cooldown but not the hourly limit.

`admin-parcel-return.spec.ts` (project `admin-desktop-chromium`) sends a picked-up parcel back to its sender from the admin dashboard. It sets the parcel up through the API: the dev customer pays with the fake provider, a seeded courier accepts the offer and picks the parcel up (photo to MinIO, pickup code). It also needs the admin app running (`E2E_ADMIN_URL`, default http://localhost:3001), the Celery worker (dispatch), `OTP_SHOW_CODE=true` (the couriers' codes), and an admin with `orders.manage` in `E2E_ADMIN_EMAIL` / `E2E_ADMIN_PASSWORD` (`python -m app.cli create-admin`). Without these it skips.

## Design tokens

`packages/ui` copies `design/tokens/build/{tokens.css,tailwind-preset.js,item-icon.tsx}`, `design/icons` and `design/fonts` into `src/design/` (git-ignored) on `pnpm install` and before every build. Each app loads the preset through `@adamago/ui/tailwind` and imports `@adamago/ui/styles.css`. Light or dark follows the OS; the theme toggle stores an override in the `ag_theme` cookie, and the server renders `<html data-theme>`. See `design/README.md` for the token rules.

## Environment and security headers

Every variable is server-only (no `NEXT_PUBLIC_`) and checked with zod in `next.config.ts`, so `next build`, `next dev` and `next start` stop on a missing or invalid one. See each app's `.env.example`.

`next.config.ts` sets CSP (self, the API, `IMAGE_HOSTS`, `MAP_TILE_HOSTS`, `UPLOAD_HOSTS` (merchant-portal: presigned uploads straight to storage), and Google Identity Services where used), `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `X-Content-Type-Options` and `Cross-Origin-Opener-Policy`. `script-src` allows `'unsafe-inline'` because Next.js inlines its bootstrap scripts; nonces would need per-request rendering.

Next.js evaluates `headers()` at build time, so the CSP host lists are fixed in the build output. Build-once deployment (AGENTS.md section 8) therefore needs the same API, image and map hosts in every environment, or the CSP moved into `proxy.ts`.
