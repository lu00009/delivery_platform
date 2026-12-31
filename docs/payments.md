# Payments and payouts

How the API uses [Chapa's API v2](https://docs.chapa.global/docs/v2/getting-started) for customer payments and refunds, how to set it up in test mode, how [couriers and merchants are paid](#payouts-to-couriers-and-merchants), and what Chapa's docs leave open. The docs were read on 2026-12-30.

Chapa's older API v1 ([developer.chapa.co](https://developer.chapa.co), keys `CHASECK…`) is not supported: its keys do not work with v2, and v2 keys do not work with v1.

## Setup

1. In the [Chapa dashboard](https://dashboard.chapa.global/login), switch to **Test mode** and copy the **private key** (`CHAPA_TEST_…`) from **Settings → API Keys**.
2. Add a webhook for `https://<API>/api/v1/payments/webhooks/chapa`. Choose **Chapa Signature** as its authentication and set a long random secret. Turn on payment and refund events.
3. Set these variables on the API and the worker, then restart both:

| Variable | Value |
| --- | --- |
| `PAYMENT_PROVIDER` | `chapa` (`fake` is the local Success/Fail page) |
| `CHAPA_SECRET_KEY` | the private key |
| `CHAPA_WEBHOOK_SECRET` | the webhook secret from step 2 |
| `CHAPA_BASE_URL` | leave at `https://api.chapa.global/v2` |
| `PAYMENT_RETURN_URL` | optional: `https://<customer-web>/checkout/return` (Chapa refuses anything but HTTPS, also in test mode) |

The API refuses to start with `ENV=prod` and `PAYMENT_PROVIDER=fake` or a test key, and with `ENV=staging` and a live key.

`PAYMENT_RETURN_URL` is only for payments made on the website: its page polls the payment's status. Without it, website customers stay on Chapa's receipt.

Customers of the mobile app always stay on Chapa's receipt. They close it and are back in the app, which then polls the status by itself. The app asks for this with `return_to: app` on `POST /payments/initiate`.

Chapa cannot reach a computer behind a router. Without a webhook, a payment is confirmed a few seconds after the customer is back in the app or on the website, which poll its status. If they do not come back, the reconciliation job confirms it 3 to 5 minutes after it started.

### Check it: `chapa-smoke`

```sh
docker compose -f infra/docker-compose.dev.yml --env-file .env exec api python -m app.cli chapa-smoke
```

It starts a 10 ETB payment, prints the checkout URL, waits up to 10 minutes for you to pay, verifies the payment, refunds it and verifies the refund. Pay with a [test number](https://docs.chapa.global/docs/v2/testing/testing-mobile), such as telebirr `251900000000`. It accepts test keys only and writes nothing to the database.

On 2026-12-30 these steps all worked with a test key; the refund succeeded at once.

## How a payment works

1. `POST /payments/initiate` calls Chapa's `POST /payments/hosted` and returns `checkout_url`. Chapa counts in cents of a birr, which are our santim, so amounts are sent unchanged. Name, email and phone are sent only when known and valid.
2. Three things can lead to a result: the webhook, a customer waiting for it (each poll of `GET /payments/{id}/status`, at most every 5 seconds per payment) and the reconciliation job (every 2 minutes). None is believed. Each one only makes the worker call `GET /payments/{reference}/verify`.
3. The payment becomes `succeeded` only if Chapa says `SUCCESS` for exactly our amount in ETB, or exactly our amount plus Chapa's fee (`service_fee`, see below). Any other amount or currency is held with `amount_mismatch` for a person to review, and raises a Sentry alert.

**Chapa's fee** can be added to what the customer pays, so they are charged more than our app shows: a 10.00 ETB test payment was charged as 10.25, with a fee of 0.25. We record 10.00, and a refund returns 10.00, not the fee.

Webhooks are stored, answered with 200 at once and processed in Celery. A repeated event changes nothing.

Our references (`DP-…` for payments, `RF-…` for refunds) have 20 characters, Chapa's limit.

## Refunds

A refund is saved with the change that caused it (a cancelled order, for example). After that commits, the worker sends it to `POST /refunds`. If Chapa does not answer, it tries again, 3 times in all, with the same `Idempotency-Key`, so Chapa refunds once at most. Then the `payments.track_refunds` job (every 10 minutes) and the webhooks follow it with `GET /refunds/{reference}/verify`.

| Chapa says | `provider_status` | Our refund status |
| --- | --- | --- |
| under way | `pending` | `requested` |
| done | `success` | `processed` |
| could not be completed | `failed` | `failed` |
| an error, or no answer | none | `failed` |

A failed refund raises a Sentry alert and appears in **Admin → Finance → Refunds** (status *Failed*). The customer is still owed the money, so the amount stays reserved and in the ledger. To finish it by hand:

1. Check the Chapa dashboard first. If Chapa never answered, the refund may have been sent.
2. Send the money another way.
3. Choose **Mark refunded** and enter the transfer's reference.

**Fees and balance:** Chapa's v1 docs say its fee is not returned on a refund, and that refunds are paid from our available Chapa balance. The v2 docs say neither; expect the same until checked. Chapa refuses refunds under 1 ETB.

If Chapa reports a refund for a payment that has no refund here (made in Chapa's dashboard, for example), it raises an alert and changes nothing.

## Payouts to couriers and merchants

How the money customers paid reaches the couriers and merchants who earned it. Code: `backend/app/modules/payouts/`; money records: `backend/app/modules/ledger/`.

### Which provider sends the money

`PAYOUT_PROVIDER` chooses how payouts are sent:

- `manual` (default): finance sends the money outside the app (bank or Telebirr) and records the result in the admin app.
- `chapa`: the worker sends withdrawals and weekly payouts from our Chapa balance. It needs `CHAPA_SECRET_KEY` and `CHAPA_WEBHOOK_SECRET`. A payout that finance creates in the admin app is still sent by hand.

### Payouts through Chapa

**Before switching it on:**

1. Ask Chapa to enable API transfers for the account. On 2026-12-30 our test account answered "API transfers are disabled for this business", so **no payout has been sent through Chapa yet**, not even in test mode.
2. Turn on payout events for the webhook from [Setup](#setup).
3. Keep money in the Chapa balance. Chapa takes its fee for each payout from there too; the app does not record that fee.

**Where money can go:** payees choose their bank from Chapa's list (`GET /payouts/banks`, fetched once a day). Telebirr is offered while it is on that list; it was on 2026-12-30. M-Pesa and CBE Birr are not offered, because the payout account form has no place for them. In test mode only "Test Bank" accepts payouts.

**How one is sent** (`payouts/transfers.py`, every 5 minutes and right after a withdrawal):

1. The payout must fit in Chapa's available balance (`GET /balances`). If not, it stays *Requested* and finance is alerted.
2. It becomes *Being sent*, then goes to `POST /payouts`, once. If the answer is unclear it is never sent again.
3. It is *Paid* only when `GET /payouts/{reference}/verify` says `SUCCESS` for exactly our amount, or that plus Chapa's fee. A webhook only makes the worker ask.

| What happens | Result |
| --- | --- |
| Chapa refuses the account number (`INVALID_FORMAT`), or says `FAILED` or `REVERSED` | *Failed*: the money returns to the payee's balance, and they are told |
| Chapa refuses for any other reason, or the bank or amount is outside what it takes | Back to *Requested*, for finance to send by hand; the reason is on the payout |
| Chapa says `BLOCKED`, `AUTH_NEEDED` or `OTP_NEEDED` | Stays *Being sent*; finance acts in the Chapa dashboard |
| Chapa still does not know the payout after 10 minutes, or reports another amount | Stays *Being sent*; finance checks the Chapa dashboard, then marks it paid or failed |
| Chapa reverses a payout already *Paid*, or pays one marked *Failed* | Nothing changes here; finance corrects it by hand |

Except for a plain failure's message to the payee, each of these raises one Sentry alert. **Send by hand** in the admin queue takes a waiting payout away from Chapa. If you switch back to `manual`, use it for the payouts still waiting, and check the Chapa dashboard for those being sent.

### Balances

Both numbers come from the ledger, per courier and per merchant.

| | What it is |
|---|---|
| Pending | Earnings of deliveries less than `SETTLEMENT_HOLD_DAYS` old (default 2), because the payment provider settles to the platform's bank one or two business days later. Also earnings of an order with an open customer complaint, or with a refund that is not finished. |
| Available | Everything else, less payouts already requested or paid. |

Neither is ever shown below zero. If an order is refunded after its earnings were paid out, the ledger records the debt and later earnings repay it first.

### Withdrawals

A courier, or the merchant's owner, asks for any part of the available balance. The amount leaves the balance at once, as a `payout_reserve` ledger entry, so it cannot be taken twice. The rules are in the admin app's settings:

| Setting | Default |
|---|---|
| Smallest withdrawal | ETB 100 |
| Withdrawals per day (Adama time) | 3 |
| Fee, taken out of the amount | ETB 0 |

### Weekly payout

Every Monday at 09:00 in Adama the worker requests a payout of the whole available balance for each approved courier and merchant who has not switched it off and has at least the smallest withdrawal. There is no fee. Anyone without a verified payout account is skipped and told by push and SMS to add one. The job can run twice for the same Monday without paying anyone twice.

### Payout account

- The holder's name must match: for couriers their own name (a bank may add or leave out the grandfather's name), for merchants the business name in full. Finance can accept another name with a reason, which holds until the account next changes.
- Once a courier or merchant is approved or has earned money, changing the account needs a code sent to their phone. Withdrawals then stop for 24 hours and they get an SMS.
- Every change is in the admin app's change log, with numbers masked.

### Statuses

```
requested -> processing -> paid | failed
requested -> paid | failed | cancelled
```

| Finance does | Effect |
|---|---|
| Start | `processing`: someone is sending the money, so it can no longer be cancelled |
| Mark paid, with the transfer's reference | The payout is recorded in the ledger; the payee gets a push and an SMS |
| Mark failed, with a reason | The money returns to the available balance; the payee gets a push and an SMS; admins are alerted (error log and Sentry) |
| Cancel | The money returns to the balance |

Send the money to the account shown on the payout. It is the one saved when the payout was requested, even if the payee has changed it since.

### Funds check

The app cannot see the platform's bank account. Finance enters its balance on the Finance page; the app subtracts payouts paid since then and shows whether the open payouts fit, or how much is missing.

## Where the docs differ from what we were asked to build

The task was written for API v1. The account's key is for v2, so v2's docs win.

| Point | Asked for | API v2 | What we do |
| --- | --- | --- | --- |
| Start a payment | `POST /v1/transaction/initialize`, ETB with two decimals, `tx_ref` | `POST /v2/payments/hosted`, whole cents, `merchant_reference` of at most 20 characters | As v2; our `tx_ref` is the `merchant_reference` |
| Phone | `09XXXXXXXX` | International format, `+251…` | As v2 |
| Callback | `callback_url` queues a verify | Accepted but never called | No callback endpoint |
| Refund | `POST /v1/refund/{tx_ref}`, states initiated, processing, refunded, reversed | `POST /v2/refunds`, states `PENDING`, `SUCCESS`, `FAILED` | As v2 |
| Payout | `POST /v1/transfers`, `bank_code` | `POST /v2/payouts`, `bank_slug` | As v2 |
| Payout approval | An endpoint that approves each transfer, `CHAPA_APPROVAL_SECRET` | Not in v2 | No endpoint and no such variable |
| Unknown payout | | The docs say HTTP 404; the API answers 400 with `NOT_FOUND` | Both are accepted |
| What the signature hashes | body, or the secret | `x-chapa-signature`: the body. `chapa-signature`: the secret itself | Accept either hash in either header |

A signature of the secret alone does not prove what the body says. That is acceptable only because every event is checked with Chapa before anything changes. The log line `payment.webhook_received` says which signature matched, for example `x-chapa-signature:body`.

## Not confirmed

Chapa's docs do not settle these. Check them in test mode:

- What a checkout that was opened but not paid is called. We keep `INCOMPLETE` open until our own 30-minute timeout, because the docs do not say whether the customer can still pay.
- How long Chapa remembers an `Idempotency-Key`. Our retries happen within a minute.
- How often and for how long a failed webhook is sent again.
- Where to choose who pays Chapa's fee, the customer or us. Look in the dashboard's settings or ask Chapa.
- Whether live refunds also succeed at once, as they do in test mode, or stay `PENDING` for a while. Both are handled.
- Everything about payouts after Chapa accepts one: how long it stays `PENDING`, whether the verified `amount` includes the fee, the account number format for Telebirr (we send `2519…`, as in the docs' example), and what Chapa answers when its balance is too low.
- How Chapa handles a payout that needs approval (`AUTH_NEEDED`, `OTP_NEEDED`), and whether API payouts ever do.
- What webhooks from Chapa really contain. None has been received yet; the code follows the docs.
- Limits on the length of customer names, `customization[title]` and `customization[description]`.
