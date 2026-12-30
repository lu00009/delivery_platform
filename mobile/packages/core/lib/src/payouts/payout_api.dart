import 'package:dio/dio.dart';

import '../api/api_call.dart';
import '../models/page.dart';
import '../models/user.dart';
import 'payout_models.dart';

/// The payee's own money: balances, withdrawals, the weekly payout and the
/// payout account. The signed-in courier's, or with [merchantId] the store's
/// (its owner only). Every method throws `AppFailure` on error.
class PayoutApi {
  PayoutApi(this._dio, {this.merchantId});

  final Dio _dio;
  final String? merchantId;

  String get _payouts =>
      merchantId == null ? 'courier/payouts' : 'merchant/payouts';

  String get _account => switch (merchantId) {
    null => 'couriers/me/payout-account',
    final id => 'merchants/${Uri.encodeComponent(id)}/payout-account',
  };

  Map<String, Object?> get _query => {'merchant_id': ?merchantId};

  /// `GET /courier|merchant/payouts/summary`.
  Future<PayoutSummary> summary() => callApi(
    () => _dio.get<Map<String, Object?>>(
      '$_payouts/summary',
      queryParameters: _query,
    ),
    PayoutSummary.fromJson,
  );

  /// `GET /courier|merchant/payouts`: newest first.
  Future<Paged<Payout>> payouts({int page = 1}) => callApi(
    () => _dio.get<Map<String, Object?>>(
      _payouts,
      queryParameters: {..._query, 'page': page},
    ),
    (json) => Paged.fromJson(
      json,
      (j) => Payout.fromJson(j! as Map<String, Object?>),
    ),
  );

  /// `PATCH /courier|merchant/payouts/settings`.
  Future<PayoutSummary> setAutoWeekly({required bool on}) => callApi(
    () => _dio.patch<Map<String, Object?>>(
      '$_payouts/settings',
      queryParameters: _query,
      data: {'auto_weekly_payout': on},
    ),
    PayoutSummary.fromJson,
  );

  /// `POST /courier|merchant/payouts/withdraw`. Send one [idempotencyKey]
  /// per withdrawal and the same one when retrying it, so the money is
  /// withdrawn once. 422 `WITHDRAWAL_BELOW_MINIMUM`; 409 `PAYEE_NOT_ACTIVE`,
  /// `WITHDRAWALS_PAUSED`, `PAYOUT_ACCOUNT_UNVERIFIED`,
  /// `WITHDRAWAL_LIMIT_REACHED`, `AVAILABLE_BALANCE_TOO_LOW`.
  Future<Payout> withdraw({
    required int amountSantim,
    required String idempotencyKey,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      '$_payouts/withdraw',
      queryParameters: _query,
      data: {'amount_santim': amountSantim},
      options: Options(headers: {'Idempotency-Key': idempotencyKey}),
    ),
    Payout.fromJson,
  );

  /// `GET /payout-options`: the banks to choose from, and whether Telebirr is
  /// offered.
  Future<PayoutChoices> choices() => callApi(
    () => _dio.get<Map<String, Object?>>('payout-options'),
    PayoutChoices.fromJson,
  );

  /// `POST …/payout-account/otp`: texts the payee the code that confirms a
  /// change of the account. 429 `RATE_LIMITED`; 403 `PHONE_REQUIRED`.
  Future<OtpRequestResult> requestAccountCode() => callApi(
    () => _dio.post<Map<String, Object?>>('$_account/otp'),
    OtpRequestResult.fromJson,
  );

  /// `PUT …/payout-account`: enters or replaces it. A bank account sends
  /// [bankName] and [accountNumber], Telebirr [telebirrPhone]. 409
  /// `PAYOUT_OTP_REQUIRED` without a needed [otpCode]; 422 `INVALID_PHONE`,
  /// `OTP_INVALID`, `OTP_EXPIRED`, `PAYOUT_DESTINATION_UNSUPPORTED`.
  Future<PayoutAccount> saveAccount({
    required PayoutMethod method,
    required String accountHolderName,
    String? bankName,
    String? accountNumber,
    String? telebirrPhone,
    String? otpCode,
  }) => callApi(
    () => _dio.put<Map<String, Object?>>(
      _account,
      data: {
        'account_holder_name': accountHolderName,
        if (method == PayoutMethod.telebirr) ...{
          'method': 'telebirr',
          'telebirr_phone': telebirrPhone,
        } else ...{
          'method': 'bank_transfer',
          'bank_name': bankName,
          'account_number': accountNumber,
        },
        'otp_code': ?otpCode,
      },
    ),
    PayoutAccount.fromJson,
  );
}
