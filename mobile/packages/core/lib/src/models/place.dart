import 'package:freezed_annotation/freezed_annotation.dart';

part 'place.freezed.dart';
part 'place.g.dart';

/// Where a [Place] was found.
@JsonEnum(fieldRename: FieldRename.snake)
enum PlaceSource {
  landmark,
  savedAddress,
  recent,
  geocoder,
  @JsonValue('__unknown__')
  unknown,
}

/// What kind of landmark a [Place] is; it picks the icon.
@JsonEnum(fieldRename: FieldRename.snake)
enum LandmarkCategory {
  university,
  school,
  hospital,
  busStation,
  trainStation,
  hotel,
  market,
  governmentOffice,
  bank,
  placeOfWorship,
  area,
  other,
}

/// `FoundPlaceOut`: one result of the place search.
@freezed
abstract class Place with _$Place {
  const factory Place({
    required String name,

    /// The zone, neighbourhood or landmark it is in or near.
    required String? area,
    required double lat,
    required double lng,
    @JsonKey(unknownEnumValue: PlaceSource.unknown) required PlaceSource source,

    /// Landmarks only.
    @JsonKey(unknownEnumValue: LandmarkCategory.other)
    required LandmarkCategory? category,

    /// False: outside the delivery area.
    required bool inZone,
  }) = _Place;

  factory Place.fromJson(Map<String, Object?> json) => _$PlaceFromJson(json);
}

/// `PlaceSearchOut`: `GET /geo/search`, at most 8 places.
@freezed
abstract class PlaceSearchResult with _$PlaceSearchResult {
  const factory PlaceSearchResult({
    required List<Place> items,

    /// Credit to show under the results of an outside provider.
    required String? attribution,
  }) = _PlaceSearchResult;

  factory PlaceSearchResult.fromJson(Map<String, Object?> json) =>
      _$PlaceSearchResultFromJson(json);
}

/// What names a pin.
@JsonEnum(fieldRename: FieldRename.snake)
enum PinNameSource {
  /// A landmark nearby: "Near {name}".
  landmark,

  /// The delivery area the pin is in.
  area,
}

/// `ReverseOut`: `GET /geo/reverse`. Both null when nothing is known.
@freezed
abstract class PinName with _$PinName {
  const factory PinName({
    required String? name,
    @JsonKey(unknownEnumValue: PinNameSource.area)
    required PinNameSource? source,
  }) = _PinName;

  factory PinName.fromJson(Map<String, Object?> json) =>
      _$PinNameFromJson(json);
}
