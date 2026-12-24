import 'package:json_annotation/json_annotation.dart';

// API enums. Each has an `unknown` member: a value added on the server later
// parses as `unknown` instead of crashing an older app.

@JsonEnum(fieldRename: FieldRename.snake)
enum UserRole {
  customer,
  merchantOwner,
  merchantStaff,
  courier,
  admin,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum UserStatus {
  active,
  suspended,
  deleted,
  @JsonValue('__unknown__')
  unknown,
}

/// `preferred_language`; also the app's language codes.
@JsonEnum(fieldRename: FieldRename.snake)
enum AppLanguage {
  en,
  am,
  om;

  static AppLanguage? tryParse(String? code) {
    for (final l in values) {
      if (l.name == code) {
        return l;
      }
    }
    return null;
  }
}

@JsonEnum(fieldRename: FieldRename.snake)
enum AddressLabel {
  home,
  work,
  other,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum MerchantCategory {
  food,
  groceryShop,
  pharmacy,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum OrderStatus {
  pendingPayment,
  paymentConfirmed,
  accepted,
  preparing,
  readyForPickup,
  courierAssigned,
  pickedUp,
  onTheWay,
  delivered,
  cancelled,
  rejected,
  failed,
  @JsonValue('__unknown__')
  unknown;

  bool get isFinal =>
      this == delivered ||
      this == cancelled ||
      this == rejected ||
      this == failed;
}

@JsonEnum(fieldRename: FieldRename.snake)
enum DispatchStatus {
  notStarted,
  searching,
  assigned,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum ActorRole {
  customer,
  merchant,
  courier,
  admin,
  system,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.screamingSnake)
enum CartProblemCode {
  productUnavailable,
  priceChanged,
  merchantClosed,
  outOfStock,
  optionInvalid,
  @JsonValue('__UNKNOWN__')
  unknown,
}

/// `payment_method` of `POST /checkout/place`. Digital only: no cash.
@JsonEnum(fieldRename: FieldRename.snake)
enum PaymentMethod {
  telebirr,
  cbeBirr,
  chapa,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum PaymentProviderName {
  chapa,
  telebirr,
  fake,
  @JsonValue('__unknown__')
  unknown,
}

/// `PaymentStatus`. `initiated` and `pending` may still change; `succeeded`
/// is set only after the server verified the payment with the provider.
@JsonEnum(fieldRename: FieldRename.snake)
enum PaymentStatus {
  initiated,
  pending,
  succeeded,
  failed,
  cancelled,
  refunded,
  partiallyRefunded,
  @JsonValue('__unknown__')
  unknown,
}

/// `vehicle_type` of a courier.
@JsonEnum(fieldRename: FieldRename.snake)
enum VehicleType {
  bicycle,
  motorbike,
  car,
  onFoot,

  /// A three-wheeled auto rickshaw.
  bajaj,
  @JsonValue('__unknown__')
  unknown;

  /// Motor vehicles need a plate number, a driving licence, a vehicle
  /// registration and insurance.
  bool get isMotor => this == motorbike || this == car || this == bajaj;
}

/// What a review rates: the order's merchant or its courier.
@JsonEnum(fieldRename: FieldRename.snake)
enum ReviewTarget {
  merchant,
  courier,
  @JsonValue('__unknown__')
  unknown,
}

/// `category` of `POST /complaints`.
@JsonEnum(fieldRename: FieldRename.snake)
enum ComplaintCategory {
  lateDelivery,
  missingOrWrongItems,
  quality,
  payment,
  payout,
  behaviour,
  appProblem,
  other,
  @JsonValue('__unknown__')
  unknown,
}

/// `CourierOut.status`: draft → submitted → approved (or rejected, then
/// submitted again); approved ⇄ suspended.
@JsonEnum(fieldRename: FieldRename.snake)
enum CourierStatus {
  draft,
  submitted,
  approved,
  rejected,
  suspended,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum CourierDocumentType {
  idCard,
  drivingLicense,
  vehicleRegistration,
  photo,

  /// The vehicle's insurance certificate.
  insurance,

  /// A picture of the vehicle itself; every vehicle but on foot.
  vehiclePhoto,
  @JsonValue('__unknown__')
  unknown,
}

@JsonEnum(fieldRename: FieldRename.snake)
enum CourierDocumentStatus {
  pending,
  verified,
  @JsonValue('__unknown__')
  unknown,
}

/// `MerchantStatus`: a merchant takes orders only while `approved`.
@JsonEnum(fieldRename: FieldRename.snake)
enum MerchantStatus {
  draft,
  submitted,
  approved,
  rejected,
  suspended,
  @JsonValue('__unknown__')
  unknown,
}

/// `reason_code` of `POST /merchant/orders/{id}/reject`. [other] needs a
/// note.
@JsonEnum(fieldRename: FieldRename.screamingSnake)
enum RejectReason {
  outOfStock,
  closing,
  tooBusy,
  other,
  @JsonValue('__UNKNOWN__')
  unknown,
}
