import 'package:core/core.dart';
import 'package:freezed_annotation/freezed_annotation.dart';

part 'delivery_models.freezed.dart';
part 'delivery_models.g.dart';

// ---------------------------------------------------------------------------
// Offers

/// `OfferMerchantOut`.
@freezed
abstract class OfferMerchant with _$OfferMerchant {
  const factory OfferMerchant({
    required String id,
    required String name,
    required String addressText,
    required double latitude,
    required double longitude,
  }) = _OfferMerchant;

  factory OfferMerchant.fromJson(Map<String, Object?> json) =>
      _$OfferMerchantFromJson(json);
}

/// A map point (`OfferDropOffOut`: the drop-off before the courier has the
/// order, without its address).
@freezed
abstract class MapPoint with _$MapPoint {
  const factory MapPoint({
    required double latitude,
    required double longitude,
  }) = _GeoPoint;

  factory MapPoint.fromJson(Map<String, Object?> json) =>
      _$GeoPointFromJson(json);
}

/// `OfferOut`: `GET /courier/offers/current`, `POST .../decline`.
@freezed
abstract class Offer with _$Offer {
  const factory Offer({
    required String id,
    required String orderId,
    required String shortCode,

    /// `offered`, `accepted`, `declined`, `expired`, `withdrawn`.
    required String status,
    required DateTime expiresAt,

    /// Seconds until [expiresAt] by the server's clock when it answered.
    required int secondsLeft,
    required OfferMerchant merchant,
    required MapPoint dropOff,
    required int distanceToMerchantM,
    required int deliveryDistanceM,
    required int courierEarningSantim,
    required int itemCount,
  }) = _Offer;

  const Offer._();

  factory Offer.fromJson(Map<String, Object?> json) => _$OfferFromJson(json);

  Money get earning => Money(courierEarningSantim);
}

// ---------------------------------------------------------------------------
// Deliveries

/// `DeliveryMerchantOut`.
@freezed
abstract class DeliveryMerchant with _$DeliveryMerchant {
  const factory DeliveryMerchant({
    required String id,
    required String name,
    required String phone,
    required String addressText,
    required double latitude,
    required double longitude,
  }) = _DeliveryMerchant;

  factory DeliveryMerchant.fromJson(Map<String, Object?> json) =>
      _$DeliveryMerchantFromJson(json);
}

/// `DropOffOut`.
@freezed
abstract class DropOff with _$DropOff {
  const factory DropOff({
    required double latitude,
    required double longitude,
    required String addressText,
    required String? landmark,
    required String? instructions,
  }) = _DropOff;

  factory DropOff.fromJson(Map<String, Object?> json) =>
      _$DropOffFromJson(json);
}

/// `DeliveryItemOut`.
@freezed
abstract class DeliveryItem with _$DeliveryItem {
  const factory DeliveryItem({
    required String productName,
    required int quantity,
    required List<String> options,
    required String? note,
  }) = _DeliveryItem;

  factory DeliveryItem.fromJson(Map<String, Object?> json) =>
      _$DeliveryItemFromJson(json);
}

/// `DeliveryStep`: what the courier does next. Only
/// `GET /courier/deliveries/current` sends it; [Delivery.step] derives the
/// same value from a step response.
@JsonEnum(fieldRename: FieldRename.snake)
enum DeliveryStep {
  goToMerchant,
  waitForOrder,
  pickUp,
  goToCustomer,
  handOver,
  contactSupport,

  /// The order left the courier's hands (delivered, cancelled, failed).
  finished,
  @JsonValue('__unknown__')
  unknown,
}

/// `DeliveryOut` / `CurrentDeliveryOut`: the order as its courier sees it.
@freezed
abstract class Delivery with _$Delivery {
  const factory Delivery({
    required String orderId,
    required String shortCode,
    @JsonKey(unknownEnumValue: OrderStatus.unknown) required OrderStatus status,
    required DeliveryMerchant merchant,
    required DropOff dropOff,

    /// Shown from pickup on.
    required String? customerPhone,
    required List<DeliveryItem> items,
    required int deliveryDistanceM,
    required int courierEarningSantim,
    required int prepMinutes,
    required DateTime? arrivedAtMerchantAt,
    required DateTime? arrivedAtCustomerAt,
    required int otpAttemptsLeft,

    /// Only from `GET /courier/deliveries/current`.
    @JsonKey(unknownEnumValue: DeliveryStep.unknown) DeliveryStep? currentStep,
  }) = _Delivery;

