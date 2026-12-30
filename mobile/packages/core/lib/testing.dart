/// Fakes of core's API classes for the tests of core and of the apps.
library;

import 'core.dart';

/// [PayoutApi] with fixed answers; records every write.
class FakePayoutApi implements PayoutApi {
  FakePayoutApi({this.merchantId, PayoutSummary? summary})
    : current = summary ?? payoutSummaryOf();

  @override
  final String? merchantId;

  /// Answered by [summary]; [setAutoWeekly] and [saveAccount] change it.
  PayoutSummary current;
  List<Payout> history = const [];

  /// Answered by [choices]: any bank, and Telebirr.
  PayoutChoices offered = const PayoutChoices(telebirr: true, banks: null);

  /// Writes, in order.
  final List<String> calls = [];

  /// The `Idempotency-Key` of every [withdraw].
  final List<String> withdrawKeys = [];

  /// Thrown by the next call that writes, then cleared.
  AppFailure? failNext;

  /// Thrown by [summary] while set.
  AppFailure? summaryFailure;

  void _write(String call) {
    calls.add(call);
    final f = failNext;
    if (f != null) {
      failNext = null;
      throw f;
    }
  }

  @override
  Future<PayoutSummary> summary() async {
    final f = summaryFailure;
    if (f != null) {
      throw f;
    }
    return current;
  }

  @override
  Future<Paged<Payout>> payouts({int page = 1}) async => Paged(
    items: page == 1 ? history : const [],
    page: page,
    pageSize: 20,
    hasNext: false,
  );

  @override
  Future<PayoutSummary> setAutoWeekly({required bool on}) async {
    _write('weekly:$on');
    return current = current.copyWith(
      autoWeeklyPayout: on,
      nextAutoPayoutAt: on ? DateTime.utc(2026, 12, 21, 6) : null,
    );
  }

  @override
  Future<Payout> withdraw({
    required int amountSantim,
    required String idempotencyKey,
  }) async {
    withdrawKeys.add(idempotencyKey);
    _write('withdraw:$amountSantim');
    current = current.copyWith(
      availableSantim: current.availableSantim - amountSantim,
      requestedSantim: current.requestedSantim + amountSantim,
    );
    final payout = payoutOf(
      id: 'new',
      amountSantim: amountSantim,
      status: PayoutStatus.requested,
    );
    history = [payout, ...history];
    return payout;
  }

  @override
  Future<PayoutChoices> choices() async => offered;

  @override
  Future<OtpRequestResult> requestAccountCode() async {
    _write('code');
    return const OtpRequestResult(expiresIn: 300, resendAfter: 60);
  }

  @override
  Future<PayoutAccount> saveAccount({
    required PayoutMethod method,
    required String accountHolderName,
    String? bankName,
    String? accountNumber,
    String? telebirrPhone,
    String? otpCode,
  }) async {
    _write(
      'account:${method.name}:$accountHolderName'
      ':$bankName:$accountNumber:$telebirrPhone:$otpCode',
    );
    final account = payoutAccountOf(
      method: method,
      holder: accountHolderName,
      bankName: bankName,
      accountNumber: accountNumber,
      telebirrPhone: telebirrPhone,
    );
    current = current.copyWith(payoutAccount: account);
    return account;
  }
}

PayoutAccount payoutAccountOf({
  PayoutMethod method = PayoutMethod.telebirr,
  String holder = 'Abebe Kebede',
  String? bankName,
  String? accountNumber,
  String? telebirrPhone = '+251911223344',
  bool verified = true,
  DateTime? blockedUntil,
}) => PayoutAccount(
  method: method,
  accountHolderName: holder,
  bankName: bankName,
  accountNumber: accountNumber,
  telebirrPhone: telebirrPhone,
  verified: verified,
  expectedName: 'Abebe Kebede',
  withdrawalsBlockedUntil: blockedUntil,
);

/// ETB 1,500.00 available and 200.00 pending; the weekly payout is on.
PayoutSummary payoutSummaryOf({
  int availableSantim = 150000,
  int withdrawalFeeSantim = 0,
  WithdrawalBlock? blocked,
  bool needsOtp = false,
}) => PayoutSummary(
  availableSantim: availableSantim,
  pendingSantim: 20000,
  requestedSantim: 0,
  settlementHoldDays: 2,
  minWithdrawalSantim: 10000,
  withdrawalFeeSantim: withdrawalFeeSantim,
  maxWithdrawalsPerDay: 3,
  withdrawalsLeftToday: 3,
  autoWeeklyPayout: true,
  // Monday 21 December 2026, 09:00 in Addis Ababa.
  nextAutoPayoutAt: DateTime.utc(2026, 12, 21, 6),
  payoutAccount: payoutAccountOf(),
  accountChangeNeedsOtp: needsOtp,
  blocked: blocked,
);

Payout payoutOf({
  String id = 'p1',
  int amountSantim = 50000,
  int feeSantim = 0,
  PayoutKind kind = PayoutKind.onDemand,
  PayoutStatus status = PayoutStatus.paid,
  String? reference,
}) => Payout(
  id: id,
  amountSantim: amountSantim,
  feeSantim: feeSantim,
  kind: kind,
  status: status,
  reference: reference,
  sentTo: 'Telebirr +2519******44',
  createdAt: DateTime.utc(2026, 12, 15, 9),
);
