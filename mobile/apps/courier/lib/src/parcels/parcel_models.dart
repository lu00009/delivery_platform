import 'package:core/core.dart';
import 'package:freezed_annotation/freezed_annotation.dart';

import '../delivery/delivery_models.dart' show MapPoint;

part 'parcel_models.freezed.dart';
part 'parcel_models.g.dart';

// ---------------------------------------------------------------------------
// Offers

/// `ParcelOfferAreaOut`: roughly where (the zone, the point rounded to
/// about 1 km). Addresses and phones come only after accepting.
@freezed
abstract class ParcelOfferArea with _$ParcelOfferArea {
  const factory ParcelOfferArea({
    required String? areaName,
    required double latitude,
    required double longitude,
  }) = _ParcelOfferArea;

  const ParcelOfferArea._();

  factory ParcelOfferArea.fromJson(Map<String, Object?> json) =>
      _$ParcelOfferAreaFromJson(json);

  MapPoint get point => MapPoint(latitude: latitude, longitude: longitude);
}

/// `ParcelOfferOut`: `GET /courier/parcel-offers/current`.
@freezed
abstract class ParcelOffer with _$ParcelOffer {
  const factory ParcelOffer({
    required String id,
    required String parcelId,
    required String shortCode,

    /// `offered`, `accepted`, `declined`, `expired`, `withdrawn`.
    required String status,
    required DateTime expiresAt,

    /// Seconds until [expiresAt] by the server's clock when it answered.
    required int secondsLeft,
    @JsonKey(unknownEnumValue: ParcelSize.unknown) required ParcelSize size,
    required ParcelOfferArea pickup,
    required ParcelOfferArea dropoff,
    required int distanceToPickupM,

    /// Road distance pickup to drop-off.
    required int distanceM,
    required int courierEarningSantim,
  }) = _ParcelOffer;

  const ParcelOffer._();

  factory ParcelOffer.fromJson(Map<String, Object?> json) =>
      _$ParcelOfferFromJson(json);

  Money get earning => Money(courierEarningSantim);
}

// ---------------------------------------------------------------------------
// The parcel in progress

/// `ParcelLocationOut`: the pickup (the sender's contact).
@freezed
abstract class ParcelPlace with _$ParcelPlace {
  const factory ParcelPlace({
    required double latitude,
    required double longitude,
    required String addressText,
    required String? landmark,
    required String? instructions,
    required String contactName,
    required String contactPhone,

    /// Drop-off only.
    String? recipientName,
    String? recipientPhone,
  }) = _ParcelPlace;

  factory ParcelPlace.fromJson(Map<String, Object?> json) =>
      _$ParcelPlaceFromJson(json);
}

/// `CourierStep`: what the courier does next, from the server.
@JsonEnum(fieldRename: FieldRename.snake)
enum ParcelStep {
  goToPickup,
  pickUp,
  goToDropoff,
  handOver,
  returnToSender,
  contactSupport,

  /// A step this app does not know (a newer server).
  unknown,
}

/// `CourierParcelOut`: `GET /courier/parcels/current` and every step's
/// answer.
@freezed
abstract class CourierParcel with _$CourierParcel {
  const factory CourierParcel({
    required String id,
    required String shortCode,
    @JsonKey(unknownEnumValue: ParcelStatus.unknown)
    required ParcelStatus status,
    @JsonKey(unknownEnumValue: ParcelStep.unknown)
    required ParcelStep currentStep,
    @JsonKey(unknownEnumValue: ParcelSize.unknown) required ParcelSize size,
    required String description,
    required ParcelPlace pickup,
    required ParcelPlace dropoff,
    required int distanceM,
    required int courierEarningSantim,
    required int pickupCodeAttemptsLeft,
    required int deliveryCodeAttemptsLeft,

    /// When the courier arrived at the current stop (the wait timer), null
    /// while driving. Older servers do not send it: the app then counts
    /// from when the courier pressed "Arrived".
    DateTime? waitStartedAt,

    /// Minutes of waiting that are free (`free_wait_min`).
    @Default(0) int freeWaitMin,

    /// What the sender says the item is worth.
    @Default(0) int declaredValueSantim,

    /// The sender's photos of the item (presigned, short-lived), to compare
    /// at pickup.
    @Default(<String>[]) List<String> photoUrls,
  }) = _CourierParcel;

  const CourierParcel._();

  factory CourierParcel.fromJson(Map<String, Object?> json) =>
      _$CourierParcelFromJson(json);

  Money get earning => Money(courierEarningSantim);

  /// Sent back to the sender by an admin.
  bool get returning => status == ParcelStatus.returning;

  /// Until the parcel is in the courier's hands: the pickup is the
  /// destination.
  bool get beforePickup =>
      status == ParcelStatus.courierAssigned ||
      status == ParcelStatus.courierAtPickup;

  /// Where the courier is going now: the pickup before pickup and while
  /// returning, else the drop-off.
  ParcelPlace get destination => beforePickup || returning ? pickup : dropoff;
}

/// The 5 `ParcelIssueType`s of `POST /courier/parcels/{id}/issue`.
enum ParcelIssueType {
  @JsonValue('SENDER_UNREACHABLE')
  senderUnreachable('SENDER_UNREACHABLE'),
  @JsonValue('RECIPIENT_UNREACHABLE')
  recipientUnreachable('RECIPIENT_UNREACHABLE'),
  @JsonValue('WRONG_LOCATION')
  wrongLocation('WRONG_LOCATION'),
  @JsonValue('PARCEL_DAMAGED')
  parcelDamaged('PARCEL_DAMAGED'),
  @JsonValue('OTHER')
  other('OTHER');

  const ParcelIssueType(this.apiValue);
  final String apiValue;

  /// The server requires a note with [other].
  bool get needsNote => this == ParcelIssueType.other;
}

/// The refusal reasons a courier can send (`RefusalReason`, without
/// `unknown`).
const refusalReasons = [
  RefusalReason.prohibited,
  RefusalReason.tooLarge,
  RefusalReason.notAsDescribed,
  RefusalReason.senderAbsent,
];

String refusalApiValue(RefusalReason r) => switch (r) {
  RefusalReason.prohibited => 'PROHIBITED',
  RefusalReason.tooLarge => 'TOO_LARGE',
  RefusalReason.notAsDescribed => 'NOT_AS_DESCRIBED',
  RefusalReason.senderAbsent || RefusalReason.unknown => 'SENDER_ABSENT',
};

// ---------------------------------------------------------------------------
// Earnings

/// What a parcel earning line is.
@JsonEnum(fieldRename: FieldRename.snake)
enum ParcelEarningKind {
  /// Delivered, returned, or paid although an admin marked it failed.
  parcel,

  /// The sender cancelled after assignment, or the courier refused it at
  /// pickup.
  cancellationFee,
  unknown,
}

/// `CourierParcelEarningOut`: `GET /courier/parcel-earnings`, one line per
/// credit.
@freezed
abstract class ParcelEarning with _$ParcelEarning {
  const factory ParcelEarning({
    required String id,
    required String parcelId,
    required String shortCode,
    @JsonKey(unknownEnumValue: ParcelEarningKind.unknown)
    required ParcelEarningKind kind,
    @JsonKey(unknownEnumValue: ParcelStatus.unknown)
    required ParcelStatus outcome,
    @JsonKey(unknownEnumValue: ParcelSize.unknown) required ParcelSize size,
    required int amountSantim,
    required DateTime earnedAt,
  }) = _ParcelEarning;

  factory ParcelEarning.fromJson(Map<String, Object?> json) =>
      _$ParcelEarningFromJson(json);
}
