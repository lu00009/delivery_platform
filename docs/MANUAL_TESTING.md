# Manual testing guide

How to run the backend, the three mobile apps and the three web apps on your machine, and which flows to click through for each role. Tick the boxes as you go.

What exists today:

| Surface | Role | State |
| --- | --- | --- |
| Mobile: customer app | customer | Full: onboarding → browse → cart → pay → track → rate/complain, and send a package |
| Mobile: courier app | courier | Full: register → documents → payout account → approval → online → offers (orders and parcels) → delivery → earnings |
| Mobile: merchant app | merchant owner / staff | Orders, products availability, today, settings |
| Web: admin (port 3001) | admin (4 admin roles) | Orders, parcels, live map, complaints, merchants, couriers, customers, finance, reports, promo codes, categories, zones, landmarks, settings, admin users, audit log |
| Web: customer-web (3000) | customer | Browse, search, cart, checkout, orders and tracking, account |
| Web: merchant-portal (3002) | merchant owner / staff | Registration, menu, orders, earnings, reports, settings |

Merchants register and edit their products in the web portal, not in the merchant app. The API itself can be tried in Swagger at http://localhost:8000/docs.

---

## 1. Start the backend (always first)

From the repo root:

```sh
make up                                            # builds and starts db, redis, minio, api, worker, beat
make migrate                                       # apply migrations
docker compose -f infra/docker-compose.dev.yml --env-file .env exec api python -m app.cli seed-dev
docker compose -f infra/docker-compose.dev.yml --env-file .env exec api \
  python -m app.cli create-admin --email admin@example.com --phone 0911000001 --full-name "Super Admin"
# prompts for a password; add --role operations|finance|support for other admin roles
```

Check: http://localhost:8000/api/v1/health answers, http://localhost:8000/docs opens.

Keep a log window open during every test, because SMS codes are printed there:

```sh
make logs s=api          # look for "sms_console" lines: the OTP code is in the text
make logs s=worker       # Celery: dispatch, timeouts, push (fake push is logged too)
```

### Test accounts created by `seed-dev`

| Who | Phone | Sign-in code |
| --- | --- | --- |
| Customer (with a default address) | `0900000000` (+251900000000) | `000000` always, in dev |
| Owner, Adama Burger House (food, burgers with options) | `0900000101` | from the api log |
| Owner, Nafyad Grocery (closed Sundays) | `0900000102` | from the api log |
| Owner, Medhin Pharmacy (open 08:00–02:00) | `0900000103` | from the api log |
| Courier Abebe (motorbike, approved) | `0900000201` | from the api log |
| Courier Chaltu (bicycle, approved) | `0900000202` | from the api log |
| Admin | the email you gave `create-admin` | the password you typed |

Rules worth knowing before you test:

- **A phone keeps the role it first signed in with.** `role_hint` only matters for a brand-new phone. To test a *new* courier or customer, use an unused number such as `0900000301`, `0900000302`, … and take the code from the api log.
- OTP request is rate limited: 1 per 60 s and 5 per hour per phone. If you hit `RATE_LIMITED`, wait or use another number.
- Payments use the **fake** provider (`PAYMENT_PROVIDER=fake`): paying opens a local page with **Success** and **Fail** buttons. To test with Chapa's test mode instead, see [payments.md](payments.md).
- Push uses the **fake** provider: notifications are logged, not delivered to the phone (realtime WebSocket still works).
- Money is shown in ETB; all times in the apps are Addis Ababa time.

---

## 2. Run the mobile apps

One-time setup:

```sh
dart pub global activate melos 8.11.0
cd mobile
melos bootstrap            # pub get + design sync + l10n + freezed codegen
```

Run each app (one terminal per app, or one emulator per app):

```sh
cd mobile/apps/customer && flutter run --dart-define-from-file=config/dev.json
cd mobile/apps/courier  && flutter run --dart-define-from-file=config/dev.json
cd mobile/apps/merchant && flutter run --dart-define-from-file=config/dev.json
```

Never pass `--flavor`. Pick the config file for your device:

| Device | Config | Notes |
| --- | --- | --- |
| Android emulator | `config/dev.json` | reaches your machine as `10.0.2.2` |
| iOS simulator / desktop | `config/dev.local.json` | copy of `dev.json` with `localhost` in `API_BASE_URL` and `WS_URL`; git-ignored |
| Physical phone | `config/dev.local.json` with `localhost`, over USB with `adb reverse` (below) | or put your computer's LAN IP in it (e.g. `http://192.168.1.20:8000/api/v1`), with phone and computer on the same Wi-Fi |

**Emulator and phone caveats** (otherwise images and the fake payment page will not load):

