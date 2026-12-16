import 'dart:async';
import 'dart:io';

import 'package:geolocator/geolocator.dart';

import 'location_tracker.dart';

/// [FixSource] on `geolocator`.
///
/// Android runs the stream in geolocator's foreground service
/// (`foregroundServiceType="location"`), with a persistent notification:
/// Android requires one to keep reading the location while the app is in the
/// background. iOS keeps updates going in the background through the
/// `location` background mode, with the blue status-bar indicator.
class GeolocatorFixSource implements FixSource {
  const GeolocatorFixSource();

  @override
  Stream<Fix> watch(TrackingMode mode, TrackingNotice notice) {
    return Geolocator.getPositionStream(
      locationSettings: _settings(mode, notice),
    ).map(_toFix).handleError((Object e, StackTrace s) {
      throw switch (e) {
        PermissionDeniedException() => FixProblem.permissionDenied,
        LocationServiceDisabledException() => FixProblem.serviceDisabled,
        _ => FixProblem.noFix,
      };
    });
  }

  @override
  Future<Fix?> current(TrackingMode mode) async {
    try {
      final p = await Geolocator.getCurrentPosition(
        locationSettings: LocationSettings(
          accuracy: _accuracy(mode),
          timeLimit: const Duration(seconds: 8),
        ),
      );
      return _toFix(p);
    } on TimeoutException {
      return null;
    } on PermissionDeniedException {
      throw FixProblem.permissionDenied;
    } on LocationServiceDisabledException {
      throw FixProblem.serviceDisabled;
    }
  }

  static Fix _toFix(Position p) => Fix(
    latitude: p.latitude,
    longitude: p.longitude,
    accuracyM: p.accuracy,
    recordedAt: p.timestamp.toUtc(),
  );

  /// Balanced (Wi-Fi and cell, `PRIORITY_BALANCED_POWER_ACCURACY`) without an
  /// order; GPS during a delivery.
  static LocationAccuracy _accuracy(TrackingMode mode) => switch (mode) {
    TrackingMode.idle => LocationAccuracy.medium,
    TrackingMode.delivering => LocationAccuracy.high,
  };

  static LocationSettings _settings(TrackingMode mode, TrackingNotice notice) {
    final accuracy = _accuracy(mode);
    // Without an order the OS wakes the app only after 30 m; the tracker's
    // 10 s heartbeat covers a courier who is standing still.
    final distanceFilter = switch (mode) {
      TrackingMode.idle => LocationTracker.distanceM.toInt(),
      TrackingMode.delivering => 0,
    };
    if (Platform.isAndroid) {
      return AndroidSettings(
        accuracy: accuracy,
        distanceFilter: distanceFilter,
        intervalDuration: switch (mode) {
          TrackingMode.idle => LocationTracker.interval,
          TrackingMode.delivering => const Duration(seconds: 5),
        },
        foregroundNotificationConfig: ForegroundNotificationConfig(
          notificationTitle: notice.title,
          notificationText: notice.body,
          notificationChannelName: notice.title,
          notificationIcon: const AndroidResource(
            name: 'ic_launcher',
            defType: 'mipmap',
          ),
          setOngoing: true,
        ),
      );
    }
    if (Platform.isIOS) {
      return AppleSettings(
        accuracy: accuracy,
        distanceFilter: distanceFilter,
        activityType: ActivityType.otherNavigation,
        pauseLocationUpdatesAutomatically: false,
        allowBackgroundLocationUpdates: true,
        showBackgroundLocationIndicator: true,
      );
    }
    return LocationSettings(accuracy: accuracy, distanceFilter: distanceFilter);
  }
}
