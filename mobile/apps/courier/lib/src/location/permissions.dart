import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:geolocator/geolocator.dart';
import 'package:permission_handler/permission_handler.dart' as ph;

/// The permissions asked before going online, in this order.
enum PermissionStep {
  /// Precise location while the app is open. Required.
  location,

  /// Location in the background ("Allow all the time"). Android only.
  background,

  /// Notifications, so the tracking notification is visible (Android 13+).
  notification,
}

/// The answer for one step.
enum PermissionAnswer {
  granted,

  /// Not asked yet, or refused once: the system dialog can be shown.
  denied,

  /// Refused for good: only the app settings can change it.
  permanentlyDenied,

  /// Location services (GPS) are off on the device.
  serviceDisabled,

  /// The step does not exist on this platform or OS version.
  notApplicable;

  bool get ok => this == granted || this == notApplicable;
}

/// Permission checks and requests, behind an interface so tests use a fake.
abstract interface class PermissionGateway {
  Future<PermissionAnswer> check(PermissionStep step);

  /// Shows the system dialog (or settings page) for [step].
  Future<PermissionAnswer> request(PermissionStep step);

  /// The app's settings, or the location settings for
  /// [PermissionAnswer.serviceDisabled].
  Future<void> openSettings(PermissionAnswer answer);
}

/// Location through `geolocator` on both platforms. Background location and
/// notifications through `permission_handler`, on Android only: iOS keeps
/// updates going with "While using" plus the `location` background mode,
/// and the tracking needs no notification there.
class DevicePermissionGateway implements PermissionGateway {
  const DevicePermissionGateway();

  @override
  Future<PermissionAnswer> check(PermissionStep step) async {
    switch (step) {
      case PermissionStep.location:
        if (!await Geolocator.isLocationServiceEnabled()) {
          return PermissionAnswer.serviceDisabled;
        }
        return _fromGeolocator(await Geolocator.checkPermission());
      case PermissionStep.background:
        if (!Platform.isAndroid) {
          return PermissionAnswer.notApplicable;
        }
        return _fromHandler(await ph.Permission.locationAlways.status);
      case PermissionStep.notification:
        if (!Platform.isAndroid) {
          return PermissionAnswer.notApplicable;
        }
        // Granted on Android 12 and older, where no permission exists.
        return _fromHandler(await ph.Permission.notification.status);
    }
  }

  @override
  Future<PermissionAnswer> request(PermissionStep step) async {
    final current = await check(step);
    if (current != PermissionAnswer.denied) {
      return current;
    }
    switch (step) {
      case PermissionStep.location:
        return _fromGeolocator(await Geolocator.requestPermission());
      case PermissionStep.background:
        // Android 11+ opens the app's location settings page here.
        return _fromHandler(await ph.Permission.locationAlways.request());
      case PermissionStep.notification:
        return _fromHandler(await ph.Permission.notification.request());
    }
  }

  @override
  Future<void> openSettings(PermissionAnswer answer) async {
    if (answer == PermissionAnswer.serviceDisabled) {
      await Geolocator.openLocationSettings();
    } else {
      await Geolocator.openAppSettings();
    }
  }

  static PermissionAnswer _fromGeolocator(LocationPermission p) => switch (p) {
    LocationPermission.always ||
    LocationPermission.whileInUse => PermissionAnswer.granted,
    LocationPermission.deniedForever => PermissionAnswer.permanentlyDenied,
    LocationPermission.denied ||
    LocationPermission.unableToDetermine => PermissionAnswer.denied,
  };

  static PermissionAnswer _fromHandler(ph.PermissionStatus s) => switch (s) {
    ph.PermissionStatus.granted ||
    ph.PermissionStatus.limited ||
    ph.PermissionStatus.provisional => PermissionAnswer.granted,
    ph.PermissionStatus.permanentlyDenied ||
    ph.PermissionStatus.restricted => PermissionAnswer.permanentlyDenied,
    ph.PermissionStatus.denied => PermissionAnswer.denied,
  };
}

final permissionGatewayProvider = Provider<PermissionGateway>(
  (ref) => const DevicePermissionGateway(),
);

/// Optional steps the courier chose "Not now" for in this app session; not
/// asked again until the app restarts.
final skippedPermissionsProvider =
    NotifierProvider<SkippedPermissions, Set<PermissionStep>>(
      SkippedPermissions.new,
    );

class SkippedPermissions extends Notifier<Set<PermissionStep>> {
  @override
  Set<PermissionStep> build() => const {};

  void skip(PermissionStep step) => state = {...state, step};
}

/// The first step still to ask, or null when the courier can go online.
Future<PermissionStep?> nextPermissionStep(
  PermissionGateway gateway,
  Set<PermissionStep> skipped,
) async {
  for (final step in PermissionStep.values) {
    if (skipped.contains(step)) {
      continue;
    }
    if (!(await gateway.check(step)).ok) {
      return step;
    }
  }
  return null;
}
