import 'package:freezed_annotation/freezed_annotation.dart';

import '../location/location_service.dart' show GeoPoint;
import 'enums.dart';
import 'money.dart';
import 'order.dart';

part 'parcel.freezed.dart';
part 'parcel.g.dart';

// AdamaGo Send: parcels a customer sends to someone else (`/parcels`).

/// What the sender declares; the price and the vehicles that may carry it
/// depend on it. Smallest first.
@JsonEnum(fieldRename: FieldRename.snake)
enum ParcelSize {
  envelope,
  small,
  medium,
  large,
  @JsonValue('__unknown__')
  unknown;

  /// The sizes a sender can choose, smallest first.
  static const choices = [envelope, small, medium, large];
}

/// The parcel lifecycle. `delivered`, `returned`, `refused_at_pickup`,
/// `cancelled` and `failed` are final.
@JsonEnum(fieldRename: FieldRename.snake)
enum ParcelStatus {
  pendingPayment,
  searchingCourier,
  courierAssigned,
  courierAtPickup,
  pickedUp,
  onTheWay,
  atDropoff,
  delivered,
  returning,
  returned,
  refusedAtPickup,
  cancelled,
  failed,
  @JsonValue('__unknown__')
  unknown;

  bool get isFinal =>
      this == delivered ||
      this == returned ||
      this == refusedAtPickup ||
      this == cancelled ||
      this == failed;

  /// Before the courier has the parcel: the pickup code is still needed.
  bool get isBeforePickup =>
      this == pendingPayment ||
      this == searchingCourier ||
      this == courierAssigned ||
      this == courierAtPickup;

  /// The API's cancel rule (`POST /parcels/{id}/cancel`): before pickup.
  bool get cancellableByRule => isBeforePickup;

  /// A courier is on the parcel (assigned, carrying it or bringing it back).
  bool get hasCourier =>
      this == courierAssigned ||
      this == courierAtPickup ||
      this == pickedUp ||
      this == onTheWay ||
      this == atDropoff ||
      this == returning;
}

/// Why the courier refused the parcel at the pickup point.
enum RefusalReason {
  @JsonValue('PROHIBITED')
  prohibited,
  @JsonValue('TOO_LARGE')
  tooLarge,
  @JsonValue('NOT_AS_DESCRIBED')
  notAsDescribed,
  @JsonValue('SENDER_ABSENT')
  senderAbsent,
  @JsonValue('__unknown__')
  unknown,
}

/// `GET /parcels/config`: what the sender needs before sending.
@freezed
abstract class ParcelConfig with _$ParcelConfig {
  const ParcelConfig._();

  const factory ParcelConfig({
    /// Off: hide every way into AdamaGo Send.
    required bool enabled,

    /// Kept for the courier when the sender cancels after a courier is
    /// assigned, or the courier refuses the parcel at pickup.
    @Default(0) int cancellationFeeSantim,
    @Default(0) int maxDeclaredValueSantim,

    /// Minutes the courier waits for free at a stop.
    @Default(0) int freeWaitMin,
    @Default(<String, ParcelSizeConfig>{}) Map<String, ParcelSizeConfig> sizes,
  }) = _ParcelConfig;

  factory ParcelConfig.fromJson(Map<String, Object?> json) =>
      _$ParcelConfigFromJson(json);

  Money get cancellationFee => Money(cancellationFeeSantim);
  Money get maxDeclaredValue => Money(maxDeclaredValueSantim);

  /// The starting price of [size], if the API gives it.
  Money? baseFee(ParcelSize size) {
    final santim = sizes[size.name]?.baseFeeSantim;
    return santim == null ? null : Money(santim);
  }
}

@freezed
abstract class ParcelSizeConfig with _$ParcelSizeConfig {
  const factory ParcelSizeConfig({required int baseFeeSantim}) =
      _ParcelSizeConfig;

  factory ParcelSizeConfig.fromJson(Map<String, Object?> json) =>
      _$ParcelSizeConfigFromJson(json);
}