- In `.env`, `PUBLIC_API_BASE_URL` and `S3_PUBLIC_ENDPOINT_URL` are `localhost`. A phone/emulator cannot open `localhost` on your computer. For mobile testing set them to the address the device uses (`http://10.0.2.2:8000` / `http://10.0.2.2:9000` for the Android emulator, or your LAN IP), then `docker compose -f infra/docker-compose.dev.yml --env-file .env up -d api worker`. Put them back to `localhost` for web testing.
- The API ports are published on `127.0.0.1` only. A **physical phone** cannot reach them until you change the bind address in `infra/docker-compose.dev.yml` (or use `adb reverse tcp:8000 tcp:8000` and `adb reverse tcp:9000 tcp:9000` over USB and keep `localhost` URLs).

Tip: to test the whole order flow you need three apps at once. Easiest: customer on one emulator, courier on a second emulator, merchant on a third emulator or as a desktop/Chrome build (`flutter run -d linux` / `-d chrome`), or use a physical phone for one of them.

---

## 3. Run the web apps

One-time setup:

```sh
cd web
corepack enable
pnpm install
cp apps/admin/.env.example           apps/admin/.env.local
cp apps/customer-web/.env.example    apps/customer-web/.env.local
cp apps/merchant-portal/.env.example apps/merchant-portal/.env.local
```

Run:

```sh
pnpm dev                                          # all three
pnpm --filter @adamago/admin dev                  # only admin  → http://localhost:3001
pnpm --filter @adamago/customer-web dev           # customer    → http://localhost:3000
pnpm --filter @adamago/merchant-portal dev        # merchant    → http://localhost:3002
```

"Continue with Google" needs a real Google client ID: see [GOOGLE_SIGNIN.md](GOOGLE_SIGNIN.md). Without one, use the phone code.

---

## 4. Flows to test, by role

### 4.1 Customer — mobile app

**Onboarding and sign-in**
- [ ] Fresh install shows language picker (English / አማርኛ / Afaan Oromoo); text changes before saving.
- [ ] Sign in with `0900000000` / `000000`.
- [ ] Wrong code shows "attempts remaining"; 5 wrong codes blocks the code.
- [ ] Resend button counts down 60 s.
- [ ] Sign in with a courier or merchant phone → refused as wrong account type.
- [ ] Location screen: allow GPS → home. Deny permission → offers map pin or saved address. GPS off → says so.

**Browse**
- [ ] Home shows the 3 seeded merchants with distance, rating, open/closed badge.
- [ ] Category chips Food / Groceries / Pharmacy filter the list. Pull to refresh works.
- [ ] Search "burger": results appear after typing stops; recent searches remembered.
- [ ] Open Adama Burger House: section tabs, products, hours.
- [ ] Open a closed merchant (e.g. Nafyad Grocery on Sunday): shows next opening, Add disabled.
- [ ] Product with options (Classic Beef Burger): required group must be chosen, price updates with options.

**Cart and checkout**
- [ ] Add items from 2 merchants: cart groups them, each is a separate delivery.
- [ ] Change quantity, remove a line.
- [ ] Cart problems: in the merchant app mark a product sold out (or change its price in the merchant portal) → cart shows the problem with a one-tap fix; checkout disabled until fixed.
- [ ] Pick address: saved address, add a new one on the map.
- [ ] Quote shows subtotal, delivery fee, service fee, total per merchant.
- [ ] Promo code (create one in the admin app, Promo codes): valid applies, invalid shows error.
- [ ] Pay → fake checkout page opens → **Success** → order confirmed.
- [ ] Pay → **Fail** → order stays unpaid, "Try again" starts a new attempt and can succeed.
- [ ] Leave an order unpaid 30 min → cancelled automatically (`PAYMENT_TIMEOUT`), stock restored.

**Orders and tracking** (needs merchant + courier apps running, see 4.5)
- [ ] Orders list shows active and past.
- [ ] Order detail updates live (no refresh) as merchant accepts / prepares / readies.
- [ ] Preparation estimate shown in Addis Ababa time.
- [ ] Courier card appears after a courier accepts; Call button works while courier is on the order.
- [ ] Map shows courier only after pickup.
- [ ] 4-digit delivery code shown in large digits.
- [ ] Cancel with a reason while allowed (before merchant accepts) → refunded.
- [ ] After delivery: rate merchant and courier; report a problem (complaint form).
- [ ] Airplane mode: offline banner shows, screens recover when back online.

**Profile**
- [ ] Edit name and email; email used by another account → error.
- [ ] Change language → whole app and next OTP SMS (in log) switch language.
- [ ] Theme light/dark. Saved addresses add/edit/delete/default.
- [ ] Sign out → back to sign-in, location cleared.

