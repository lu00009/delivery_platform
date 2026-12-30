import 'package:freezed_annotation/freezed_annotation.dart';

part 'payout_models.freezed.dart';
part 'payout_models.g.dart';

enum PayoutStatus {
  requested,
  processing,
  paid,
  failed,
  cancelled,
  @JsonValue('__unknown__')
  unknown,
}

enum PayoutMethod {
  @JsonValue('bank_transfer')
  bankTransfer,
  telebirr,
  @JsonValue('__unknown__')
  unknown,
}

/// Who started a payout: finance, the payee, or the weekly run.
enum PayoutKind {
  admin,
  @JsonValue('on_demand')
  onDemand,
  weekly,
  @JsonValue('__unknown__')
  unknown,
}

/// Why nothing can be withdrawn now, whatever the amount.
enum WithdrawalBlock {
  @JsonValue('not_active')
  notActive,
  @JsonValue('no_account')
  noAccount,
  @JsonValue('account_unverified')
  accountUnverified,
  @JsonValue('account_changed')
  accountChanged,
  @JsonValue('daily_limit')
  dailyLimit,
  @JsonValue('below_minimum')
  belowMinimum,
  @JsonValue('__unknown__')
  unknown,
}

/// `CourierPayoutOut` / `MerchantPayoutOut`: one payout, as the payee sees it.
@freezed
abstract class Payout with _$Payout {
  const factory Payout({
    required String id,
    required int amountSantim,

    /// Taken out of [amountSantim].
    required int feeSantim,
    @JsonKey(unknownEnumValue: PayoutKind.unknown) required PayoutKind kind,
    @JsonKey(unknownEnumValue: PayoutStatus.unknown)
    required PayoutStatus status,

    /// The transfer's reference, once paid.
    required String? reference,

    /// The account it goes to, its number masked; null for older payouts.
    required String? sentTo,
    required DateTime createdAt,
  }) = _Payout;

  factory Payout.fromJson(Map<String, Object?> json) => _$PayoutFromJson(json);
}

/// `PayoutAccountOut`: where the payee's payouts are sent.
@freezed
abstract class PayoutAccount with _$PayoutAccount {
  const factory PayoutAccount({
    @JsonKey(unknownEnumValue: PayoutMethod.unknown)
    required PayoutMethod method,
    required String accountHolderName,
    required String? bankName,
    required String? accountNumber,
    required String? telebirrPhone,

    /// The holder's name matches [expectedName], or support accepted it.
    /// Withdrawals and the weekly payout need it.
    required bool verified,

    /// The courier's name, or the store's business name.
    required String expectedName,

    /// Set for 24 hours after a change; null when nothing is paused.
    required DateTime? withdrawalsBlockedUntil,
  }) = _PayoutAccount;

  factory PayoutAccount.fromJson(Map<String, Object?> json) =>
      _$PayoutAccountFromJson(json);
}

/// `PayoutOptionsOut`: what a payout account may be.
@freezed
abstract class PayoutChoices with _$PayoutChoices {
  const factory PayoutChoices({
    /// False: money cannot be sent to Telebirr now.
    required bool telebirr,

    /// The banks to choose from; null when any bank may be typed.
    required List<String>? banks,
  }) = _PayoutChoices;

  factory PayoutChoices.fromJson(Map<String, Object?> json) =>
      _$PayoutChoicesFromJson(json);
}

/// `PayoutSummaryOut`: the balances, the withdrawal rules, the weekly payout
/// and the payout account.
@freezed
abstract class PayoutSummary with _$PayoutSummary {
  const factory PayoutSummary({
    /// What can be withdrawn; never negative.
    required int availableSantim,

    /// Earned less than [settlementHoldDays] days ago, or from an order under
    /// a complaint or refund.
    required int pendingSantim,

    /// In payouts requested or being sent.
    required int requestedSantim,
    required int settlementHoldDays,
    required int minWithdrawalSantim,

    /// Taken out of each withdrawal.
    required int withdrawalFeeSantim,
    required int maxWithdrawalsPerDay,
    required int withdrawalsLeftToday,
    required bool autoWeeklyPayout,

    /// Null when the weekly payout is switched off.
    required DateTime? nextAutoPayoutAt,
    required PayoutAccount? payoutAccount,

    /// Changing the account asks for a code sent to the payee's phone.
    required bool accountChangeNeedsOtp,

    /// Null when a withdrawal is possible.
    @JsonKey(unknownEnumValue: WithdrawalBlock.unknown)
    required WithdrawalBlock? blocked,
  }) = _PayoutSummary;

  factory PayoutSummary.fromJson(Map<String, Object?> json) =>
      _$PayoutSummaryFromJson(json);
}
