import 'package:freezed_annotation/freezed_annotation.dart';

import 'enums.dart';
import 'merchant_console.dart';

part 'courier.freezed.dart';
part 'courier.g.dart';

/// `CourierOut`: `GET/POST/PATCH /couriers/me`, `POST /couriers/me/submit`.
@freezed
abstract class CourierProfile with _$CourierProfile {
  const factory CourierProfile({
    required String id,
    required String fullName,
    required String? nationalIdNumber,
    @JsonKey(unknownEnumValue: VehicleType.unknown)
    required VehicleType vehicleType,
    required String? plateNumber,

    /// The vehicle insurance, motor vehicles only.
    String? insurancePolicyNumber,

    /// The last day the insurance is valid (a date, no time).
    DateTime? insuranceExpiresOn,
    @JsonKey(unknownEnumValue: CourierStatus.unknown)
    required CourierStatus status,

    /// Set by an admin on reject; shown to the courier.
    required String? rejectionReason,
    required bool isOnline,
    required double? ratingAvg,
    required int ratingCount,

    /// Types needed to submit with the current vehicle type.
    @JsonKey(unknownEnumValue: CourierDocumentType.unknown)
    required List<CourierDocumentType> requiredDocuments,
    required List<CourierDocument> documents,
    required DateTime createdAt,
    required DateTime updatedAt,
  }) = _CourierProfile;

  const CourierProfile._();

  factory CourierProfile.fromJson(Map<String, Object?> json) =>
      _$CourierProfileFromJson(json);

  /// Details and documents can change only while draft or rejected.
  bool get editable =>
      status == CourierStatus.draft || status == CourierStatus.rejected;

  /// Document types attached at least once.
  Set<CourierDocumentType> get uploadedTypes => {
    for (final d in documents) d.type,
  };
}

/// `DocumentOut`.
@freezed
abstract class CourierDocument with _$CourierDocument {
  const factory CourierDocument({
    required String id,
    @JsonKey(unknownEnumValue: CourierDocumentType.unknown)
    required CourierDocumentType type,
    @JsonKey(unknownEnumValue: CourierDocumentStatus.unknown)
    required CourierDocumentStatus status,
    required DateTime createdAt,
  }) = _CourierDocument;

  factory CourierDocument.fromJson(Map<String, Object?> json) =>
      _$CourierDocumentFromJson(json);
}

/// `CourierShiftOut`: `POST /courier/online` and `/courier/offline`.
@freezed
abstract class CourierShift with _$CourierShift {
  const factory CourierShift({
    @JsonKey(unknownEnumValue: CourierStatus.unknown)
    required CourierStatus status,
    required bool isOnline,
    required DateTime? lastLocationAt,

    /// Online with a location from the last 2 minutes: offers can arrive.
    required bool dispatchable,
    required String? activeOrderId,
  }) = _CourierShift;

  factory CourierShift.fromJson(Map<String, Object?> json) =>
      _$CourierShiftFromJson(json);
}

/// `LocationOut.ignored_reason`.
enum LocationIgnoredReason {
  /// Not newer than the stored point.
  @JsonValue('STALE')
  stale,

  /// `accuracy_m` over 100.
  @JsonValue('INACCURATE')
  inaccurate,
  @JsonValue('__unknown__')
  unknown,
}

/// `LocationOut`: `POST /courier/location`.
@freezed
abstract class LocationReceipt with _$LocationReceipt {
  const factory LocationReceipt({
    required bool accepted,
    @JsonKey(unknownEnumValue: LocationIgnoredReason.unknown)
    required LocationIgnoredReason? ignoredReason,
    required DateTime? lastLocationAt,
  }) = _LocationReceipt;

  factory LocationReceipt.fromJson(Map<String, Object?> json) =>
      _$LocationReceiptFromJson(json);
}

/// `CourierEarningsOut` (the per-day list is not used by the app yet).
@freezed
abstract class CourierEarnings with _$CourierEarnings {
  const factory CourierEarnings({
    required EarningsTotals totals,

    /// Earned and not yet paid out.
    required int pendingPayoutSantim,
  }) = _CourierEarnings;

  factory CourierEarnings.fromJson(Map<String, Object?> json) =>
      _$CourierEarningsFromJson(json);
}

/// `PresignOut`: `POST /uploads/presign`.
@freezed
abstract class PresignedUpload with _$PresignedUpload {
  const factory PresignedUpload({
    required String uploadUrl,
    required String objectKey,
    @Default('PUT') String method,

    /// Headers the PUT must send (`Content-Type`).
    required Map<String, String> headers,
    required int expiresIn,
  }) = _PresignedUpload;

  factory PresignedUpload.fromJson(Map<String, Object?> json) =>
      _$PresignedUploadFromJson(json);
}