/// `ParcelQuoteOut` of `POST /parcels/quote`: valid until [expiresAt].
@freezed
abstract class ParcelQuote with _$ParcelQuote {
  const ParcelQuote._();

  const factory ParcelQuote({
    required String quoteId,
    required DateTime expiresAt,
    @JsonKey(unknownEnumValue: ParcelSize.unknown) required ParcelSize size,
    required int distanceM,
    required int baseFeeSantim,
    required int distanceFeeSantim,
    required int totalSantim,
    required int settingsVersion,
    @JsonKey(unknownEnumValue: VehicleType.unknown)
    @Default(<VehicleType>[])
    List<VehicleType> eligibleVehicleTypes,
  }) = _ParcelQuote;

  factory ParcelQuote.fromJson(Map<String, Object?> json) =>
      _$ParcelQuoteFromJson(json);

  Money get baseFee => Money(baseFeeSantim);
  Money get distanceFee => Money(distanceFeeSantim);
  Money get total => Money(totalSantim);
}

/// `ParcelSummaryOut`: one row of `GET /parcels`.
@freezed
abstract class ParcelSummary with _$ParcelSummary {
  const ParcelSummary._();

  const factory ParcelSummary({
    required String id,
    required String shortCode,
    @JsonKey(unknownEnumValue: ParcelStatus.unknown)
    required ParcelStatus status,
    @JsonKey(unknownEnumValue: ParcelSize.unknown) required ParcelSize size,
    required String pickupAddressText,
    required String dropoffAddressText,
    required String recipientName,
    required int totalSantim,
    required DateTime createdAt,
  }) = _ParcelSummary;

  factory ParcelSummary.fromJson(Map<String, Object?> json) =>
      _$ParcelSummaryFromJson(json);

  Money get total => Money(totalSantim);
}

/// `ParcelLocationOut` / `ParcelDropoffOut`: the pickup point (who hands the
/// parcel over) or the drop-off (with the recipient).
@freezed
abstract class ParcelLocation with _$ParcelLocation {
  const ParcelLocation._();

  const factory ParcelLocation({
    required double latitude,
    required double longitude,
    required String addressText,
    String? landmark,
    String? instructions,
    required String contactName,
    required String contactPhone,

    /// Drop-off only.
    String? recipientName,
    String? recipientPhone,
  }) = _ParcelLocation;

  factory ParcelLocation.fromJson(Map<String, Object?> json) =>
      _$ParcelLocationFromJson(json);

  GeoPoint get point => GeoPoint(latitude, longitude);
}

/// `ParcelStatusChangeOut`.
@freezed
abstract class ParcelStatusChange with _$ParcelStatusChange {
  const factory ParcelStatusChange({
    @JsonKey(unknownEnumValue: ParcelStatus.unknown) ParcelStatus? fromStatus,
    @JsonKey(unknownEnumValue: ParcelStatus.unknown)
    required ParcelStatus toStatus,
    @JsonKey(unknownEnumValue: ActorRole.unknown) required ActorRole actorRole,
    String? reason,
    required DateTime createdAt,
  }) = _ParcelStatusChange;

  factory ParcelStatusChange.fromJson(Map<String, Object?> json) =>
      _$ParcelStatusChangeFromJson(json);
}

/// `ParcelDetailOut`: `GET /parcels/{id}`, the source of truth.
@freezed
abstract class ParcelDetail with _$ParcelDetail {
  const ParcelDetail._();

