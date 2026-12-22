import 'package:freezed_annotation/freezed_annotation.dart';

import 'enums.dart';
import 'money.dart';

part 'checkout.freezed.dart';
part 'checkout.g.dart';

/// `QuoteOut` of `POST /checkout/quote`: the prices the customer pays, valid
/// until [expiresAt]. `POST /checkout/place` places exactly these numbers.
@freezed
abstract class Quote with _$Quote {
  const Quote._();

  const factory Quote({
    required String quoteId,
    required DateTime expiresAt,
    required String addressId,
    required String? promoCode,
    required List<QuoteGroup> groups,
    required int subtotalSantim,
    required int deliveryFeeSantim,
    required int serviceFeeSantim,
    required int discountSantim,
    required int totalSantim,
  }) = _Quote;

  factory Quote.fromJson(Map<String, Object?> json) => _$QuoteFromJson(json);

  Money get subtotal => Money(subtotalSantim);
  Money get deliveryFee => Money(deliveryFeeSantim);
  Money get serviceFee => Money(serviceFeeSantim);
  Money get discount => Money(discountSantim);
  Money get total => Money(totalSantim);
}

/// `QuoteGroupOut`: one merchant's part of the checkout (one order).
@freezed
abstract class QuoteGroup with _$QuoteGroup {
  const QuoteGroup._();

  const factory QuoteGroup({
    required String merchantId,
    required String merchantName,
    required int distanceM,
    required int subtotalSantim,
    required int deliveryFeeSantim,
    required int serviceFeeSantim,
    required int discountSantim,
    required int totalSantim,
  }) = _QuoteGroup;

  factory QuoteGroup.fromJson(Map<String, Object?> json) =>
      _$QuoteGroupFromJson(json);

  Money get subtotal => Money(subtotalSantim);
  Money get deliveryFee => Money(deliveryFeeSantim);
  Money get serviceFee => Money(serviceFeeSantim);
  Money get discount => Money(discountSantim);
  Money get total => Money(totalSantim);
}

/// `PlaceOut` of `POST /checkout/place`, without the orders (the app pays
/// for the checkout group and then shows the orders from `/orders`).
@freezed
abstract class PlacedCheckout with _$PlacedCheckout {
  const PlacedCheckout._();

  const factory PlacedCheckout({
    required String checkoutGroupId,
    @JsonKey(unknownEnumValue: PaymentMethod.unknown)
    required PaymentMethod paymentMethod,
    required int totalSantim,
    required DateTime createdAt,
  }) = _PlacedCheckout;

  factory PlacedCheckout.fromJson(Map<String, Object?> json) =>
      _$PlacedCheckoutFromJson(json);

  Money get total => Money(totalSantim);
}

/// `PaymentInitiateOut` of `POST /payments/initiate`.
@freezed
abstract class PaymentSession with _$PaymentSession {
  const factory PaymentSession({
    required String paymentId,

    /// Null for a parcel payment.
    String? checkoutGroupId,

    /// Null for a checkout payment.
    String? parcelId,
    @JsonKey(unknownEnumValue: PaymentProviderName.unknown)
    required PaymentProviderName provider,
    @JsonKey(unknownEnumValue: PaymentStatus.unknown)
    required PaymentStatus status,
    required int amountSantim,

    /// Open in a browser. Coming back from it proves nothing: poll
    /// `GET /payments/{id}/status`.
    required String checkoutUrl,
  }) = _PaymentSession;

  factory PaymentSession.fromJson(Map<String, Object?> json) =>
      _$PaymentSessionFromJson(json);
}

/// `PaymentStatusOut` of `GET /payments/{id}/status`.
@freezed
abstract class PaymentState with _$PaymentState {
  const PaymentState._();

  const factory PaymentState({
    required String paymentId,

    /// Null for a parcel payment.
    String? checkoutGroupId,

    /// Null for a checkout payment.
    String? parcelId,
    @JsonKey(unknownEnumValue: PaymentStatus.unknown)
    required PaymentStatus status,

    /// True once the status will not change by itself.
    required bool isFinal,
    required int amountSantim,
    required DateTime? paidAt,
  }) = _PaymentState;

  factory PaymentState.fromJson(Map<String, Object?> json) =>
      _$PaymentStateFromJson(json);

  Money get amount => Money(amountSantim);
}
