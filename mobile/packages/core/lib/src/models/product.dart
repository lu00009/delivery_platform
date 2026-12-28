import 'package:freezed_annotation/freezed_annotation.dart';

import '../theme/adamago_item_icons.dart';
import 'money.dart';

part 'product.freezed.dart';
part 'product.g.dart';

/// `PublicProductOut`.
@freezed
abstract class Product with _$Product {
  const Product._();

  const factory Product({
    required String id,
    required String sectionId,
    required String? platformCategoryId,
    required String name,
    required String? description,
    required int priceSantim,
    required List<String> imageUrls,
    required bool requiresPrescription,
    required List<OptionGroup> optionGroups,
    String? iconKey,
    String? thumbnailUrl,
  }) = _Product;

  factory Product.fromJson(Map<String, Object?> json) =>
      _$ProductFromJson(json);

  Money get price => Money(priceSantim);

  /// Shown when there is no photo.
  ItemIconKey get icon => ItemIconKey.fromWire(iconKey);

  /// The first photo, small, for lists. An older API sends only full photos.
  String? get listImageUrl => thumbnailUrl ?? imageUrls.firstOrNull;
}

/// `OptionGroupOut`, e.g. "Size", choose 1.
@freezed
abstract class OptionGroup with _$OptionGroup {
  const factory OptionGroup({
    required String id,
    required String name,
    required int minSelect,
    required int maxSelect,
    required bool required,
    required int sortOrder,
    required List<ProductOption> options,
  }) = _OptionGroup;

  factory OptionGroup.fromJson(Map<String, Object?> json) =>
      _$OptionGroupFromJson(json);
}

/// `OptionOut`, e.g. "Large (+ETB 30.00)".
@freezed
abstract class ProductOption with _$ProductOption {
  const ProductOption._();

  const factory ProductOption({
    required String id,
    required String name,
    required int priceDeltaSantim,
    required bool isAvailable,
    required int sortOrder,
  }) = _ProductOption;

  factory ProductOption.fromJson(Map<String, Object?> json) =>
      _$ProductOptionFromJson(json);

  Money get priceDelta => Money(priceDeltaSantim);
}

/// `ProductPageOut`: one keyset page of a section's products.
@freezed
abstract class ProductPage with _$ProductPage {
  const factory ProductPage({
    required List<Product> items,
    required String? nextCursor,
  }) = _ProductPage;

  factory ProductPage.fromJson(Map<String, Object?> json) =>
      _$ProductPageFromJson(json);
}
