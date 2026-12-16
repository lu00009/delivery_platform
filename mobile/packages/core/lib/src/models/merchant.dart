import 'package:freezed_annotation/freezed_annotation.dart';

import 'enums.dart';
import 'product.dart';

part 'merchant.freezed.dart';
part 'merchant.g.dart';

/// `MerchantCardOut`: a merchant in browse lists (`GET /merchants`).
@freezed
abstract class MerchantCard with _$MerchantCard {
  const factory MerchantCard({
    required String id,
    required String? slug,
    required String name,
    @JsonKey(unknownEnumValue: MerchantCategory.unknown)
    required MerchantCategory category,
    required String? description,
    required String? logoUrl,
    required String? coverUrl,
    required String? addressText,
    required double latitude,
    required double longitude,
    required int distanceM,
    required bool isOpenNow,
    required double? ratingAvg,
    required int ratingCount,
    required int prepTimeDefaultMin,
  }) = _MerchantCard;

  factory MerchantCard.fromJson(Map<String, Object?> json) =>
      _$MerchantCardFromJson(json);
}

/// `MerchantDetailOut`: `GET /merchants/{id_or_slug}`. Each section carries
/// its first page of products; later pages come from
/// `GET /merchants/{id}/products?section_id&cursor`.
@freezed
abstract class MerchantDetail with _$MerchantDetail {
  const factory MerchantDetail({
    required String id,
    required String? slug,
    required String name,
    @JsonKey(unknownEnumValue: MerchantCategory.unknown)
    required MerchantCategory category,
    required String? description,
    required String? logoUrl,
    required String? coverUrl,
    required String? addressText,
    required double latitude,
    required double longitude,
    required int? distanceM,
    required bool isOpenNow,
    required double? ratingAvg,
    required int ratingCount,
    required int prepTimeDefaultMin,
    required List<OpeningHours> hours,
    required List<MenuSection> sections,
  }) = _MerchantDetail;

  factory MerchantDetail.fromJson(Map<String, Object?> json) =>
      _$MerchantDetailFromJson(json);
}

/// `HoursOut`. [weekday] 0 = Monday. Times are local `HH:MM:SS` strings.
@freezed
abstract class OpeningHours with _$OpeningHours {
  const factory OpeningHours({
    required int weekday,
    required bool closed,
    required String? opensAt,
    required String? closesAt,
  }) = _OpeningHours;

  factory OpeningHours.fromJson(Map<String, Object?> json) =>
      _$OpeningHoursFromJson(json);
}

/// `PublicSectionOut`.
@freezed
abstract class MenuSection with _$MenuSection {
  const factory MenuSection({
    required String id,
    required String name,
    required int productCount,
    required List<Product> products,
    required String? nextCursor,
  }) = _MenuSection;

  factory MenuSection.fromJson(Map<String, Object?> json) =>
      _$MenuSectionFromJson(json);
}