  const Delivery._();

  factory Delivery.fromJson(Map<String, Object?> json) =>
      _$DeliveryFromJson(json);

  Money get earning => Money(courierEarningSantim);

  /// The server's step when it sent one, else the same rules as the server's
  /// `current_step` (`deliveries/service.py`), from this response's fields.
  DeliveryStep get step {
    final sent = currentStep;
    if (sent != null && sent != DeliveryStep.unknown) {
      return sent;
    }
    switch (status) {
      case OrderStatus.accepted ||
          OrderStatus.preparing ||
          OrderStatus.readyForPickup ||
          OrderStatus.courierAssigned:
        if (arrivedAtMerchantAt == null) {
          return DeliveryStep.goToMerchant;
        }
        return readyForPickup ? DeliveryStep.pickUp : DeliveryStep.waitForOrder;
      case OrderStatus.pickedUp || OrderStatus.onTheWay:
        if (otpAttemptsLeft <= 0) {
          return DeliveryStep.contactSupport;
        }
        return arrivedAtCustomerAt == null
            ? DeliveryStep.goToCustomer
            : DeliveryStep.handOver;
      case OrderStatus.delivered ||
          OrderStatus.cancelled ||
          OrderStatus.rejected ||
          OrderStatus.failed:
        return DeliveryStep.finished;
      case OrderStatus.pendingPayment ||
          OrderStatus.paymentConfirmed ||
          OrderStatus.unknown:
        return DeliveryStep.unknown;
    }
  }

  /// The merchant marked it ready: the courier may confirm pickup.
  bool get readyForPickup =>
      status == OrderStatus.readyForPickup ||
      status == OrderStatus.courierAssigned;

  /// Still at the merchant's: navigate there, else to the customer.
  bool get beforePickup => switch (step) {
    DeliveryStep.goToMerchant ||
    DeliveryStep.waitForOrder ||
    DeliveryStep.pickUp => true,
    _ => false,
  };
}

/// The 5 `DeliveryIssueType`s of `POST /courier/orders/{id}/issue`.
enum IssueType {
  @JsonValue('CUSTOMER_UNREACHABLE')
  customerUnreachable,
  @JsonValue('WRONG_LOCATION')
  wrongLocation,
  @JsonValue('MERCHANT_NOT_READY')
  merchantNotReady,
  @JsonValue('ORDER_UNAVAILABLE')
  orderUnavailable,
  @JsonValue('OTHER')
  other;

  String get apiValue => switch (this) {
    IssueType.customerUnreachable => 'CUSTOMER_UNREACHABLE',
    IssueType.wrongLocation => 'WRONG_LOCATION',
    IssueType.merchantNotReady => 'MERCHANT_NOT_READY',
    IssueType.orderUnavailable => 'ORDER_UNAVAILABLE',
    IssueType.other => 'OTHER',
  };

  /// The server requires a note with [other].
  bool get needsNote => this == IssueType.other;
}

// ---------------------------------------------------------------------------
// Earnings

/// One local day of `GET /courier/earnings` (`EarningsDayOut`).
@freezed
abstract class EarningsDay with _$EarningsDay {
  const factory EarningsDay({
    /// The Addis Ababa day, at midnight UTC.
    required DateTime date,
    required int orderCount,

    /// Everything earned that day: orders, parcels and cancellation fees.
    required int netSantim,

    /// Parcels delivered, returned or paid although failed, and what they
    /// earned (part of [netSantim]). Older servers do not send them.
    @Default(0) int parcelCount,
    @Default(0) int parcelSantim,

    /// Cancellation fees (late sender cancels, refusals at pickup), part of
    /// [netSantim].
    @Default(0) int cancellationFeeSantim,
  }) = _EarningsDay;

