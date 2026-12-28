# Test server on Render

How to put the whole platform online for testing, on free plans:

- the API, the background jobs and the database on [Render](https://render.com);
- the three web apps on Render;
- files (photos, documents) in [Cloudinary](https://cloudinary.com);
- the mobile apps to testers through [Firebase App Distribution](https://firebase.google.com/products/app-distribution).

This is a **test server** (`ENV=staging`):

- Sign-in codes are shown on the app screen. There is no SMS yet, so anyone can sign in as any phone number.
- Payments use the test checkout page with Success and Fail buttons. No money moves.
- Push notifications stay off until Firebase is set up (step 5).

Do not put real customers on it. [Going to production](#going-to-production) lists what changes for real users.

Everything is described in [`render.yaml`](../render.yaml) (a Render Blueprint). After the first setup, Render deploys each service by itself when a commit on `main` passes CI and changed that service's files.

## What you get, and the free-plan limits

| Service | Render name | What runs there |
| --- | --- | --- |
| API | `adamago-api` | FastAPI, Celery worker and beat in one service ([`backend/deploy/render-start.sh`](../backend/deploy/render-start.sh)); migrations run at every start |
| Admin | `adamago-admin` | `web/apps/admin` |
| Merchant portal | `adamago-merchant` | `web/apps/merchant-portal` |
| Customer website | `adamago-web` | `web/apps/customer-web` |
| Database | `adamago-db` | Postgres 16 with PostGIS |
| Redis | `adamago-kv` | Render Key Value: cache, Celery queue and results |

Limits of the free plans (Render, December 2026):

- **Sleep:** a free web service sleeps after 15 minutes without requests. The first request after that takes about a minute. While the API sleeps, background jobs stop too (order timeouts, notifications). Step 4 keeps it awake during the day.
- **750 hours a month for all free services together.** When they run out, Render suspends every free service until the 1st of the next month. A service uses hours only while awake. The API awake 18 hours a day uses about 560, which leaves about 190 for the three websites.
- **The free database is deleted 30 days after it is created**, with its data, unless you upgrade it (about $6 a month).
- **The free Redis keeps nothing on disk.** A restart loses queued jobs, cached data and sign-in rate limits, but no orders or accounts: those are in Postgres.
- **No shell on free services.** Admin accounts and test data are created from your computer (step 3).

Cloudinary's free plan holds 25 credits a month (about 25 GB of storage or traffic). Each file can be at most 10 MB; the apps already stop at 5 MB for images and 10 MB for PDFs.

## 1. Cloudinary

1. Sign up at cloudinary.com (free plan).
2. Open **Settings → API Keys** and copy the **API environment variable**. It looks like `cloudinary://123456789012345:abcDEF...@your-cloud-name`.
3. Add a folder name at the end, so test files stay together: `cloudinary://123456789012345:abcDEF...@your-cloud-name/adamago-staging`.

This is `CLOUDINARY_URL` in step 2. It holds a secret: paste it only into Render.

## 2. Create everything on Render

1. Sign up at render.com with your GitHub account and allow it to read this repository.
2. **New → Blueprint**, pick this repository and branch `main`. Render reads `render.yaml` and lists the services above.
3. Render asks for the values marked `sync: false`. The URLs are `https://<service name>.onrender.com`. If a name is already taken on Render, it adds a few characters to it; you then fix the URLs afterwards (end of this step).

   **adamago-api**

   | Variable | Value |
   | --- | --- |
   | `PUBLIC_API_BASE_URL` | `https://adamago-api.onrender.com` |
   | `PAYMENT_RETURN_URL` | `https://adamago-web.onrender.com/checkout/return` |
   | `CLOUDINARY_URL` | from step 1 |
   | `CORS_ORIGINS` | `https://adamago-admin.onrender.com,https://adamago-merchant.onrender.com,https://adamago-web.onrender.com` |
   | `GOOGLE_CLIENT_IDS` | your Google OAuth client IDs, comma-separated. Without Google sign-in, enter `none.apps.googleusercontent.com` (phone sign-in still works). |
   | `FCM_SERVICE_ACCOUNT_JSON` | leave empty until step 5 |

   **adamago-admin**: `API_BASE_URL` = `https://adamago-api.onrender.com`

   **adamago-merchant**

   | Variable | Value |
   | --- | --- |
   | `API_BASE_URL` | `https://adamago-api.onrender.com` |
   | `UPLOAD_HOSTS` | `https://adamago-api.onrender.com` (uploads go through the API to Cloudinary) |
   | `GOOGLE_CLIENT_ID` | your web OAuth client ID, or `none.apps.googleusercontent.com` |

   **adamago-web**

   | Variable | Value |
   | --- | --- |
   | `API_BASE_URL` | `https://adamago-api.onrender.com` |
   | `GOOGLE_CLIENT_ID` | as for the merchant portal |
   | `SITE_URL` | `https://adamago-web.onrender.com` |

4. **Apply.** The first build takes about 10 minutes. The API is ready when `https://adamago-api.onrender.com/api/v1/health` answers `{"status":"ok"}`.
5. If Render gave a service a different URL, correct every value above that names it: open the service, then **Environment**, edit, then **Save, rebuild and deploy**. The web apps read their variables when they are built, so they need a rebuild, not just a restart.

6. **Google sign-in** (skip it if you entered `none.apps.googleusercontent.com`). Google refuses sites it does not know: "Error 401: invalid_client, no registered origin". In the [Google Cloud console](https://console.cloud.google.com/apis/credentials), in the project that owns the client ID, open **APIs & Services → Credentials**, then the OAuth client with that ID (type **Web application**). Under **Authorized JavaScript origins** add `https://adamago-web.onrender.com` and `https://adamago-merchant.onrender.com`, without a path or a slash at the end, and save. It can take from a few minutes to a few hours to work. Nothing needs a new deploy.

Render generates the JWT and OTP secrets itself. They never appear in the repository.

## 3. First admin and test data

Free services have no shell, so run these from your computer. They use the dev stack's API container (`make up` first) with `DATABASE_URL` pointing at the Render database.

1. In Render, open **adamago-db → Connect → External**. Copy the **External Database URL**: `postgresql://adamago:PASSWORD@HOST.frankfurt-postgres.render.com/adamago`.
2. Change the start to `postgresql+asyncpg://` and add `?ssl=require` at the end:

   ```sh
   export RENDER_DB='postgresql+asyncpg://adamago:PASSWORD@HOST.frankfurt-postgres.render.com/adamago?ssl=require'
   ```

3. Create the first admin. It asks for the password twice.

   ```sh
   docker compose -f infra/docker-compose.dev.yml --env-file .env run --rm --no-deps \
     -e DATABASE_URL="$RENDER_DB" api \
     python -m app.cli create-admin --email you@example.com --phone 09XXXXXXXX --full-name "Your Name"
   ```

4. Optionally, load the development test data: three stores with menus, two couriers, a customer and the Adama delivery zone. Every test account is open to anyone while codes are shown on screen.

   ```sh
   docker compose -f infra/docker-compose.dev.yml --env-file .env run --rm --no-deps \
     -e DATABASE_URL="$RENDER_DB" api python -m app.cli seed-dev
   ```

   This works because the local container runs with `ENV=dev`. The server itself never seeds.

Sign in to `https://adamago-admin.onrender.com` with the email and password from step 3.

## 4. Keep the API awake during the day

Render does not wake a sleeping service by itself. A free pinger calls the API every 5 minutes, from 06:00 to midnight Addis Ababa time. Outside those hours the API sleeps, and the first request wakes it.

GitHub Actions is not used for this. On a private repository each run counts as at least one minute, and 18 hours of runs every 5 minutes would use about 6,500 minutes a month. That is more than the free 2,000.

1. Sign up at [cron-job.org](https://cron-job.org) (free).
2. **Create cronjob**:
   - URL: `https://adamago-api.onrender.com/api/v1/health`
   - Schedule: **Custom**, every 5 minutes, hours 6–23
   - Time zone: `Africa/Addis_Ababa`
   - Notify on failure: on, so you hear when the API is down
3. Save. The job history should show `200` answers.

To keep it awake around the clock, set hours 0–23. That uses about 744 of the 750 free hours, and the websites then run out of hours within the month.

## 5. Push notifications (Firebase Cloud Messaging, free)

1. At [console.firebase.google.com](https://console.firebase.google.com), create a project. The free Spark plan is enough; FCM and App Distribution cost nothing.
2. **Project settings → General → Your apps → Add app → Android**, three times, with these package names (the test builds use the `.staging` suffix):
   - `com.adamago.customer.staging`
   - `com.adamago.courier.staging`
   - `com.adamago.merchant.staging`

   Skip the `google-services.json` download: the apps read their Firebase settings from the build configuration.
3. **Project settings → Service accounts → Generate new private key.** Keep the downloaded JSON file private.
4. In Render, on **adamago-api → Environment**:
   - `FCM_SERVICE_ACCOUNT_JSON`: the whole JSON file's content;
   - `PUSH_PROVIDER`: change from `fake` to `fcm`.

   Then **Save and deploy**.

Phones get pushes once they run a build from step 6, which carries the Firebase settings.

## 6. Mobile apps for testers (Firebase App Distribution)

The workflow [`mobile-distribute`](../.github/workflows/mobile-distribute.yml) builds signed release APKs of the apps against this server and sends them to your testers. It runs only when you start it.

### One-time setup

1. **Testers.** In Firebase, open **App Distribution → Testers & Groups**. Create a group with the alias `testers` and add the testers' email addresses.
2. **Permission to upload.** In [Google Cloud IAM](https://console.cloud.google.com/iam-admin/iam) for the Firebase project, give the service account from step 5 (`firebase-adminsdk-...@<project>.iam.gserviceaccount.com`) the role **Firebase App Distribution Admin**.
3. **Signing key.** Testers can only install a new build over an old one if both are signed with the same key. Create the key once and keep a copy somewhere safe; if you lose it, testers must uninstall and reinstall.

   ```sh
   keytool -genkeypair -keystore adamago-release.jks -alias upload \
     -keyalg RSA -keysize 2048 -validity 10000
   base64 -w0 adamago-release.jks > adamago-release.jks.base64
   ```

   Never commit the `.jks` file.
4. **GitHub.** Open **Settings → Secrets and variables → Actions**.

   **Variables** tab:

   | Name | Value |
   | --- | --- |
   | `STAGING_API_URL` | `https://adamago-api.onrender.com` |
   | `STAGING_MERCHANT_PORTAL_URL` | `https://adamago-merchant.onrender.com` |
   | `FIREBASE_PROJECT_ID` | Firebase **Project settings → General → Project ID** |
   | `FIREBASE_MESSAGING_SENDER_ID` | **Project settings → Cloud Messaging → Sender ID** (the project number) |
   | `FIREBASE_ANDROID_APP_ID_CUSTOMER` | **Your apps →** the customer app's **App ID**, `1:…:android:…` |
   | `FIREBASE_ANDROID_APP_ID_COURIER` | the courier app's App ID |
   | `FIREBASE_ANDROID_APP_ID_MERCHANT` | the merchant app's App ID |
   | `FIREBASE_TESTER_GROUPS` | optional; default `testers` |
   | `GOOGLE_SERVER_CLIENT_ID` | optional; the web OAuth client ID, for Google sign-in in the apps |

   **Secrets** tab:

   | Name | Value |
   | --- | --- |
   | `FIREBASE_API_KEY` | **Project settings → General → Web API Key** |
   | `FIREBASE_SERVICE_ACCOUNT_JSON` | the JSON file from step 5 |
   | `ANDROID_KEYSTORE_BASE64` | the content of `adamago-release.jks.base64` |
   | `ANDROID_KEYSTORE_PASSWORD` | the keystore password you chose |
   | `ANDROID_KEY_ALIAS` | `upload` |
   | `ANDROID_KEY_PASSWORD` | the key password; the same as the keystore password unless you chose another |

### Sending a build

**Actions → mobile-distribute → Run workflow.** Pick the apps (default: all three) and optionally write what changed. A run takes about 15–25 minutes. Testers get an email with a link. The first time, they install the Firebase App Tester app, which then offers every new build.

The apps are named "AdamaGo … Staging", so they can sit next to a development build on the same phone. If anything is missing, the first step of the run lists exactly which variables or secrets.

## Deploying changes

Merge to `main` as usual. When CI passes on the merge commit, Render rebuilds and deploys only the services whose files changed:

- `backend/**` → API;
- `web/**` and the design tokens and fonts → the three websites.

Mobile builds are sent with the workflow above.

Database migrations run when the API starts. They must stay backward compatible (AGENTS.md §8), because a failed deploy leaves the previous version running against the migrated database.

## Going to production

These change before real users:

- an SMS provider (`SMS_PROVIDER=gateway`, still to be integrated) and `OTP_SHOW_CODE=false`;
- Chapa (`PAYMENT_PROVIDER=chapa` and its settings in `.env.example`) and `PUSH_PROVIDER=fcm`;
- `ENV=prod`, which refuses all of the test settings above;
- paid plans:
  - a separate worker service;
  - a database that is not deleted after 30 days and has backups;
  - Key Value with persistence;
  - web services that do not sleep;
- the production app flavor (`config/prod.json`), with its own Firebase apps.
