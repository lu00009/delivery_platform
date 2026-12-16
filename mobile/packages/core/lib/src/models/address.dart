import 'package:freezed_annotation/freezed_annotation.dart';

import 'enums.dart';

part 'address.freezed.dart';
part 'address.g.dart';

/// `AddressOut`: a saved address of the customer.
@freezed
abstract class Address with _$Address {
  const factory Address({
    required String id,
    @JsonKey(unknownEnumValue: AddressLabel.unknown)
    required AddressLabel label,
    required double latitude,
    required double longitude,
    required String addressText,

    /// "near Adama University main gate". Addresses are landmark-first.
    required String? landmark,

    /// Notes for the courier.
    required String? instructions,
    required bool isDefault,
    required DateTime createdAt,
    required DateTime updatedAt,
  }) = _Address;

  factory Address.fromJson(Map<String, Object?> json) =>
      _$AddressFromJson(json);
}

/// `DeliveryAddressOut`: the address copied onto an order.
@freezed
abstract class DeliveryAddress with _$DeliveryAddress {
  const factory DeliveryAddress({
    required double latitude,
    required double longitude,
    required String addressText,
    required String? landmark,
    required String? instructions,
    required String contactPhone,
  }) = _DeliveryAddress;

  factory DeliveryAddress.fromJson(Map<String, Object?> json) =>
      _$DeliveryAddressFromJson(json);
}
