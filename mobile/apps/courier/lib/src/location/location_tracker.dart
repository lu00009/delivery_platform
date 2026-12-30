import 'dart:async';
import 'dart:math' as math;

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';

/// One GPS fix from the device.
@immutable
class Fix {
  const Fix({
    required this.latitude,
    required this.longitude,
    required this.accuracyM,
    required this.recordedAt,
  });

  final double latitude;
  final double longitude;
  final double accuracyM;

  /// When the phone took the fix (UTC).
  final DateTime recordedAt;

  /// Great-circle distance in metres.
  double distanceTo(Fix other) {
    const earthRadiusM = 6371000.0;
    double rad(double deg) => deg * math.pi / 180;
    final dLat = rad(other.latitude - latitude);
    final dLng = rad(other.longitude - longitude);
    final a =
        math.pow(math.sin(dLat / 2), 2) +
        math.cos(rad(latitude)) *
            math.cos(rad(other.latitude)) *
            math.pow(math.sin(dLng / 2), 2);
    return 2 * earthRadiusM * math.asin(math.min(1, math.sqrt(a)));
  }

  @override
  String toString() => 'Fix(${recordedAt.toIso8601String()}, ±$accuracyM m)';
}

/// How hard the GPS works.
enum TrackingMode {
  /// Online, no order: balanced accuracy (Wi-Fi and cell) and a 30 m
  /// distance filter, to save battery.
  idle,

  /// On a delivery: high accuracy (GPS), so the customer's map is right.
  delivering,
}

/// Text of the persistent notification Android shows while tracking.
@immutable
class TrackingNotice {
  const TrackingNotice({required this.title, required this.body});

  final String title;
  final String body;
}

/// Why the device could not give a fix.
enum FixProblem { permissionDenied, serviceDisabled, noFix }

/// The device's location, behind an interface so tests use a fake.
abstract interface class FixSource {
  /// Fixes until the subscription is cancelled. On Android this runs in a
  /// foreground service with [notice] as its notification. Errors on the
  /// stream are [FixProblem]s.
  Stream<Fix> watch(TrackingMode mode, TrackingNotice notice);

  /// One fresh fix for the heartbeat, or null if none came in time.
  Future<Fix?> current(TrackingMode mode);
}

/// Why the tracker could not keep the server up to date. Cleared by the next
/// accepted point.
enum TrackingProblem {
  /// No network: the newest point waits and is sent when it returns.
  noConnection,

  /// Location permission was taken away while online.
  permissionDenied,

  /// Location (GPS) was switched off.
  serviceDisabled,

  /// No fix, or only fixes too old or too inaccurate for the server.
  noFix,

  /// The server answered with an unexpected error.
  serverError,
}

/// What the tracker knows, for the home screen.
@immutable
class TrackerSnapshot {
  const TrackerSnapshot({
    this.running = false,
    this.mode = TrackingMode.idle,
    this.startedAt,
    this.lastAcceptedFixAt,
    this.problem,
  });

  final bool running;
  final TrackingMode mode;
  final DateTime? startedAt;

  /// `recorded_at` of the newest point the server accepted. The server
  /// offers orders only while this is under 2 minutes old.
  final DateTime? lastAcceptedFixAt;
  final TrackingProblem? problem;

  /// Online but the server has had no fresh point for [LocationTracker.staleAfter]:
  /// no new offers reach the courier.
  bool isStale(DateTime now) {
    if (!running) {
      return false;
    }
    final since = lastAcceptedFixAt ?? startedAt;
    return since != null && now.difference(since) > LocationTracker.staleAfter;
  }

  TrackerSnapshot copyWith({
    bool? running,
    TrackingMode? mode,
    DateTime? startedAt,
    DateTime? lastAcceptedFixAt,
    TrackingProblem? problem,
    bool clearProblem = false,
  }) => TrackerSnapshot(
    running: running ?? this.running,
    mode: mode ?? this.mode,
    startedAt: startedAt ?? this.startedAt,
    lastAcceptedFixAt: lastAcceptedFixAt ?? this.lastAcceptedFixAt,
    problem: clearProblem ? null : (problem ?? this.problem),
  );
}

/// Sends `POST /courier/location`.
typedef SendFix = Future<LocationReceipt> Function(Fix fix);

