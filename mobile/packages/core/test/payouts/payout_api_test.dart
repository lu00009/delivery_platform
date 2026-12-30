import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

const _summaryJson = {
  'available_santim': 150000,
  'pending_santim': 20000,
  'requested_santim': 0,
  'settlement_hold_days': 2,
  'min_withdrawal_santim': 10000,
  'withdrawal_fee_santim': 0,
  'max_withdrawals_per_day': 3,
  'withdrawals_left_today': 3,
  'auto_weekly_payout': true,
  'next_auto_payout_at': '2026-12-21T06:00:00Z',
  'payout_account': {
    'method': 'bank_transfer',
    'account_holder_name': 'Abebe Kebede',
    'bank_name': 'Awash Bank',
    'account_number': '013245678901',
    'telebirr_phone': null,
    'updated_at': '2026-12-15T09:00:00Z',
    'verified': true,
    'expected_name': 'Abebe Kebede',
    'withdrawals_blocked_until': null,
  },
  'account_change_needs_otp': true,
  'blocked': 'account_changed',
};

const _payoutJson = {
  'id': 'p1',
  'amount_santim': 50000,
  'period_start': '2026-12-15',
  'period_end': '2026-12-15',
  'status': 'processing',
  'method': null,
  'reference': null,
  'paid_at': null,
  'kind': 'on_demand',
  'fee_santim': 0,
  'sent_to': 'Awash Bank ********8901',
  'failed_at': null,
  'cancelled_at': null,
  'created_at': '2026-12-15T09:00:00Z',
};

void main() {
  final sent = <RequestOptions>[];

  PayoutApi api({String? merchantId}) {
    sent.clear();
    final dio = Dio(BaseOptions(baseUrl: 'http://test/api/v1/'))
      ..interceptors.add(
        InterceptorsWrapper(
          onRequest: (o, handler) {
            sent.add(o);
            final body = switch (o.path) {
              final p when p.endsWith('/withdraw') => _payoutJson,
              final p when p.endsWith('/otp') => {
                'expires_in': 300,
                'resend_after': 60,
              },
              final p when p.endsWith('payout-account') =>
                _summaryJson['payout_account'],
              'payout-options' => {
                'telebirr': false,
                'banks': ['Awash Bank'],
              },
              final p when p.endsWith('/payouts') => {
                'items': [_payoutJson],
                'page': 1,
                'page_size': 20,
                'has_next': false,
              },
              _ => _summaryJson,
            };
            handler.resolve(
              Response<Map<String, Object?>>(
                requestOptions: o,
                statusCode: 200,
                data: body! as Map<String, Object?>,
              ),
            );
          },
        ),
      );
    return PayoutApi(dio, merchantId: merchantId);
  }

  test("a courier's calls and answers", () async {
    final courier = api();
    final summary = await courier.summary();
    expect(summary.blocked, WithdrawalBlock.accountChanged);
    expect(summary.payoutAccount!.method, PayoutMethod.bankTransfer);
    final page = await courier.payouts();
    expect(page.items.single.status, PayoutStatus.processing);
    expect(page.items.single.kind, PayoutKind.onDemand);
    await courier.setAutoWeekly(on: false);
    await courier.withdraw(amountSantim: 50000, idempotencyKey: 'k1');
    await courier.requestAccountCode();
    await courier.saveAccount(
      method: PayoutMethod.telebirr,
      accountHolderName: 'Abebe Kebede',
      telebirrPhone: '0911223344',
      otpCode: '123456',
    );

    expect(
      [for (final o in sent) '${o.method} ${o.path}'],
      [
        'GET courier/payouts/summary',
        'GET courier/payouts',
        'PATCH courier/payouts/settings',
        'POST courier/payouts/withdraw',
        'POST couriers/me/payout-account/otp',
        'PUT couriers/me/payout-account',
      ],
    );
    expect(sent[3].headers['Idempotency-Key'], 'k1');
    expect(sent[3].data, {'amount_santim': 50000});
    expect(sent[5].data, {
      'account_holder_name': 'Abebe Kebede',
      'method': 'telebirr',
      'telebirr_phone': '0911223344',
      'otp_code': '123456',
    });
    expect(
      sent.any((o) => o.queryParameters.containsKey('merchant_id')),
      false,
    );
  });

  test('what a payout account may be', () async {
    final choices = await api(merchantId: 'm1').choices();
    expect(choices.telebirr, false);
    expect(choices.banks, ['Awash Bank']);
    expect(sent.single.path, 'payout-options');
  });

  test("an owner's calls name the store", () async {
    final store = api(merchantId: 'm1');
    await store.summary();
    await store.withdraw(amountSantim: 50000, idempotencyKey: 'k1');
    await store.requestAccountCode();

    expect(sent[0].path, 'merchant/payouts/summary');
    expect(sent[0].queryParameters, {'merchant_id': 'm1'});
    expect(sent[1].queryParameters, {'merchant_id': 'm1'});
    expect(sent[2].path, 'merchants/m1/payout-account/otp');
  });

  test('a value this version does not know stays readable', () {
    final p = Payout.fromJson({..._payoutJson, 'status': 'new', 'kind': 'new'});
    expect(p.status, PayoutStatus.unknown);
    expect(p.kind, PayoutKind.unknown);
  });
}
