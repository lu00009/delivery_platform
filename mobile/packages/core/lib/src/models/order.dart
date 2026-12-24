import 'package:freezed_annotation/freezed_annotation.dart';

import '../location/location_service.dart' show GeoPoint;
import '../theme/adamago_item_icons.dart';
import 'address.dart';
import 'enums.dart';
import 'money.dart';

part 'order.freezed.dart';
part 'order.g.dart';

/// `OrderSummaryOut`: one row of the order history (`GET /orders`).
@freezed
abstract class OrderSummary with _$OrderSummary {
  const OrderSummary._();

  const factory OrderSummary({
    required String id,
    required String shortCode,
    required String merchantId,
    required String merchantName,
    @JsonKey(unknownEnumValue: OrderStatus.unknown) required OrderStatus status,
    required int itemCount,
    required int totalSantim,
    required DateTime createdAt,
    required DateTime updatedAt,
  }) = _OrderSummary;

  factory OrderSummary.fromJson(Map<String, Object?> json) =>
      _$OrderSummaryFromJson(json);

  Money get total => Money(totalSantim);
}

/// `OrderDetailOut`: `GET /orders/{id}`, the source of truth after any
/// realtime `order.updated` signal.
@freezed
abstract class OrderDetail with _$OrderDetail {
  const OrderDetail._();

  const factory OrderDetail({
    required String id,
    required String shortCode,
    required String merchantId,
    required String merchantName,
    @JsonKey(unknownEnumValue: OrderStatus.unknown) required OrderStatus status,
    required DeliveryAddress deliveryAddress,
    required int distanceM,
    required int subtotalSantim,
    required int deliveryFeeSantim,
    required int serviceFeeSantim,
    required int discountSantim,
    required int totalSantim,
    required List<OrderItem> items,
    required DateTime createdAt,
    @JsonKey(unknownEnumValue: DispatchStatus.unknown)
    required DispatchStatus dispatchStatus,

    /// 4-digit code the customer gives the courier; set once picked up.
    String? deliveryOtp,
    required String? cancelReason,
    required DateTime updatedAt,

    /// Status changes, oldest first.
    required List<StatusChange> history,

    /// Whether `POST /orders/{id}/cancel` is allowed now.
    @Default(false) bool canCancel,

    /// When the merchant expects the order to be ready; null until accepted.
    DateTime? prepReadyAt,

    /// Null until dispatch assigns a courier.
    OrderCourier? courier,
    OrderPayment? payment,

    /// What the customer has already rated for this order.
    @JsonKey(unknownEnumValue: ReviewTarget.unknown)
    @Default(<ReviewTarget>[])
    List<ReviewTarget> reviewedTargets,
  }) = _OrderDetail;

  factory OrderDetail.fromJson(Map<String, Object?> json) =>
      _$OrderDetailFromJson(json);

  Money get subtotal => Money(subtotalSantim);
  Money get deliveryFee => Money(deliveryFeeSantim);
  Money get serviceFee => Money(serviceFeeSantim);
  Money get discount => Money(discountSantim);
  Money get total => Money(totalSantim);

  /// When the order was delivered, from its history.
  DateTime? get deliveredAt {
    for (final change in history.reversed) {
      if (change.toStatus == OrderStatus.delivered) {
        return change.createdAt;
      }
    }
    return null;
  }
}

/// `OrderCourierOut`: the courier delivering the order.
@freezed
abstract class OrderCourier with _$OrderCourier {
  const OrderCourier._();

  const factory OrderCourier({
    required String fullName,
    @JsonKey(unknownEnumValue: VehicleType.unknown)
    required VehicleType vehicleType,

    /// A decimal string on the wire (e.g. "4.50"); null until the first rating.
    @JsonKey(fromJson: _decimalOrNull) double? ratingAvg,
    required int ratingCount,

    /// Only while the courier is on the order (assigned, picked up, on the way).
    String? phone,

    /// Last known position; only while picked up or on the way.
    double? latitude,
    double? longitude,
    DateTime? locationAt,
  }) = _OrderCourier;

  factory OrderCourier.fromJson(Map<String, Object?> json) =>
      _$OrderCourierFromJson(json);

  GeoPoint? get position {
    final lat = latitude;
    final lng = longitude;
    return lat == null || lng == null ? null : GeoPoint(lat, lng);
  }
}

double? _decimalOrNull(Object? value) => switch (value) {
  null => null,
  final num n => n.toDouble(),
  final String s => double.tryParse(s),
  _ => null,
};

/// `OrderPaymentOut`: the payment of the order's checkout.
@freezed
abstract class OrderPayment with _$OrderPayment {
  const OrderPayment._();

  const factory OrderPayment({
    @JsonKey(unknownEnumValue: PaymentMethod.unknown)
    required PaymentMethod method,
    @JsonKey(unknownEnumValue: PaymentProviderName.unknown)
    PaymentProviderName? provider,
    @JsonKey(unknownEnumValue: PaymentStatus.unknown) PaymentStatus? status,

    /// The provider's reference, else the platform's own; for receipts.
    String? reference,

    /// The whole checkout's payment (several orders in a multi-merchant one).
    int? amountSantim,
    DateTime? paidAt,
  }) = _OrderPayment;

  factory OrderPayment.fromJson(Map<String, Object?> json) =>
      _$OrderPaymentFromJson(json);

  Money? get amount => amountSantim == null ? null : Money(amountSantim!);
}

/// `OrderItemOut`.
@freezed
abstract class OrderItem with _$OrderItem {
  const OrderItem._();

  const factory OrderItem({
    required String id,
    required String? productId,
    required String productName,
    required List<OrderItemOption> options,
    required int unitPriceSantim,
    required int quantity,
    required int lineTotalSantim,
    required String? note,
    String? iconKey,
  }) = _OrderItem;

  factory OrderItem.fromJson(Map<String, Object?> json) =>
      _$OrderItemFromJson(json);

  Money get lineTotal => Money(lineTotalSantim);

  ItemIconKey get icon => ItemIconKey.fromWire(iconKey);
}

/// `OrderItemOptionOut`.
@freezed
abstract class OrderItemOption with _$OrderItemOption {
  const factory OrderItemOption({
    required String optionId,
    required String groupName,
    required String name,
    required int priceDeltaSantim,
  }) = _OrderItemOption;

  factory OrderItemOption.fromJson(Map<String, Object?> json) =>
      _$OrderItemOptionFromJson(json);
}

/// `StatusChangeOut`: one entry of an order's status history.
@freezed
abstract class StatusChange with _$StatusChange {
  const factory StatusChange({
    @JsonKey(unknownEnumValue: OrderStatus.unknown) OrderStatus? fromStatus,
    @JsonKey(unknownEnumValue: OrderStatus.unknown)
    required OrderStatus toStatus,
    @JsonKey(unknownEnumValue: ActorRole.unknown) required ActorRole actorRole,
    required String? reason,
    required DateTime createdAt,
  }) = _StatusChange;

  factory StatusChange.fromJson(Map<String, Object?> json) =>
      _$StatusChangeFromJson(json);
}