  const factory ParcelDetail({
    required String id,
    required String shortCode,
    @JsonKey(unknownEnumValue: ParcelStatus.unknown)
    required ParcelStatus status,
    @JsonKey(unknownEnumValue: ParcelSize.unknown) required ParcelSize size,
    required ParcelLocation pickup,
    required ParcelLocation dropoff,
    required String description,
    required int declaredValueSantim,
    @Default(<String>[]) List<String> photoKeys,
    required int distanceM,
    required int baseFeeSantim,
    required int distanceFeeSantim,
    required int totalSantim,
    String? cancelReason,
    required DateTime createdAt,
    required DateTime updatedAt,

    /// Read out to the courier at pickup; set from payment until pickup.
    String? pickupCode,

    /// While the parcel comes back: read out to take it back.
    String? returnCode,

    /// Test servers only: the recipient's code, since no SMS is sent there.
    String? testDeliveryCode,

    /// The fee kept for the courier after a late cancel or a refusal.
    int? cancellationFeeSantim,
    @JsonKey(unknownEnumValue: RefusalReason.unknown)
    RefusalReason? refusalReason,

    /// Status changes, oldest first.
    @Default(<ParcelStatusChange>[]) List<ParcelStatusChange> history,

    /// Null until a courier is assigned.
    OrderCourier? courier,

    /// The recipient's tracking link (no sign-in), to share.
    String? trackingUrl,

    /// When the courier arrived at the current stop and started waiting.
    DateTime? waitingSince,

    /// The photo the courier took at pickup.
    String? pickupPhotoUrl,

    /// Viewable URLs of the sender's own photos ([photoKeys]).
    @Default(<String>[]) List<String> photoUrls,

    /// Whether `POST /parcels/{id}/cancel` is allowed now.
    bool? cancellable,

    /// What cancelling now would cost (kept for the courier).
    int? cancelFeeSantim,

    /// What the sender gets back after a cancel, refusal or failure.
    int? refundSantim,
  }) = _ParcelDetail;

  factory ParcelDetail.fromJson(Map<String, Object?> json) =>
      _$ParcelDetailFromJson(json);

  Money get baseFee => Money(baseFeeSantim);
  Money get distanceFee => Money(distanceFeeSantim);
  Money get total => Money(totalSantim);
  Money get declaredValue => Money(declaredValueSantim);

  /// The API's answer when it gives one, else its rule (before pickup).
  bool get canCancel => cancellable ?? status.cancellableByRule;

  /// The fee for cancelling now, if the API says it.
  Money? get cancelFee =>
      cancelFeeSantim == null ? null : Money(cancelFeeSantim!);

  /// Whether the sender paid: the parcel went past `pending_payment`.
  bool get wasPaid => history.any(
    (c) =>
        c.toStatus != ParcelStatus.pendingPayment &&
        c.toStatus != ParcelStatus.cancelled,
  );

  /// The refund for a final parcel: the API's amount, else worked out from
  /// the price minus the fee kept for the courier (nothing if unpaid).
  Money? get refund {
    final given = refundSantim;
    if (given != null) {
      return Money(given);
    }
    if (!wasPaid) {
      return null;
    }
    return switch (status) {
      ParcelStatus.failed => total,
      ParcelStatus.cancelled || ParcelStatus.refusedAtPickup => Money(
        totalSantim - (cancellationFeeSantim ?? 0),
      ),
      _ => null,
    };
  }

  /// When the courier picked the parcel up, from its history.
  DateTime? get pickedUpAt {
    for (final change in history) {
      if (change.toStatus == ParcelStatus.pickedUp) {
        return change.createdAt;
      }
    }
    return null;
  }
}

/// The pickup part of `POST /parcels`.
@immutable
class ParcelPickupIn {
  const ParcelPickupIn({
    required this.addressText,
    required this.contactName,
    required this.contactPhone,
    this.landmark,
    this.instructions,
  });

  final String addressText;
  final String? landmark;
  final String? instructions;
  final String contactName;
  final String contactPhone;

  Map<String, Object?> toJson() => {
    'address_text': addressText,
    'landmark': ?landmark,
    'instructions': ?instructions,
    'contact_name': contactName,
    'contact_phone': contactPhone,
  };
}

/// The drop-off part of `POST /parcels`.
@immutable
class ParcelDropoffIn {
  const ParcelDropoffIn({
    required this.addressText,
    required this.recipientName,
    required this.recipientPhone,
    this.landmark,
    this.instructions,
  });

  final String addressText;
  final String? landmark;
  final String? instructions;
  final String recipientName;
  final String recipientPhone;

  Map<String, Object?> toJson() => {
    'address_text': addressText,
    'landmark': ?landmark,
    'instructions': ?instructions,
    'recipient_name': recipientName,
    'recipient_phone': recipientPhone,
  };
}