/// Sends the courier's location while online.
///
/// - A point goes out when 10 s have passed since the last one or the courier
///   moved 30 m from it, whichever comes first. The OS filters work as "and",
///   so the rule is applied here: the stream supplies fixes and a 10 s
///   [tick] sends the newest one, or asks for a fresh fix when the distance
///   filter has kept the stream quiet.
/// - Never more than one point every 3 s (the server's rate limit).
/// - Without network only the newest point is kept; it is sent when the
///   network returns. A point older than [staleAfter] is dropped: the server
///   would not count it as fresh anyway.
/// - 409 `INVALID_COURIER_STATUS` (e.g. suspended) and 404
///   `COURIER_NOT_FOUND` stop tracking and call [onForcedOffline].
class LocationTracker {
  LocationTracker({
    required this._source,
    required this._send,
    required this._onForcedOffline,
    this._now = DateTime.now,
    this._networkUp = _alwaysUp,
  });

  static bool _alwaysUp() => true;

  /// Send at least this often while there are fixes.
  static const interval = Duration(seconds: 10);

  /// Or when moved this far from the last point sent.
  static const distanceM = 30.0;

  /// The server accepts one point every 3 s per courier.
  static const minGap = Duration(seconds: 3);

  /// The server stops offering orders after 2 minutes without a point;
  /// points older than this are not worth sending.
  static const staleAfter = Duration(minutes: 2);

  final FixSource _source;
  final SendFix _send;
  final void Function(ServerFailure failure) _onForcedOffline;
  final DateTime Function() _now;
  final bool Function() _networkUp;

  final _changes = StreamController<TrackerSnapshot>.broadcast();
  TrackerSnapshot _snapshot = const TrackerSnapshot();
  TrackingNotice? _notice;
  StreamSubscription<Fix>? _fixes;
  Timer? _ticker;

  Fix? _latest;
  Fix? _lastSent;
  DateTime? _lastSentAt;
  DateTime? _lastAttemptAt;
  bool _sending = false;
  bool _askingForFix = false;

  TrackerSnapshot get snapshot => _snapshot;
  Stream<TrackerSnapshot> get changes => _changes.stream;

  /// Starts tracking (again) in [mode]. Safe to call while running.
  void start(TrackingMode mode, TrackingNotice notice) {
    _notice = notice;
    if (_snapshot.running && _snapshot.mode == mode) {
      return;
    }
    _update(
      _snapshot.copyWith(
        running: true,
        mode: mode,
        startedAt: _snapshot.running ? null : _now(),
      ),
    );
    _listen();
    _ticker ??= Timer.periodic(interval, (_) => unawaited(tick()));
  }

  /// Switches GPS accuracy; restarts the stream if it changed.
  void setMode(TrackingMode mode) {
    final notice = _notice;
    if (_snapshot.running && _snapshot.mode != mode && notice != null) {
      _update(_snapshot.copyWith(mode: mode));
      _listen();
    }
  }

  /// Stops the stream, the ticker and the foreground notification, and
  /// forgets the unsent point.
  Future<void> stop() async {
    _ticker?.cancel();
    _ticker = null;
    final fixes = _fixes;
    _fixes = null;
    _latest = null;
    _lastSent = null;
    _lastSentAt = null;
    _update(const TrackerSnapshot());
    // Not awaited: stopping the platform's location service must not keep
    // the toggle spinning. Nothing is sent once [running] is false.
    unawaited(fixes?.cancel());
  }

  void _listen() {
    unawaited(_fixes?.cancel());
    _fixes = _source
        .watch(_snapshot.mode, _notice!)
        .listen(
          (fix) => unawaited(onFix(fix)),
          onError: (Object e) => _onSourceError(e),
        );
  }

  void _onSourceError(Object error) {
    final problem = switch (error) {
      FixProblem.permissionDenied => TrackingProblem.permissionDenied,
      FixProblem.serviceDisabled => TrackingProblem.serviceDisabled,
      _ => TrackingProblem.noFix,
    };
    _update(_snapshot.copyWith(problem: problem));
  }

  /// A new fix from the stream (or the heartbeat).
  @visibleForTesting
  Future<void> onFix(Fix fix) async {
    if (!_snapshot.running) {
      return;
    }
    final latest = _latest;
    if (latest != null && !fix.recordedAt.isAfter(latest.recordedAt)) {
      return;
    }
    _latest = fix;
    if (_dueFor(fix)) {
      await _flush();
    }
  }

