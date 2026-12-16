import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../location/geolocator_fix_source.dart';
import '../location/location_tracker.dart';
import '../location/permissions.dart';
import '../providers.dart';

/// Why the server took the courier offline without them asking.
enum ForcedOfflineReason {
  /// An admin suspended the account.
  suspended,

  /// The account is no longer approved (any other status).
  notApproved,

  /// The server shows the courier offline; it gave no reason.
  server,
}

@immutable
class ShiftState {
  const ShiftState({
    this.busy = false,
    this.error,
    this.forcedOffline,
    this.needsLocationPermission = false,
    this.tracker = const TrackerSnapshot(),
  });

  /// A request to go online or offline is in flight.
  final bool busy;

  /// The last online/offline request's failure, until the next one.
  final AppFailure? error;

  /// Set when the server took the courier offline; cleared on going online.
  final ForcedOfflineReason? forcedOffline;

  /// Online on the server, but the app may not read the location (e.g. the
  /// permission was removed while the app was closed).
  final bool needsLocationPermission;
  final TrackerSnapshot tracker;

  ShiftState copyWith({
    bool? busy,
    AppFailure? error,
    bool clearError = false,
    ForcedOfflineReason? forcedOffline,
    bool clearForcedOffline = false,
    bool? needsLocationPermission,
    TrackerSnapshot? tracker,
  }) => ShiftState(
    busy: busy ?? this.busy,
    error: clearError ? null : (error ?? this.error),
    forcedOffline: clearForcedOffline
        ? null
        : (forcedOffline ?? this.forcedOffline),
    needsLocationPermission:
        needsLocationPermission ?? this.needsLocationPermission,
    tracker: tracker ?? this.tracker,
  );
}

final fixSourceProvider = Provider<FixSource>(
  (ref) => const GeolocatorFixSource(),
);

/// Online/offline and location tracking.
///
/// Whether the courier is online always comes from the server
/// ([courierProfileProvider]); the toggle never shows a state the server has
/// not confirmed. While online, the location goes out through
/// [LocationTracker], and the server state is checked every
/// [statusCheckEvery], on every realtime event and when the app resumes. The
/// server can take the courier offline (suspension): a location call answered
/// 409 `INVALID_COURIER_STATUS`, or a check that finds them offline, stops
/// tracking and sets [ShiftState.forcedOffline].
final shiftProvider = NotifierProvider<ShiftController, ShiftState>(
  ShiftController.new,
);

class ShiftController extends Notifier<ShiftState> {
  static const statusCheckEvery = Duration(seconds: 60);

  late LocationTracker _tracker;
  Timer? _statusTimer;

  @override
  ShiftState build() {
    // Everything restarts with a new session; signing out stops tracking.
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    final tracker = _tracker = LocationTracker(
      source: ref.read(fixSourceProvider),
      send: (fix) => ref
          .read(courierApiProvider)
          .sendLocation(
            latitude: fix.latitude,
            longitude: fix.longitude,
            accuracyM: fix.accuracyM,
            recordedAt: fix.recordedAt,
          ),
      onForcedOffline: _onForcedOffline,
      now: () => ref.read(clockProvider)(),
      networkUp: () => ref.read(isOnlineProvider),
    );
    final changes = tracker.changes.listen((t) {
      state = state.copyWith(tracker: t);
      _statusTimer ??= t.running
          ? Timer.periodic(statusCheckEvery, (_) => unawaited(refresh()))
          : null;
      if (!t.running) {
        _statusTimer?.cancel();
        _statusTimer = null;
      }
    });
    ref.listen(isOnlineProvider, (was, online) {
      if (online && was == false) {
        unawaited(tracker.onNetworkRestored());
      }
    });
    ref.listen(realtimeEventsProvider, (_, next) {
      if (next.hasValue && tracker.snapshot.running) {
        unawaited(_syncDelivery());
      }
    });
    ref.listen(courierProfileProvider, (_, next) {
      final p = next.value;
      if (p != null) {
        // After build: the first call comes before this notifier has a state.
        unawaited(Future.microtask(() => ref.mounted ? _reconcile(p) : null));
      }
    }, fireImmediately: true);
    final removeHook = ref
        .read(sessionProvider.notifier)
        .addBeforeSignOut(_offlineBeforeSignOut);
    ref.onDispose(() {
      removeHook();
      _statusTimer?.cancel();
      _statusTimer = null;
      unawaited(changes.cancel());
      unawaited(tracker.dispose());
    });
    return const ShiftState();
  }

  TrackingNotice _notice() {
    final l = appStrings(ref);
    return TrackingNotice(
      title: l.courierTrackingTitle,
      body: l.courierTrackingBody,
    );
  }

