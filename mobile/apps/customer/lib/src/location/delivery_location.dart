import 'dart:convert';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Where the delivery location came from.
enum LocationSource {
  /// The phone's GPS.
  device,

  /// A pin the customer placed on the map.
  map,

  /// One of the customer's saved addresses.
  saved,
}

/// The point the customer browses from and orders to.
@immutable
class DeliveryLocation {
  const DeliveryLocation({
    required this.point,
    required this.source,
    this.addressId,
    this.addressLabel,
    this.addressText,
  });

  factory DeliveryLocation.fromAddress(Address address) => DeliveryLocation(
    point: GeoPoint(address.latitude, address.longitude),
    source: LocationSource.saved,
    addressId: address.id,
    addressLabel: address.label,
    addressText: address.addressText,
  );

  final GeoPoint point;
  final LocationSource source;

  /// Set for [LocationSource.saved].
  final String? addressId;
  final AddressLabel? addressLabel;

  /// A saved address' text, or the place a map pin was searched by.
  final String? addressText;

  Map<String, Object?> toJson() => {
    'lat': point.latitude,
    'lng': point.longitude,
    'source': source.name,
    'address_id': addressId,
    'address_label': addressLabel?.name,
    'address_text': addressText,
  };

  /// Null when [json] is not a stored location (e.g. an older format).
  static DeliveryLocation? tryParse(Object? json) {
    if (json is! Map<String, Object?>) {
      return null;
    }
    final lat = json['lat'];
    final lng = json['lng'];
    final source = LocationSource.values.asNameMap()[json['source']];
    if (lat is! num || lng is! num || source == null) {
      return null;
    }
    final label = json['address_label'];
    final id = json['address_id'];
    final text = json['address_text'];
    return DeliveryLocation(
      point: GeoPoint(lat.toDouble(), lng.toDouble()),
      source: source,
      addressId: id is String ? id : null,
      addressLabel: label is String
          ? AddressLabel.values.asNameMap()[label]
          : null,
      addressText: text is String ? text : null,
    );
  }

  @override
  bool operator ==(Object other) =>
      other is DeliveryLocation &&
      other.point == point &&
      other.source == source &&
      other.addressId == addressId &&
      other.addressLabel == addressLabel &&
      other.addressText == addressText;

  @override
  int get hashCode =>
      Object.hash(point, source, addressId, addressLabel, addressText);
}

/// The chosen delivery location, saved on the device. Null until the
/// customer picks one (the router then shows the location step). Cleared on
/// sign-out: a saved address belongs to the account.
final deliveryLocationProvider =
    NotifierProvider<DeliveryLocationController, DeliveryLocation?>(
      DeliveryLocationController.new,
    );

class DeliveryLocationController extends Notifier<DeliveryLocation?> {
  static const _key = 'customer.delivery_location';

  @override
  DeliveryLocation? build() {
    ref.listen(sessionProvider, (previous, next) {
      if (previous is SignedIn && next is SignedOut) {
        clear();
      }
    });
    final raw = ref.read(sharedPreferencesProvider).getString(_key);
    if (raw == null) {
      return null;
    }
    try {
      return DeliveryLocation.tryParse(jsonDecode(raw));
    } on FormatException {
      return null;
    }
  }

  void set(DeliveryLocation location) {
    state = location;
    ref
        .read(sharedPreferencesProvider)
        .setString(_key, jsonEncode(location.toJson()))
        .ignore();
  }

  void clear() {
    state = null;
    ref.read(sharedPreferencesProvider).remove(_key).ignore();
  }
}
