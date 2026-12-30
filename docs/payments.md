# Payments with Chapa

How the API uses [Chapa](https://developer.chapa.co) for customer payments and refunds, how to set it up in test mode, and what Chapa's docs leave open. The docs were read on 2026-12-30.

Nothing here has been run against a real Chapa account yet: no test key was available. Run `chapa-smoke` (below) before relying on it.

## Setup

1. In the Chapa dashboard, switch to **Test mode** and copy the secret key (`CHASECK_TEST-…`) from **Settings → API**.
2. Under **Webhooks**, set the URL to `https://<API>/api/v1/payments/webhooks/chapa` and a long random **secret hash**.
3. Set these variables on the API and the worker, then restart both:

| Variable | Value |
| --- | --- |
| `PAYMENT_PROVIDER` | `chapa` (`fake` is the local Success/Fail page) |
| `CHAPA_SECRET_KEY` | the secret key |
| `CHAPA_WEBHOOK_SECRET` | the secret hash from step 2 |
| `CHAPA_BASE_URL` | leave at `https://api.chapa.co/v1` |
| `PAYMENT_CALLBACK_URL` | `https://<API>/api/v1/payments/callbacks/chapa` |
| `PAYMENT_RETURN_URL` | `https://<customer-web>/checkout/return` |

The API refuses to start with `ENV=prod` and `PAYMENT_PROVIDER=fake` or a test key, and with `ENV=staging` and a live key.

`PAYMENT_RETURN_URL` serves both clients. The website's page polls the payment's status. The mobile app polls by itself when the customer comes back to it, so it needs no deep link.

### Check it: `chapa-smoke`

```sh
docker compose -f infra/docker-compose.dev.yml --env-file .env exec api python -m app.cli chapa-smoke
```

It starts a 10 ETB payment, prints the checkout URL, waits up to 10 minutes for you to pay, verifies the payment, refunds it and verifies the refund. Pay with a [test number](https://developer.chapa.co/test/testing-mobile), such as telebirr `0900123456`. It accepts test keys only and writes nothing to the database.

## How a payment works

1. `POST /payments/initiate` calls Chapa's `POST /transaction/initialize` and returns `checkout_url`. The amount is exact, from santim, with two decimals. Name, email and phone are sent only when known and valid for Chapa.
2. Three things can report a result: the webhook, the callback, and the reconciliation job (every 2 minutes). None is believed. Each one only makes the worker call `GET /transaction/verify/{tx_ref}`.
3. The payment becomes `succeeded` only if Chapa says `success` for exactly our amount in ETB. Any other amount or currency is held with `amount_mismatch` for a person to review, and raises a Sentry alert.

Webhooks are stored, answered with 200 at once and processed in Celery. Chapa resends an event every 10 minutes, up to 10 times in 72 hours, until it gets a 200. A repeated event changes nothing.

## Refunds

A refund is saved with the change that caused it (a cancelled order, for example). After that commits, the worker sends it to `POST /refund/{reference}`, **at most once**. Then the `payments.track_refunds` job (every 10 minutes) and the webhooks follow it with `GET /refund/{ref_id}/verify`.

| Chapa says | `provider_status` | Our refund status |
| --- | --- | --- |
| accepted, under way | `initiated`, `processing` | `requested` |
| done | `refunded` | `processed` |
| could not be completed; the money is back in our Chapa balance | `reversed` | `failed` |
| an error, or no answer | none | `failed` |

A failed refund raises a Sentry alert and appears in **Admin → Finance → Refunds** (status *Failed*). The customer is still owed the money, so the amount stays reserved and in the ledger. To finish it by hand:

1. Check the Chapa dashboard first. If Chapa never answered, the refund may have been sent.
2. Send the money another way.
3. Choose **Mark refunded** and enter the transfer's reference.

**Fees and balance:** Chapa does not return its fee on a refund. Refunds are paid from our available Chapa balance, so a refund can fail when that balance is too low.

If Chapa reports a refund or reversal for a payment that has no refund here (made in Chapa's dashboard, for example), it raises an alert and changes nothing.

Merchant and courier payouts are not sent through Chapa yet: finance still pays them by hand.

## Where the docs differ from what we were asked to build

| Point | Asked for | Chapa's docs | What we do |
| --- | --- | --- | --- |
| Id in the refund URL | our `tx_ref` | Named `tx_ref`, but described as the reference "provided by the chapa"; the sample uses the value of `chapa_reference` | Send Chapa's `reference` from the verify call |
| Refund id in the first answer | `ref_id` | The text says `ref_id`; the sample answer has `ref` | Read either |
| Webhook retries | every 10 minutes for up to 72 h | Every 10 minutes, at most 10 attempts over 72 h | Any number of repeats is safe |
| What the signature hashes | body, or the secret | `x-chapa-signature`: the body. `chapa-signature`: the secret itself | Accept either hash in either header |

A signature of the secret alone does not prove what the body says. That is acceptable only because every event is checked with Chapa before anything changes. The log line `payment.webhook_received` says which signature matched, for example `x-chapa-signature:body`.

## Not confirmed

Chapa's docs do not settle these. Check them in test mode:

- The refund URL takes Chapa's reference, not our `tx_ref`. `chapa-smoke` shows it: a wrong id is refused.
- Which key signs webhooks. The text says "your secret key", the dashboard section says the "secret hash". We use the secret hash.
- Whether the callback's `trx_ref` comes in the query or in a JSON body of the GET. We read both.
- The payload of refund webhooks. Only `charge.refunded` and `charge.reversed` are documented, and neither names the refund, so we ask Chapa about every open refund of that payment.
- Whether test mode supports refunds and ever moves them past `initiated`.
- Whether the verified `amount` is always the amount we asked for, also when the customer pays Chapa's fee.
- Limits on the length and characters of `customization[title]`, `customization[description]` and `tx_ref`.
- Whether `meta` accepts our own keys on a payment. The refund page says so for refunds.