**Send a package** (only while parcels are on in admin Settings)
- [ ] Home shows "Send a package": pickup → drop-off and recipient → item → review → pay **Success**.
- [ ] Tracking shows the pickup code; "share" opens the phone's share sheet with the tracking link.
- [ ] Cancel before pickup shows the fee before you confirm.

### 4.2 Courier — mobile app

**New courier registration** (use an unused phone, e.g. `0900000301`)
- [ ] Sign in → registration form. Plate number required for a motorbike or car, not asked for a bicycle. Leave everything empty and continue → each field says what is missing.
- [ ] Application: each required document tile → camera or gallery → upload progress → done. Kill network mid-upload → retry works.
- [ ] Payout account: bank or Telebirr. Submitting is refused until it is filled in.
- [ ] Submit → "pending" screen.
- [ ] In admin web reject with a reason → app shows reason → fix documents → resubmit.
- [ ] In admin web approve → app shows home.
- [ ] In admin web suspend → app shows suspended screen.

**Going online** (use seeded `0900000201`)
- [ ] Permissions screen: precise location, background location, notifications, one at a time.
- [ ] Toggle online → status only changes after server confirms; persistent location notification on Android.
- [ ] Turn location off while online → app explains why no offers arrive.
- [ ] Go offline works; going offline during a delivery is refused.

**Offers and delivery**
- [ ] Customer places + pays an order, merchant accepts and marks ready-ish → courier gets full-screen offer that rings, with countdown, earning, distances, mini map.
- [ ] Let offer time out → it goes to the other courier (log in Chaltu `0900000202` on a second device to see it).
- [ ] Decline with a reason → offer passes on.
- [ ] Accept → delivery screen with steps: arrived at merchant → picked up (locked until merchant marks Ready) → arrived at customer → enter customer's 4-digit code → delivered.
- [ ] Wrong code → error with tries left.
- [ ] Kill the app mid-delivery and reopen → returns to delivery screen.
- [ ] Report an issue from delivery screen.
- [ ] Parcel offer ("Package" card): arrive at pickup → take a photo of the item → sender's pickup code → drop-off → recipient's code.
- [ ] Earnings: today/week/month totals and delivery history update after delivering.

### 4.3 Merchant — mobile app (seeded owner `0900000101`)

- [ ] Sign in → orders inbox (store is approved).
- [ ] Customer/courier phone → "not a store account". New phone → "no store" with portal link.
- [ ] New paid order rings (full-screen overlay) until "Stop the sound and view".
- [ ] Countdown to auto-reject shown; let it expire → order auto-rejected and customer refunded.
- [ ] Accept with prep time (10/15/20/30/45) → moves to Preparing; customer sees it live.
- [ ] Reject with reason ("other" requires a note) → customer refunded.
- [ ] Preparing → Ready → courier offered.
- [ ] Completed tab shows today's delivered orders.
- [ ] Accept the same order on two devices → second gets "order changed" and reloads.
- [ ] Products: search, toggle availability, "mark all shown" sold out / available → customer app reflects it.
- [ ] Today: sales; owner also sees earnings and pending payout.
- [ ] Settings: store open/closed (closing asks to confirm; customer app shows closed), keep screen awake, language, theme, sign out.

### 4.4 Admin — web app (http://localhost:3001)

Create one admin per role with `create-admin --role …` and repeat the permission checks.

**Login**
- [ ] Email + password works; wrong password shows error.
- [ ] Customer/merchant phone login does not exist here; a non-admin token is refused.

**Overview**
- [ ] Totals, today's orders by status, sales, earnings, needing attention. Refreshes every 30 s.

**Merchants / Couriers**
- [ ] List: search, filters, sort, paging; the URL keeps the state (reload keeps it).
- [ ] Detail: info, map pin, documents preview (images and PDF).
- [ ] Approve, reject (reason required), suspend, reactivate — check the mobile app reacts (see 4.2 / 4.3).

**Orders, parcels and complaints**
- [ ] Orders: filters, detail, "needs attention"; cancel or fail an order with a refund choice, reassign the courier.
- [ ] Parcels: the same for a parcel, including a return to the sender.
- [ ] Live map shows online couriers.
- [ ] Complaint sent from the customer app appears and can be resolved.

**Finance and reports**
- [ ] Finance shows what is owed to merchants and couriers and where to pay it ("Pay to"); create a payout and mark it paid.
- [ ] Reports open for a date range and download as CSV.

**Setup**
- [ ] Promo codes, categories, zones and landmarks can be added and edited.
- [ ] Settings: change a fee → the next checkout quote uses it.

**Customers**
- [ ] Search by phone digits, name, email. Detail shows order totals and history.
- [ ] Suspend with reason → customer app is signed out and cannot sign in. Reactivate → can sign in again.

**Admin users** (super_admin only)
- [ ] Create admin with a role, change role, deactivate/reactivate.
- [ ] Cannot change yourself; cannot deactivate the last active super admin.

