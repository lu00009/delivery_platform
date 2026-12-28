import 'package:freezed_annotation/freezed_annotation.dart';

import '../theme/adamago_item_icons.dart';
import 'merchant.dart';
import 'money.dart';

part 'search.freezed.dart';
part 'search.g.dart';

/// `SearchOut`: `GET /search`. Best match first, at most 20 of each.
@freezed
abstract class SearchResult with _$SearchResult {
  const SearchResult._();

  const factory SearchResult({
    required List<MerchantCard> merchants,
    required List<ProductHit> products,
  }) = _SearchResult;

  factory SearchResult.fromJson(Map<String, Object?> json) =>
      _$SearchResultFromJson(json);

  bool get isEmpty => merchants.isEmpty && products.isEmpty;
}

/// `ProductHitOut`: a product in search results, with its merchant.
@freezed
abstract class ProductHit with _$ProductHit {
  const ProductHit._();

  const factory ProductHit({
    required String id,
    required String name,
    required String? description,
    required int priceSantim,
    required List<String> imageUrls,
    required bool requiresPrescription,
    required MerchantRef merchant,
    String? iconKey,
    String? thumbnailUrl,
  }) = _ProductHit;

  factory ProductHit.fromJson(Map<String, Object?> json) =>
      _$ProductHitFromJson(json);

  Money get price => Money(priceSantim);

  /// Shown when there is no photo.
  ItemIconKey get icon => ItemIconKey.fromWire(iconKey);

  /// The first photo, small, for lists. An older API sends only full photos.
  String? get listImageUrl => thumbnailUrl ?? imageUrls.firstOrNull;
}

/// `MerchantRefOut`.
@freezed
abstract class MerchantRef with _$MerchantRef {
  const factory MerchantRef({
    required String id,
    required String? slug,
    required String name,
    required int distanceM,
    required bool isOpenNow,
  }) = _MerchantRef;

  factory MerchantRef.fromJson(Map<String, Object?> json) =>
      _$MerchantRefFromJson(json);
}