  factory EarningsDay.fromJson(Map<String, Object?> json) =>
      _$EarningsDayFromJson(json);
}

/// What a period earned: [net] in all, of which [parcelNet] for [parcels]
/// parcels and [cancellationFees].
typedef EarningsTotal = ({
  Money net,
  int orders,
  int parcels,
  Money parcelNet,
  Money cancellationFees,
});

/// `GET /courier/earnings` with its days (`CourierEarningsOut`).
@freezed
abstract class EarningsRange with _$EarningsRange {
  const factory EarningsRange({
    required List<EarningsDay> days,

    /// Earned and not yet paid out.
    required int pendingPayoutSantim,
  }) = _EarningsRange;

  const EarningsRange._();

  factory EarningsRange.fromJson(Map<String, Object?> json) =>
      _$EarningsRangeFromJson(json);

  /// Totals of the days from [from] (inclusive, a day at midnight UTC).
  EarningsTotal since(DateTime from) {
    var net = 0;
    var orders = 0;
    var parcels = 0;
    var parcelNet = 0;
    var fees = 0;
    for (final d in days) {
      if (!d.date.isBefore(from)) {
        net += d.netSantim;
        orders += d.orderCount;
        parcels += d.parcelCount;
        parcelNet += d.parcelSantim;
        fees += d.cancellationFeeSantim;
      }
    }
    return (
      net: Money(net),
      orders: orders,
      parcels: parcels,
      parcelNet: Money(parcelNet),
      cancellationFees: Money(fees),
    );
  }
}

/// `DeliveryHistoryOut`: `GET /courier/deliveries`.
@freezed
abstract class PastDelivery with _$PastDelivery {
  const factory PastDelivery({
    required String orderId,
    required String shortCode,
    required String merchantName,
    required String dropOffAddressText,
    required int deliveryDistanceM,
    required int courierEarningSantim,
    required DateTime deliveredAt,
  }) = _PastDelivery;

  factory PastDelivery.fromJson(Map<String, Object?> json) =>
      _$PastDeliveryFromJson(json);
}

enum PayoutStatus {
  requested,
  paid,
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

/// `CourierPayoutOut`: `GET /courier/payouts`.
@freezed
abstract class Payout with _$Payout {
  const factory Payout({
    required String id,
    required int amountSantim,
    required DateTime periodStart,
    required DateTime periodEnd,
    @JsonKey(unknownEnumValue: PayoutStatus.unknown)
    required PayoutStatus status,
    @JsonKey(unknownEnumValue: PayoutMethod.unknown)
    required PayoutMethod? method,
    required String? reference,
    required DateTime? paidAt,
    required DateTime createdAt,
  }) = _Payout;

  factory Payout.fromJson(Map<String, Object?> json) => _$PayoutFromJson(json);
}

/// `PayoutAccountOut`: where finance sends the courier's payouts
/// (`GET/PUT /couriers/me/payout-account`).
@freezed
abstract class PayoutAccount with _$PayoutAccount {
  const factory PayoutAccount({
    @JsonKey(unknownEnumValue: PayoutMethod.unknown)
    required PayoutMethod method,
    required String accountHolderName,
    required String? bankName,
    required String? accountNumber,
    required String? telebirrPhone,
    required DateTime updatedAt,
  }) = _PayoutAccount;

  factory PayoutAccount.fromJson(Map<String, Object?> json) =>
      _$PayoutAccountFromJson(json);
}

/// One page of a `Page[...]` list (`items`, `page`, `has_next`).
class ListPage<T> {
  const ListPage({
    required this.items,
    required this.page,
    required this.hasNext,
  });

  final List<T> items;
  final int page;
  final bool hasNext;

  static ListPage<T> parse<T>(
    Map<String, Object?> json,
    T Function(Map<String, Object?>) item,
  ) => ListPage(
    items: [
      for (final e in json['items']! as List<Object?>)
        item(e! as Map<String, Object?>),
    ],
    page: json['page']! as int,
    hasNext: json['has_next']! as bool,
  );
}