**Audit log**
- [ ] Every approve/reject/suspend/role change above appears, with before/after; filters by admin, entity, action, dates.

**Role permissions — what each role should see**

| Page / action | super_admin | operations | finance | support |
| --- | --- | --- | --- | --- |
| Overview | ✔ | ✔ | ✔ | ✔ |
| Merchants / couriers list | ✔ | ✔ | ✔ (read-only) | ✔ (read-only) |
| Approve / reject / suspend merchants, couriers | ✔ | ✔ | ✘ hidden | ✘ hidden |
| Customers list | ✔ | ✔ | ✔ (read-only) | ✔ |
| Suspend / reactivate customers | ✔ | ✔ | ✘ hidden | ✔ |
| Orders, parcels, live map | ✔ | ✔ | ✔ (read-only) | ✔ (read-only) |
| Complaints | ✔ | ✔ | ✘ not in menu | ✔ |
| Finance | ✔ | ✘ not in menu | ✔ | ✘ not in menu |
| Reports | ✔ | ✔ | ✔ | ✘ not in menu |
| Promo codes, categories, zones, landmarks, settings | ✔ | ✘ not in menu | ✘ | ✘ |
| Admin users | ✔ | ✘ not in menu | ✘ | ✘ |
| Audit log | ✔ | ✘ not in menu | ✘ | ✘ |

- [ ] For each role, opening a forbidden page by URL (e.g. `/admins` as support) shows "no permission", not data.

### 4.5 Full end-to-end order (all roles together)

Run: backend + customer app + merchant app (`0900000101`) + courier app (`0900000201`, online) + admin web.

1. [ ] Customer adds Classic Beef Burger (with options) from Adama Burger House, checks out, pays **Success**.
2. [ ] Merchant app rings → accept with 15 min.
3. [ ] Customer sees "Accepted / Preparing" live with estimate.
4. [ ] Merchant marks Preparing → Ready.
5. [ ] Courier gets offer → accept. Customer sees courier card.
6. [ ] Courier: arrived at merchant → picked up. Customer sees map with courier.
7. [ ] Courier: arrived at customer → enters customer's delivery code → delivered.
8. [ ] Customer rates merchant and courier. Courier earnings and merchant "Today" update.
9. [ ] Admin overview counts the delivered order and sales.

Variants worth one run each: two-merchant cart (two orders, one payment), merchant rejects, no courier accepts (order shows under "needs attention" in admin Orders), customer cancels before accept.

### 4.6 Customer — web (http://localhost:3000)

- [ ] Without signing in: home, a store page, search, add to cart.
- [ ] Sign in with `0900000000` / `000000` → the cart is kept.
- [ ] Checkout → pay **Success** → the return page confirms; the order shows under Orders and updates live.
- [ ] Courier/merchant phone → refused with role error and signed out.
- [ ] Language switcher en / am / om; theme toggle.
- [ ] Private page without login → redirected to `/login?next=…`, back after login.
- [ ] Sign out.

### 4.7 Merchant — web portal (http://localhost:3002)

- [ ] Sign in with `0900000101` (code from log) → orders.
- [ ] New phone → registration: business, map pin, hours, documents, payout account → submit → approve it in admin.
- [ ] Menu: add a section and a product with photos and options; CSV import shows errors per row.
- [ ] Orders: accept with a preparation time, reject with a reason, live updates.
- [ ] Earnings, reports and settings (hours, open/closed, staff by phone). Staff see only orders and menu.
- [ ] Customer phone → refused.
- [ ] Language switcher, theme, sign out, redirect when not signed in.

---

## 5. Checks for every screen / page

Apply on each screen you visit:

- [ ] **Loading:** skeleton or spinner (slow it with Chrome DevTools "Slow 3G" or a bad emulator network).
- [ ] **Empty:** e.g. new customer with no orders, merchant with no orders today.
- [ ] **Error:** stop the API (`docker compose -f infra/docker-compose.dev.yml --env-file .env stop api`) → friendly error + retry; start it again → recovers.
- [ ] **Offline (mobile):** airplane mode → offline banner.
- [ ] **Languages:** switch to Amharic and Afaan Oromo; no English left over, no cut-off text.
- [ ] **Dark mode:** readable everywhere.

---

## 6. Automated checks (before you finish)

```sh
make test && make lint                 # backend
cd web && pnpm lint && pnpm typecheck && pnpm test
cd mobile && melos run analyze && melos run test
```

## 7. Reset

```sh
make down                                                       # stop, keep data
docker compose -f infra/docker-compose.dev.yml --env-file .env down -v   # stop and wipe all data
```

After a wipe: `make up`, `make migrate`, `seed-dev`, `create-admin` again.
