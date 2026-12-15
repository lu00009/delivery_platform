import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:geolocator/geolocator.dart';

/// A point on the map (WGS 84).
@immutable
class GeoPoint {
  const GeoPoint(this.latitude, this.longitude);

  final double latitude;
  final double longitude;

  /// Adama city centre: the map's starting point when there is no fix.
  static const adama = GeoPoint(8.5414, 39.2689);

  @override
  bool operator ==(Object other) =>
      other is GeoPoint &&
      other.latitude == latitude &&
      other.longitude == longitude;

  @override
  int get hashCode => Object.hash(latitude, longitude);

  @override
  String toString() => 'GeoPoint($latitude, $longitude)';
}

/// What the app may do with the device location.
enum LocationAccess {
  /// Allowed (while in use or always).
  granted,

  /// Not decided yet, or refused once: asking again shows the system dialog.
  denied,

  /// Refused for good: only the system settings can change it.
  deniedForever,

  /// Location services (GPS) are switched off on the device.
  serviceDisabled,
}

/// The device location, behind an interface so tests can use a fake.
/// Errors: [LocationUnavailable].
abstract interface class LocationService {
  Future<LocationAccess> checkAccess();

  /// Shows the system dialog when the user can still be asked.
  Future<LocationAccess> requestAccess();

  /// The current position. Gives up after [timeout] (10 s by default).
  Future<GeoPoint> currentPosition({Duration timeout});

  /// Opens the app's settings page (after [LocationAccess.deniedForever]) or
  /// the location settings (after [LocationAccess.serviceDisabled]).
  Future<void> openSettings(LocationAccess access);
}

/// No position: permission missing, GPS off, or no fix before the timeout.
class LocationUnavailable implements Exception {
  const LocationUnavailable(this.access);

  /// Why, when it is a permission or service problem; null for no fix.
  final LocationAccess? access;

  @override
  String toString() => 'LocationUnavailable($access)';
}

/// [LocationService] on `geolocator`.
class GeolocatorLocationService implements LocationService {
  const GeolocatorLocationService();

  @override
  Future<LocationAccess> checkAccess() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      return LocationAccess.serviceDisabled;
    }
    return _map(await Geolocator.checkPermission());
  }

  @override
  Future<LocationAccess> requestAccess() async {
    final current = await checkAccess();
    if (current != LocationAccess.denied) {
      return current;
    }
    return _map(await Geolocator.requestPermission());
  }

  @override
  Future<GeoPoint> currentPosition({
    Duration timeout = const Duration(seconds: 10),
  }) async {
    final access = await checkAccess();
    if (access != LocationAccess.granted) {
      throw LocationUnavailable(access);
    }
    try {
      final p = await Geolocator.getCurrentPosition(
        // Street level is enough to find nearby merchants.
        locationSettings: LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: timeout,
        ),
      );
      return GeoPoint(p.latitude, p.longitude);
    } on TimeoutException {
      final last = await Geolocator.getLastKnownPosition();
      if (last != null) {
        return GeoPoint(last.latitude, last.longitude);
      }
      throw const LocationUnavailable(null);
    } on LocationServiceDisabledException {
      throw const LocationUnavailable(LocationAccess.serviceDisabled);
    } on PermissionDeniedException {
      throw const LocationUnavailable(LocationAccess.denied);
    }
  }

  @override
  Future<void> openSettings(LocationAccess access) async {
    if (access == LocationAccess.serviceDisabled) {
      await Geolocator.openLocationSettings();
    } else {
      await Geolocator.openAppSettings();
    }
  }

  static LocationAccess _map(LocationPermission p) => switch (p) {
    LocationPermission.always ||
    LocationPermission.whileInUse => LocationAccess.granted,
    LocationPermission.deniedForever => LocationAccess.deniedForever,
    LocationPermission.denied ||
    LocationPermission.unableToDetermine => LocationAccess.denied,
  };
}

final locationServiceProvider = Provider<LocationService>(
  (ref) => const GeolocatorLocationService(),
);