  /// Every [interval]: send what is waiting, or get a fresh fix.
  @visibleForTesting
  Future<void> tick() async {
    if (!_snapshot.running) {
      return;
    }
    final latest = _latest;
    if (latest != null && !identical(latest, _lastSent)) {
      await _flush();
      return;
    }
    final sentAt = _lastSentAt;
    if (sentAt != null && _now().difference(sentAt) < interval) {
      return;
    }
    // The distance filter keeps a still courier's stream quiet: ask once.
    if (_askingForFix) {
      return;
    }
    _askingForFix = true;
    try {
      final fix = await _source.current(_snapshot.mode);
      if (fix != null) {
        await onFix(fix);
      } else if (_snapshot.isStale(_now())) {
        _update(_snapshot.copyWith(problem: TrackingProblem.noFix));
      }
    } on FixProblem catch (p) {
      _onSourceError(p);
    } finally {
      _askingForFix = false;
    }
    _update(_snapshot); // Re-evaluate staleness on screen.
  }

  /// The network came back: send the newest point at once.
  Future<void> onNetworkRestored() => _flush();

  bool _dueFor(Fix fix) {
    final last = _lastSent;
    final sentAt = _lastSentAt;
    if (last == null || sentAt == null) {
      return true;
    }
    return _now().difference(sentAt) >= interval ||
        fix.distanceTo(last) >= distanceM;
  }

  Future<void> _flush() async {
    final fix = _latest;
    if (_sending || fix == null || identical(fix, _lastSent)) {
      return;
    }
    final now = _now();
    if (now.difference(fix.recordedAt) > staleAfter) {
      _latest = null;
      _update(_snapshot.copyWith(problem: TrackingProblem.noFix));
      return;
    }
    if (!_networkUp()) {
      _update(_snapshot.copyWith(problem: TrackingProblem.noConnection));
      return;
    }
    final attempt = _lastAttemptAt;
    if (attempt != null && now.difference(attempt) < minGap) {
      return; // The next tick sends it.
    }
    _sending = true;
    _lastAttemptAt = now;
    try {
      final receipt = await _send(fix);
      if (!_snapshot.running) {
        return;
      }
      _lastSent = fix;
      _lastSentAt = _now();
      if (receipt.accepted) {
        _update(
          _snapshot.copyWith(
            lastAcceptedFixAt: fix.recordedAt,
            clearProblem: true,
          ),
        );
      } else if (receipt.ignoredReason == LocationIgnoredReason.inaccurate) {
        _update(_snapshot.copyWith(problem: TrackingProblem.noFix));
      }
    } on AppFailure catch (f) {
      _onSendFailure(f);
    } finally {
      _sending = false;
    }
    // A newer point came in while sending.
    final newest = _latest;
    if (_snapshot.running &&
        newest != null &&
        !identical(newest, _lastSent) &&
        _dueFor(newest)) {
      await _flush();
    }
  }

  void _onSendFailure(AppFailure failure) {
    switch (failure) {
      case NoConnectionFailure() || TimeoutFailure():
        // Keep the point: sent when the network returns or on the next tick.
        _update(_snapshot.copyWith(problem: TrackingProblem.noConnection));
      case ServerFailure(code: 'RATE_LIMITED'):
        break; // The next tick sends it.
      case final ServerFailure f
          when f.code == 'INVALID_COURIER_STATUS' ||
              f.code == 'COURIER_NOT_FOUND':
        _onForcedOffline(f);
      case SessionExpiredFailure():
        unawaited(stop());
      case CancelledFailure():
        break;
      case ServerFailure() || GoogleSignInFailure() || UnknownFailure():
        // Not worth retrying: a newer point replaces it.
        _lastSent = _latest;
        _lastSentAt = _now();
        _update(_snapshot.copyWith(problem: TrackingProblem.serverError));
    }
  }

  void _update(TrackerSnapshot next) {
    _snapshot = next;
    if (!_changes.isClosed) {
      _changes.add(next);
    }
  }

  Future<void> dispose() async {
    await stop();
    await _changes.close();
  }
}
