# AdamaGo mobile

Flutter workspace (pub workspaces + [melos](https://melos.invertase.dev) 8) with one shared package and three apps.

```
mobile/
  pubspec.yaml            workspace root + melos scripts
  analysis_options.yaml   lints for every package
  packages/core/          shared code (below)
  packages/core/example/  component demo: every widget in light and dark, no backend
  apps/customer/          com.adamago.customer[.dev|.staging]
  apps/courier/           com.adamago.courier[.dev|.staging]
  apps/merchant/          com.adamago.merchant[.dev|.staging]
  tool/                   design sync, format check, signing fingerprints
```

The merchant app handles orders on a shop phone or tablet (below); registration and product editing stay in the web portal. The customer app covers first launch to payment, order tracking and the profile; the courier app covers registration, going online, offers, deliveries and earnings (both below).

## Setup

Requirements: Flutter 3.47.8 (stable; CI pins it), JDK 17 for Android builds, and Xcode for iOS.

```sh
dart pub global activate melos 8.11.0
cd mobile
melos bootstrap
```

`melos bootstrap` runs `pub get` for the whole workspace, then:

- **pre:** `tool/sync_design.sh` copies `design/tokens/build/adamago_tokens.dart`, `adamago_item_icons.dart`, `design/icons/` and `design/fonts/` into `packages/core` (not committed twice);
- **post:** `melos run generate`, which generates the localizations (`flutter gen-l10n`) and the freezed/json code (`build_runner`).

Run `melos bootstrap` again after pulling changes to the design tokens, ARB files or models.

| Command | What it does |
| --- | --- |
| `melos run generate` | Regenerate l10n and freezed/json code |
| `melos run analyze` | `flutter analyze --fatal-infos` in every package |
| `melos run format:check` | `dart format` check, generated files excluded (`sh tool/format.sh` formats) |
| `melos run test` | Tests of every package that has a `test/` folder |
| `melos run sync:design` | Copy tokens and fonts from `design/` |

## Running an app

Every run and build names a flavor config:

```sh
cd apps/customer
flutter run --dart-define-from-file=config/dev.json
flutter build apk --release --dart-define-from-file=config/prod.json
```

Do not pass `--flavor`. The flavor comes from the config file alone, the same way on Android and iOS.

| Key | Used by | dev / staging / prod |
| --- | --- | --- |
| `FLAVOR` | Dart, crash reports `environment` | `dev`, `staging`, `prod` |
| `APP_NAME` | launcher label (Android `@string/app_name`, iOS `CFBundleDisplayName`) | "AdamaGo Dev", "AdamaGo Staging", "AdamaGo" (Courier/Merchant likewise) |
| `APP_ID_SUFFIX` | Android `applicationIdSuffix`, iOS bundle ID suffix | `.dev`, `.staging`, empty |
| `API_BASE_URL` | REST base, with `/api/v1` | dev: `http://10.0.2.2:8000/api/v1` (the host from the Android emulator) |
| `WS_URL` | realtime `/ws` | dev: `ws://10.0.2.2:8000/ws` |
| `SENTRY_DSN` | crash reporting; empty disables it | |
| `GOOGLE_SERVER_CLIENT_ID` | OAuth **web** client ID (the ID-token audience the API checks); empty hides the Google button | |
| `GOOGLE_IOS_CLIENT_ID`, `GOOGLE_IOS_REVERSED_CLIENT_ID` | iOS Google Sign-In client and its URL scheme | |
| `MAP_PROVIDER` | customer address picker map: `osm` (`flutter_map` with `MAP_TILE_URL` tiles) or `google` (Google Maps); empty means `osm`, anything else fails at start-up | `osm` |
| `GOOGLE_MAPS_API_KEY` | Google Maps key, Android `com.google.android.geo.API_KEY` and iOS `GMSApiKey` (needed only with `MAP_PROVIDER=google`; restrict it to the app IDs in Google Cloud Console) | empty |
| `MAP_TILE_URL`, `MAP_ATTRIBUTION` | customer map picker: tile URL template (`{z}/{x}/{y}`) and the credit the provider requires; optional | OpenStreetMap's public tiles in every flavor for now. Their [usage policy](https://operations.osmfoundation.org/policies/tiles/) allows light use only: switch to a commercial or self-hosted tile server before a public release |
| `WEB_PORTAL_URL` | merchant app: links to the merchant web portal (registration, products); empty hides the links | dev: `http://10.0.2.2:3001`; staging/prod: placeholders |

The staging and prod hosts are placeholders (`api.staging.example.com`, `api.example.com`) until deployment exists. None of these values is a secret: they ship inside the app. Keep real keys out of the repo anyway (AGENTS.md).

Dev variants:
- **iOS simulator:** it reaches the host as `localhost`, not `10.0.2.2`. Copy `config/dev.json` to `config/dev.local.json`, change the two URLs, and run with that file. `*.local.json` is git-ignored.
- **Physical device:** use the computer's LAN IP in the same way.

**How the values reach native code.**
- **Android:** Flutter passes every define to Gradle as the base64 `dart-defines` property, and `android/app/build.gradle.kts` decodes it.
- **iOS:** Flutter passes it as the `DART_DEFINES` build setting. A scheme pre-action (`ios/scripts/dart_defines_to_xcconfig.sh`) writes it to `ios/Flutter/DartDefines.xcconfig`. `Debug.xcconfig` and `Release.xcconfig` include that file, and `Info.plist` and `PRODUCT_BUNDLE_IDENTIFIER` read it.

Without a config file, both platforms fall back to the dev application ID, so such a build can never overwrite the production app. The Dart side refuses to start without `FLAVOR`, `APP_NAME`, `API_BASE_URL` and `WS_URL`.

## Google Sign-In

`packages/core` uses `google_sign_in` 7 (Credential Manager on Android). The app sends the ID token to `POST /auth/google`. If the account has no verified phone (`user.phone_verified == false`), the app opens the add-phone step (`/me/phone/otp/*`). Any later `403 PHONE_REQUIRED` can open it too, via `openAddPhone(context)`. A closed Google dialog is not an error and shows nothing.

In Google Cloud Console, in the project that owns the API's `GOOGLE_CLIENT_IDS`:

1. **Web client:** put its ID in every config's `GOOGLE_SERVER_CLIENT_ID`, and in the API's `GOOGLE_CLIENT_IDS`.
2. **Android clients:** one per package name and signing key, so up to 9 (3 apps × 3 flavors). `sh tool/signing_fingerprints.sh` prints the SHA-1/SHA-256 of your debug keystore and the package names. Run it with `KEYSTORE=… ALIAS=…` for the upload key. For Play releases, also register the Play **app signing** SHA-1 from the Play Console. Every developer's debug keystore differs, so register each one for `.dev`, or share one team debug keystore.
3. **iOS clients:** one per bundle ID. Put the client ID in `GOOGLE_IOS_CLIENT_ID` and the reversed ID (`com.googleusercontent.apps.…`) in `GOOGLE_IOS_REVERSED_CLIENT_ID`. It becomes the app's URL scheme.

No `google-services.json` or `GoogleService-Info.plist` is needed.

## What `packages/core` provides

| Area | Main types |
| --- | --- |
| Entry point | `bootstrap(roleHint:, home:)`: flavor config, crash reporting, `runZonedGuarded`, `FlutterError.onError`, `ProviderScope` |
| API | `createApiClient`: Dio with 15 s connect and 30 s receive timeouts, plus these interceptors: `X-Request-ID`; `Accept-Language`; bearer token with a single-flight refresh on 401 (concurrent requests queue, and the session ends if the refresh is rejected); retry with backoff for GET and for POST with `Idempotency-Key` (3 tries, network errors, 502, 503 and 504 only) |
| Errors | sealed `AppFailure` (`NoConnectionFailure`, `TimeoutFailure`, `ServerFailure` from the error envelope, `SessionExpiredFailure`, `CancelledFailure`, `UnknownFailure`). `failure.message(l10n)` is the only error text the UI shows |
| Auth | `SecureTokenStore` (Keystore/Keychain), `sessionProvider` (Riverpod), `PhoneEntryScreen` and `OtpCodeScreen` (phone, Google, add-phone, resend countdown), `EthiopianPhone` (same rules as the API) |
| Models | freezed models of the API schemas (user, address, merchant, product, cart, order, order history), `Money` (integer santim: "ETB 1,250.00", "1,250.00 ብር" in Amharic) |
| l10n | ARB files `en`, `am`, `om` (`lib/src/l10n/arb`); `localeControllerProvider` saves the choice and sends it to `PATCH /me`; Material strings fall back to English for `om` |
| Realtime | `RealtimeClient` for `/ws`. Reconnects with backoff (1 s up to 30 s); answers pings, with a 60 s silence watchdog; handles close codes 4401, 4403 and 4429. Listeners keep one event stream across reconnects. `realtimeReconnectsProvider` tells screens to refetch after a reconnect |
| Catalog | `BrowseApi` (`/merchants`, `/merchants/{id}`, `/merchants/{id}/products`, `/search` with `CancelToken`), `AddressApi` (`/me/addresses`), `CartApi` (`POST /cart/items` with `Idempotency-Key`); `ProductSelection` (option groups: `required` means at least one, pick-one groups replace, multi-choice stops at `max_select`; price in santim); `nextOpening` / `hoursToday` (wall-clock hours in Addis Ababa, UTC+3) |
| Location | `LocationService` (`geolocator`; permission, GPS off, 10 s timeout, last known position as fallback), `locationServiceProvider` (override with a fake in tests) |
| UI | AdamaGo themes from the design tokens (follows the system unless overridden in settings), bundled Plus Jakarta Sans, Noto Sans and Noto Sans Ethiopic, Phosphor icons as `AgIcons` (regular) and `AgIconsFill` (fill), components from Design Brief §3 (`Ag*` widgets), the `ConnectivityBanner`, and `ComponentGalleryScreen` |

The Amharic and Afaan Oromo strings need a native-speaker review before release.

**Icons.** The Design Brief allows one icon set, Phosphor. The `phosphor_flutter` package (2.1.0, the latest) no longer compiles, because `IconData` is a `final` class in current Flutter. So `packages/core` bundles the two Phosphor fonts it needs (`assets/icons/phosphor/`, MIT, with `SHA256SUMS`) and lists the icons in use in `lib/src/ui/icons.dart`. To add an icon, copy its code point from [phosphoricons.com](https://phosphoricons.com) or from `phosphor_flutter`'s `phosphor_icons_regular.dart`/`phosphor_icons_fill.dart`. Release builds tree-shake both fonts down to the icons used.

## Customer app

| Route | Screen |
| --- | --- |
| `/welcome` | language, on a new install (previewed before it is saved) |
| `/sign-in` | the shared phone OTP / Google sign-in |
| `/location` | delivery location: explains the permission, then GPS, a pin on the map (`/location/map`) or a saved address. When access is refused, blocked or GPS is off, it says so and offers the other two (and the system settings when needed) |
| `/` | home: address bar, search entry, category chips, promo banners, nearby merchants (infinite scroll, pull to refresh) |
| `/search` | 300 ms debounce, recent searches on the device, merchants and products |
| `/m/:idOrSlug` | merchant: header, hours, sticky section tabs, products; a closed merchant shows its next opening time and Add is disabled. Products open the product sheet |
| `/orders`, `/orders/:id` | active and past orders; one order: live status, courier, map while the courier carries it, delivery code, receipt, cancel, rating |
| `/orders/:id/complaint` | report a problem |
| `/profile` | profile and settings |

The order is enforced by `customerRoute` (`lib/src/routes.dart`): language → sign-in (→ add phone) → delivery location → home. The chosen location is kept in shared preferences and cleared on sign-out; recent searches are kept per account.

Promo banners: the API has no banner endpoint yet, so `promoBannersProvider` returns nothing and the strip stays hidden.

Images: `AgImage` decodes each image at the size it is shown, which keeps memory low on low-end phones. The API serves original files, so downloads are full size until the server offers resized variants.

## Courier app

`/` is a gate that picks the screen from the account and `GET /couriers/me`: not a courier account (the API keeps an existing user's role) → sign-out; no profile → registration; `draft` → application (documents, submit); `submitted` → pending; `rejected` → the reason, then `/application` to fix and resubmit; `suspended` → suspended; `approved` → home.

| Route | Screen |
| --- | --- |
| `/register` | the details (`extra`: the profile to edit) |
| `/application` | documents and submit, after a rejection |
| `/permissions` | precise location (required), background location, notifications: one step at a time, each explained; pops `true` when the courier can go online |
| `/offer` | the incoming offer, full screen: countdown, earning, distances, mini map; accept or decline with a reason |
| `/delivery` | the active delivery: steps in order, Navigate, items, delivery code, report an issue |
| `/earnings` | available and pending balance with Withdraw, totals (today, week, month), delivery and package history, payouts with the weekly payout switch |
| `/payout-account` | where payouts are sent; a change is confirmed with an SMS code |

**Documents.** Camera or gallery (`image_picker`; no `CAMERA` permission, the camera app is used through an intent). Every photo is re-encoded as JPEG under 1.5 MB (`flutter_image_compress`), which also drops EXIF and its GPS position. Then presign → PUT with progress → confirm → attach. Retry reuses the compressed photo with a new presigned URL.

**Online and location.** The toggle shows only what the server confirmed. While online, `LocationTracker` sends a point every 10 s or after 30 m, whichever comes first (the OS filters mean "both", so the app applies the rule), never more than one every 3 s (the API's limit). Without network it keeps only the newest point and sends it when the network returns; points older than 2 minutes are dropped. Android tracks in geolocator's foreground service (`foregroundServiceType="location"`) with a persistent notification; iOS uses the `location` background mode with the blue indicator. Battery: balanced accuracy with a 30 m distance filter without an order, high accuracy during a delivery.

**Forced offline.** A location call answered 409 `INVALID_COURIER_STATUS`, or a check that finds the courier offline (every 60 s, on realtime events and on resume), stops tracking and says why. The API does not take stale couriers offline; it stops offering orders after 2 minutes without a location, so the app shows why no orders arrive (no network, location off, permission removed, no fix).

**Offers and deliveries.** The server is the only source of an offer: WebSocket events, a high-priority FCM data message and a 10 s poll while online all reload `GET /courier/offers/current`. A new offer rings and opens `/offer` from any screen. A restart mid-delivery reopens `/delivery`; home shows a banner back to it. The delivery code is sent only when the courier presses Confirm, because tries are limited.

Permissions: `permission_handler` is used on Android only (background location, notifications), so iOS needs no Podfile permission macros.

## Merchant app

`/` is a gate on the account and `GET /merchants/me`: not a store account → sign-out; no store → a link to the web portal; staff of several stores pick one (kept on the device, sent as `merchant_id`); a store that is not `approved` shows its status, the rejection reason and the portal link. An approved store gets four sections (a bottom bar, a side rail from 720 dp wide): **Orders**, **Products**, **Today**, **Settings**. `/orders/:id` is the order detail.

**Orders.** Tabs New / Preparing / Ready / Completed (today, Addis Ababa). New orders show the time left before auto-reject from the API's `accept_deadline_at`. The detail lists items with options and notes; accept with a prep time (10/15/20/30/45 min, the store's default preselected), reject with a reason (a note for "other"), then preparing and ready. A 409 reloads the order and says it changed. Lists reload on realtime `order.updated`, on reconnect and on resume, and poll every 15 s only while the socket is down.

**New-order alarm.** The new-order push is data-only on Android (high priority). The app, or the background handler when it is not running, shows a notification on the `new_orders_v1` channel: the alarm audio stream, the insistent flag (sound and vibration repeat until cancelled), a full-screen intent over the lock screen (`USE_FULL_SCREEN_INTENT`; Android 14+ asks once to allow it), and a timeout 30 s after the latest deadline. In the app a full-screen overlay rings until someone taps "Stop the sound and view" or opens the order; acknowledged ids are kept on the device. The order list decides: the alarm stops once no unacknowledged order is new (accepted elsewhere, rejected, timed out). iOS gets a normal time-sensitive alert: iOS has no looping alarm for apps.

**Products** lists the catalog with search and availability switches, and "mark all shown" available or sold out (`POST /merchants/{id}/products/availability`, 200 ids a call). **Today** shows sales from today's orders; the owner also sees earnings and the pending payout, and opens **Earnings** (`/earnings`, also from Settings): balances, Withdraw, the weekly payout, the payout account and every payout (core's `src/payouts/`, shared with the courier app). **Settings**: keep the screen awake (counter tablets, `wakelock_plus`, kept on the device), store open/closed (also in the Orders bar; closing asks first), full-screen alerts, the portal, language, theme, sign out.

Android: `compileSdk = 37` (flutter_local_notifications 23), core library desugaring, and the alarm sound in `res/raw/new_order_alarm.wav`.

## Crash reporting

Sentry starts when `SENTRY_DSN` is set. It sends no user, IP, request bodies, headers or screenshots. Phone numbers, bearer tokens, JWTs, `token=` query values and 4–6 digit codes are redacted from messages, exception values and breadcrumbs.

## CI

The `mobile` job in `.github/workflows/ci.yml` runs when `mobile/`, `design/tokens/build/`, `design/icons/` or `design/fonts/` change. It uses pinned Flutter with the SDK and pub caches, and runs:

1. `melos bootstrap`
2. the format check
3. `flutter analyze`
4. the tests
5. a debug APK build of each app (dev flavor)
