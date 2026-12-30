# Payouts to couriers and merchants

How the money customers paid reaches the couriers and merchants who earned it. Code: `backend/app/modules/payouts/`; money records: `backend/app/modules/ledger/`.

## Which provider sends the money

`PAYOUT_PROVIDER` chooses how payouts are sent. **This release has one value, `manual`:** finance sends the money outside the app (bank or Telebirr) and records the result in the admin app.

**Chapa payouts are not in this release.** Chapa's documentation (developer.chapa.co, read in December 2026) does describe a transfer API: `POST /v1/transfers`, `GET /v1/transfers/verify/<reference>`, `GET /v1/banks`, and payout webhook events. Nothing has been tried in Chapa's test mode yet. It is planned as a separate change on top of the `PayoutProvider` interface (`payouts/providers.py`), which says what an automatic provider must do. Open points for that change:

- Chapa identifies banks by its own `bank_code`; the app stores the bank's name only.
- Chapa asks the platform to approve transfers through a webhook.
- Its error list mentions transfer hours (Monday to Saturday, 08:30 to 16:30), which a run on Monday at 09:00 falls inside.

## Balances

Both numbers come from the ledger, per courier and per merchant.

| | What it is |
|---|---|
| Pending | Earnings of deliveries less than `SETTLEMENT_HOLD_DAYS` old (default 2), because the payment provider settles to the platform's bank one or two business days later. Also earnings of an order with an open customer complaint, or with a refund that is not finished. |
| Available | Everything else, less payouts already requested or paid. |

Neither is ever shown below zero. If an order is refunded after its earnings were paid out, the ledger records the debt and later earnings repay it first.

## Withdrawals

A courier, or the merchant's owner, asks for any part of the available balance. The amount leaves the balance at once, as a `payout_reserve` ledger entry, so it cannot be taken twice. The rules are in the admin app's settings:

| Setting | Default |
|---|---|
| Smallest withdrawal | ETB 100 |
| Withdrawals per day (Adama time) | 3 |
| Fee, taken out of the amount | ETB 0 |

## Weekly payout

Every Monday at 09:00 in Adama the worker requests a payout of the whole available balance for each approved courier and merchant who has not switched it off and has at least the smallest withdrawal. There is no fee. Anyone without a verified payout account is skipped and told by push and SMS to add one. The job can run twice for the same Monday without paying anyone twice.

## Payout account

- The holder's name must match: for couriers their own name (a bank may add or leave out the grandfather's name), for merchants the business name in full. Finance can accept another name with a reason, which holds until the account next changes.
- Once a courier or merchant is approved or has earned money, changing the account needs a code sent to their phone. Withdrawals then stop for 24 hours and they get an SMS.
- Every change is in the admin app's change log, with numbers masked.

## Statuses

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

## Funds check

The app cannot see the platform's bank account. Finance enters its balance on the Finance page; the app subtracts payouts paid since then and shows whether the open payouts fit, or how much is missing.
