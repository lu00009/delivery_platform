import 'package:freezed_annotation/freezed_annotation.dart';

import '../theme/adamago_item_icons.dart';
import 'enums.dart';
import 'money.dart';

part 'cart.freezed.dart';
part 'cart.g.dart';

/// `CartOut`: lines grouped by merchant (each merchant is a separate delivery).
@freezed
abstract class Cart with _$Cart {
  const Cart._();

  const factory Cart({
    required List<CartMerchant> merchants,
    required int maxMerchants,
    required int itemCount,
    required int subtotalSantim,
    required bool hasProblems,
  }) = _Cart;

  factory Cart.fromJson(Map<String, Object?> json) => _$CartFromJson(json);

  Money get subtotal => Money(subtotalSantim);
  bool get isEmpty => itemCount == 0;
}

/// `CartMerchantOut`.
@freezed
abstract class CartMerchant with _$CartMerchant {
  const CartMerchant._();

  const factory CartMerchant({
    required String merchantId,
    required String name,
    required String? slug,
    required String? logoUrl,
    required bool isOpenNow,
    required int subtotalSantim,
    required List<CartItem> items,
  }) = _CartMerchant;

  factory CartMerchant.fromJson(Map<String, Object?> json) =>
      _$CartMerchantFromJson(json);

  Money get subtotal => Money(subtotalSantim);
}

/// `CartItemOut`.
@freezed
abstract class CartItem with _$CartItem {
  const CartItem._();

  const factory CartItem({
    required String id,
    required String productId,
    required String productName,
    required String? imageUrl,
    required int quantity,
    required String? note,
    required List<CartOption> options,

    /// Current price (product + options).
    required int unitPriceSantim,

    /// Price when the line was added; differs when `PRICE_CHANGED`.
    required int unitPriceSnapshotSantim,
    required int lineTotalSantim,
    required List<CartItemProblem> problems,
    required DateTime createdAt,
    required DateTime updatedAt,
    String? iconKey,
  }) = _CartItem;

  factory CartItem.fromJson(Map<String, Object?> json) =>
      _$CartItemFromJson(json);

  Money get unitPrice => Money(unitPriceSantim);
  Money get lineTotal => Money(lineTotalSantim);

  /// Shown when there is no photo.
  ItemIconKey get icon => ItemIconKey.fromWire(iconKey);
}

/// `CartOptionOut`.
@freezed
abstract class CartOption with _$CartOption {
  const factory CartOption({
    required String id,
    required String groupId,
    required String name,
    required int priceDeltaSantim,
  }) = _CartOption;

  factory CartOption.fromJson(Map<String, Object?> json) =>
      _$CartOptionFromJson(json);
}

/// `CartItemProblemOut`: why a line cannot be checked out as is.
@freezed
abstract class CartItemProblem with _$CartItemProblem {
  const factory CartItemProblem({
    @JsonKey(unknownEnumValue: CartProblemCode.unknown)
    required CartProblemCode code,
    int? oldUnitPriceSantim,
    int? newUnitPriceSantim,
    int? availableQty,
    List<String>? optionIds,
    List<String>? groupIds,
  }) = _CartItemProblem;

  factory CartItemProblem.fromJson(Map<String, Object?> json) =>
      _$CartItemProblemFromJson(json);
}
