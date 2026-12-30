# Google sign-in: setup

How to make "Continue with Google" work on the websites (customer site, merchant portal) and in the three mobile apps. The admin site has no Google sign-in.

**How it works:** Google gives the browser or the app an ID token. We send it to `POST /auth/google`. The API checks the signature, issuer, expiry, that Google verified the email, and that the token was made for one of our client IDs (`GOOGLE_CLIENT_IDS`). If any check fails, the answer is 401 `GOOGLE_TOKEN_INVALID`; the log line `google_token_rejected` gives the reason.

You need one **web** client, one **Android** client per app, flavor and signing key, and one **iOS** client per app and flavor. Client IDs are not secret. We never use a client *secret*.

## 1. Google Cloud project

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or choose a project. Google recommends a separate project for production; if you use one, repeat every step there.
2. Open **Google Auth Platform → [Branding](https://console.cloud.google.com/auth/branding)**. If it says the platform is not configured, choose **Get started**. Fill in the app name (`AdamaGo`), a support email, and a developer contact email. Before going live, also add the home page, privacy policy and your domain under **Authorized domains**.
3. Open **[Audience](https://console.cloud.google.com/auth/audience)**. Choose **External**. While the status is **Testing**, add your testers under **Test users**. Before launch, choose **Publish app**.
4. Leave **Data Access** as it is. We only use the basic scopes (`openid`, `email`, `profile`).

## 2. Web client

Open **[Clients](https://console.cloud.google.com/auth/clients) → Create client → Web application**.

Under **Authorized JavaScript origins**, add each site without a path or a slash at the end:

- development: `http://localhost`, `http://localhost:3000` (customer site) and `http://localhost:3002` (merchant portal). Google needs `http://localhost` as well as the ones with a port;
- staging and production: for example `https://adamago-web.onrender.com` and `https://adamago-merchant.onrender.com`.

Leave **Authorized redirect URIs** empty: we use the popup. A change can take from 5 minutes to a few hours to work.

Put this client's ID in:

| Where | Variable |
| --- | --- |
| API | `GOOGLE_CLIENT_IDS` (step 5) |
| customer site, merchant portal | `GOOGLE_CLIENT_ID` |
| `mobile/apps/{customer,courier,merchant}/config/{dev,staging,prod}.json` | `GOOGLE_SERVER_CLIENT_ID` |

The apps use the **web** client ID too, on Android and iOS. With an Android client ID there, sign-in fails. If the value is empty, the app hides the Google button.

## 3. Android clients

Create one client of type **Android** for each package name and SHA-1 pair. Do not put these IDs in any config: Google only needs them to exist, in the **same project** as the web client.

| App | dev | staging | prod |
| --- | --- | --- | --- |
| Customer | `com.adamago.customer.dev` | `com.adamago.customer.staging` | `com.adamago.customer` |
| Courier | `com.adamago.courier.dev` | `com.adamago.courier.staging` | `com.adamago.courier` |
| Merchant | `com.adamago.merchant.dev` | `com.adamago.merchant.staging` | `com.adamago.merchant` |

### Which SHA-1s to add

| Key | Signs | Add it to |
| --- | --- | --- |
| **Debug key** (`~/.android/debug.keystore`; every computer has its own) | `flutter run`, and release builds made without the upload key | `.dev`; also `.staging` or prod if you run those from your computer |
| **Upload key** (`ANDROID_KEYSTORE_PATH`; in CI, the GitHub secret) | builds installed directly, such as Firebase App Distribution | the package names you distribute that way |
| **Play App Signing key** (Google holds it) | everything installed from Google Play, internal testing included | every package name on Play |

Forgetting the Play App Signing key is the usual reason why sign-in works in testing and fails in the Play version. To find it, open Play Console → your app → **Protected with Play → Play Store protection → Manage Play app signing → App signing key**. New apps can have up to three keys there. Add the SHA-1 of each.

### How to read a SHA-1

With Gradle, for the debug and release keys:

```sh
cd mobile/apps/customer
flutter build apk --config-only --dart-define-from-file=config/dev.json   # creates android/gradlew once
cd android
./gradlew :app:signingReport
```

If Gradle says `JAVA_HOME is not set`, point it at Android Studio's Java first. `flutter doctor -v` shows where it is: set `JAVA_HOME` to that path without `/bin/java`.

Read the `SHA1:` line under `Variant: debug` and `Variant: release`. Without `ANDROID_KEYSTORE_PATH`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` and `ANDROID_KEY_PASSWORD`, `release` shows the debug key. Set them to see the upload key.

Without Gradle, this prints the SHA-1 and all nine package names:

```sh
cd mobile
sh tool/signing_fingerprints.sh                                            # debug key
KEYSTORE=upload.jks ALIAS=upload STOREPASS=… sh tool/signing_fingerprints.sh   # upload key
```

## 4. iOS clients

Create one client of type **iOS** for each bundle ID (the same names as in the table above). In that app's config file, set:

- `GOOGLE_IOS_CLIENT_ID`: the client ID;
- `GOOGLE_IOS_REVERSED_CLIENT_ID`: the **iOS URL scheme** Google shows, `com.googleusercontent.apps.…`.

## 5. API

```sh
GOOGLE_AUTH_PROVIDER=google
GOOGLE_CLIENT_IDS=<web client ID>,<iOS client IDs>
```

The web client ID is required. Tokens from the websites and the apps are made for it. The Android and iOS IDs may be listed too and do no harm. Restart the API after a change. With `ENV=staging` or `prod`, the API refuses to start with the `fake` provider or an empty list.

## 6. Check it

1. Websites: sign in on each one with a test user.
2. Apps: sign in with a debug build, then with a build installed from Google Play.
3. Close the Google dialog: nothing should be shown.
4. Turn off the network and try again: the app says there is no connection.

## When it fails

| What you see | What to check |
| --- | --- |
| Website: "Error 401: invalid_client, no registered origin", or the button does not appear | The site's origin in the web client (step 2). Then wait: changes take time |
| "Access blocked", only for some people | **Audience** is still in Testing and they are not a test user |
| App: "Google sign-in didn't work", or the dialog closes by itself after choosing an account | The SHA-1 and package name (step 3), and that the config has the **web** client ID. Android often reports a wrong SHA-1 as "canceled", so the app shows nothing. Debug builds print `check SHA-1 fingerprints` in the log |
| Works in testing, fails from Google Play | The Play App Signing SHA-1s |
| API answers `GOOGLE_TOKEN_INVALID` | `google_token_rejected` in the API log. A wrong audience means the client ID is missing from `GOOGLE_CLIENT_IDS` |
