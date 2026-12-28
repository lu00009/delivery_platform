import 'package:freezed_annotation/freezed_annotation.dart';

import '../theme/adamago_item_icons.dart';
import 'enums.dart';
import 'money.dart';
import 'order.dart';

part 'merchant_console.freezed.dart';
part 'merchant_console.g.dart';

// What the merchant app reads: its store, its orders, its products and its
// earnings.

/// `MerchantMeOut` (`GET /merchants/me`). The owner's view has [status] and
/// [rejectionReason]; the staff view has neither (staff only exist for a
/// store that already runs).
@freezed
abstract class MerchantMe with _$MerchantMe {
  const MerchantMe._();

  const factory MerchantMe({
    /// `owner` or `staff`.
    required String view,
    required String id,
    required String name,
    @JsonKey(unknownEnumValue: MerchantStatus.unknown) MerchantStatus? status,
    String? rejectionReason,
    required bool isOpen,
    required int prepTimeDefaultMin,
  }) = _MerchantMe;

  factory MerchantMe.fromJson(Map<String, Object?> json) =>
      _$MerchantMeFromJson(json);

  bool get isOwner => view == 'owner';

  /// Staff see no status: they only exist for an approved store.
  bool get isApproved => status == null || status == MerchantStatus.approved;
}

/// `StoreStatusOut`: `POST /merchant/store/open` and `/close`.
@freezed
abstract class StoreStatus with _$StoreStatus {
  const factory StoreStatus({
    required String merchantId,
    required bool isOpen,
    required DateTime updatedAt,
  }) = _StoreStatus;

  factory StoreStatus.fromJson(Map<String, Object?> json) =>
      _$StoreStatusFromJson(json);
}

/// `MerchantOrderSummaryOut`: one row of `GET /merchant/orders`.
@freezed
abstract class MerchantOrderSummary with _$MerchantOrderSummary {
  const MerchantOrderSummary._();

  const factory MerchantOrderSummary({
    required String id,
    required String shortCode,
    @JsonKey(unknownEnumValue: OrderStatus.unknown) required OrderStatus status,
    required int itemCount,
    required int subtotalSantim,
    required int totalSantim,
    required int prepMinutes,
    required DateTime createdAt,
    DateTime? acceptedAt,

    /// While `payment_confirmed`: when the order is rejected automatically.
    DateTime? acceptDeadlineAt,
    required DateTime updatedAt,
  }) = _MerchantOrderSummary;

  factory MerchantOrderSummary.fromJson(Map<String, Object?> json) =>
      _$MerchantOrderSummaryFromJson(json);

  Money get subtotal => Money(subtotalSantim);

  /// When the merchant said it would be ready; null until accepted.
  DateTime? get readyBy => acceptedAt?.add(Duration(minutes: prepMinutes));
}

/// `MerchantDeliveryAddressOut`: shown once the order is accepted.
@freezed
abstract class MerchantDeliveryAddress with _$MerchantDeliveryAddress {
  const factory MerchantDeliveryAddress({
    required String addressText,
    String? landmark,
    String? instructions,
  }) = _MerchantDeliveryAddress;

  factory MerchantDeliveryAddress.fromJson(Map<String, Object?> json) =>
      _$MerchantDeliveryAddressFromJson(json);
}

/// `MerchantOrderDetailOut`: `GET /merchant/orders/{id}` and the answer of
/// every move (accept, reject, preparing, ready).
@freezed
abstract class MerchantOrderDetail with _$MerchantOrderDetail {
  const MerchantOrderDetail._();

  const factory MerchantOrderDetail({
    required String id,
    required String shortCode,
    required String merchantId,
    @JsonKey(unknownEnumValue: OrderStatus.unknown) required OrderStatus status,

    /// A [RejectReason] code (or `MERCHANT_TIMEOUT`) once rejected.
    String? cancelReason,
    required String customerPhoneMasked,
    MerchantDeliveryAddress? deliveryAddress,
    required int prepMinutes,
    required int subtotalSantim,
    required int commissionSantim,
    required int totalSantim,
    required List<OrderItem> items,
    required DateTime createdAt,
    DateTime? acceptedAt,
    DateTime? acceptDeadlineAt,
    required DateTime updatedAt,
  }) = _MerchantOrderDetail;

  factory MerchantOrderDetail.fromJson(Map<String, Object?> json) =>
      _$MerchantOrderDetailFromJson(json);

  Money get subtotal => Money(subtotalSantim);
  Money get commission => Money(commissionSantim);

  /// What the store earns: the subtotal less the platform's commission.
  Money get storeEarning => Money(subtotalSantim - commissionSantim);

  DateTime? get readyBy => acceptedAt?.add(Duration(minutes: prepMinutes));
}

/// `ProductOut` as the merchant app needs it (availability list).
@freezed
abstract class CatalogProduct with _$CatalogProduct {
  const CatalogProduct._();

  const factory CatalogProduct({
    required String id,
    required String sectionId,
    required String name,
    required int priceSantim,
    required bool isAvailable,
    required bool isActive,
    int? stockQty,
    String? iconKey,
    String? thumbnailUrl,
  }) = _CatalogProduct;

  factory CatalogProduct.fromJson(Map<String, Object?> json) =>
      _$CatalogProductFromJson(json);

  Money get price => Money(priceSantim);

  /// Shown when there is no photo.
  ItemIconKey get icon => ItemIconKey.fromWire(iconKey);
}

/// `EarningsTotalsOut`.
@freezed
abstract class EarningsTotals with _$EarningsTotals {
  const factory EarningsTotals({
    required int orderCount,
    required int grossSantim,
    required int commissionSantim,
    required int refundsSantim,
    required int adjustmentsSantim,
    required int netSantim,
    required int payoutsSantim,
  }) = _EarningsTotals;

  factory EarningsTotals.fromJson(Map<String, Object?> json) =>
      _$EarningsTotalsFromJson(json);
}

/// `MerchantEarningsOut` (owner only). Days are Addis Ababa days; orders
/// count on the day they were delivered.
@freezed
abstract class MerchantEarnings with _$MerchantEarnings {
  const factory MerchantEarnings({
    required EarningsTotals totals,
    required int pendingPayoutSantim,
  }) = _MerchantEarnings;

  factory MerchantEarnings.fromJson(Map<String, Object?> json) =>
      _$MerchantEarningsFromJson(json);
}