  /// `POST /courier/online`, then starts tracking. Ask for permissions first
  /// (the permission screen).
  Future<void> goOnline() async {
    if (state.busy) {
      return;
    }
    state = state.copyWith(busy: true, clearError: true);
    try {
      final shift = await ref.read(courierApiProvider).goOnline();
      _applyShift(shift);
      state = state.copyWith(
        clearForcedOffline: true,
        needsLocationPermission: false,
      );
      if (shift.isOnline) {
        _tracker.start(_modeFor(shift.activeOrderId), _notice());
      }
    } on AppFailure catch (f) {
      state = state.copyWith(error: f);
      if (f is ServerFailure && f.code == 'INVALID_COURIER_STATUS') {
        await ref.read(courierProfileProvider.notifier).refresh();
      }
    } finally {
      if (ref.mounted) {
        state = state.copyWith(busy: false);
      }
    }
  }

  /// `POST /courier/offline`, then stops tracking. Refused (409
  /// `ACTIVE_DELIVERY_IN_PROGRESS`) during a delivery: tracking goes on.
  Future<void> goOffline() async {
    if (state.busy) {
      return;
    }
    state = state.copyWith(busy: true, clearError: true);
    try {
      final shift = await ref.read(courierApiProvider).goOffline();
      _applyShift(shift);
      await _tracker.stop();
    } on AppFailure catch (f) {
      state = state.copyWith(error: f);
    } finally {
      if (ref.mounted) {
        state = state.copyWith(busy: false);
      }
    }
  }

  /// Reloads the server state: the profile (status, online) and, while
  /// online, the active delivery (tracking accuracy).
  Future<void> refresh() async {
    await ref.read(courierProfileProvider.notifier).refresh();
    if (_tracker.snapshot.running) {
      await _syncDelivery();
    }
  }

  /// Starts tracking if the server shows the courier online but the app is
  /// not tracking (e.g. after the location permission was granted again).
  Future<void> resume() async {
    final p = ref.read(courierProfileProvider).value;
    if (p != null) {
      await _reconcile(p);
    }
  }

  /// Hides the forced-offline notice.
  void dismissForcedOffline() =>
      state = state.copyWith(clearForcedOffline: true);

  void _applyShift(CourierShift shift) {
    ref
        .read(courierProfileProvider.notifier)
        .setOnline(online: shift.isOnline, status: shift.status);
  }

  Future<void> _syncDelivery() async {
    try {
      final orderId = await ref
          .read(courierApiProvider)
          .currentDeliveryOrderId();
      _tracker.setMode(_modeFor(orderId));
    } on AppFailure {
      // Keep the current accuracy until the next check.
    }
  }

  static TrackingMode _modeFor(String? activeOrderId) =>
      activeOrderId == null ? TrackingMode.idle : TrackingMode.delivering;

  /// The profile changed on the server (or was loaded at start-up).
  Future<void> _reconcile(CourierProfile p) async {
    final running = _tracker.snapshot.running;
    final online = p.isOnline && p.status == CourierStatus.approved;
    if (online && !running && !state.busy) {
      // Online on the server after a restart: resume, if allowed.
      final access = await ref
          .read(permissionGatewayProvider)
          .check(PermissionStep.location);
      if (!ref.mounted || _tracker.snapshot.running) {
        return;
      }
      if (!access.ok) {
        state = state.copyWith(needsLocationPermission: true);
        return;
      }
      state = state.copyWith(needsLocationPermission: false);
      _tracker.start(TrackingMode.idle, _notice());
      await _syncDelivery();
    } else if (!online && running && !state.busy) {
      await _stopForced(_reasonFor(p.status));
    } else if (!online) {
      state = state.copyWith(needsLocationPermission: false);
    }
  }

  void _onForcedOffline(ServerFailure f) {
    final status = switch (f.details['status']) {
      final String s => CourierStatus.values.asNameMap()[s],
      _ => null,
    };
    unawaited(_stopForced(_reasonFor(status ?? CourierStatus.unknown)));
    unawaited(ref.read(courierProfileProvider.notifier).refresh());
  }

  static ForcedOfflineReason _reasonFor(CourierStatus status) =>
      switch (status) {
        CourierStatus.suspended => ForcedOfflineReason.suspended,
        CourierStatus.approved => ForcedOfflineReason.server,
        _ => ForcedOfflineReason.notApproved,
      };

  Future<void> _stopForced(ForcedOfflineReason reason) async {
    // The reason first, so the screen says why as soon as tracking stops.
    state = state.copyWith(forcedOffline: reason);
    await _tracker.stop();
  }

  Future<void> _offlineBeforeSignOut() async {
    if (_tracker.snapshot.running) {
      await _tracker.stop();
      try {
        await ref.read(courierApiProvider).goOffline();
      } on AppFailure {
        // Best effort: the server stops offering orders after 2 minutes
        // without a location anyway.
      }
    }
  }
}
