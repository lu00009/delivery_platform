import 'package:core/core.dart';
import 'package:courier/src/location/location_tracker.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/part1_fakes.dart';

const notice = TrackingNotice(title: 'Online', body: 'Sharing location');

/// About 11 m per 0.0001 degree of latitude.
Fix fixAt(DateTime at, {double north = 0, double accuracy = 10}) => Fix(
  latitude: 8.5414 + north * 0.0001 / 11,
  longitude: 39.2689,
  accuracyM: accuracy,
  recordedAt: at,
);

void main() {
  late DateTime now;
  late FakeFixSource source;
  late List<Fix> sent;
  late List<ServerFailure> forced;
  late bool networkUp;
  late Future<LocationReceipt> Function(Fix) send;
  late LocationTracker tracker;

  final t0 = DateTime.utc(2026, 12, 15, 9);

  setUp(() {
    now = t0;
    source = FakeFixSource();
    sent = [];
    forced = [];
    networkUp = true;
    send = (fix) async {
      sent.add(fix);
      return LocationReceipt(
        accepted: true,
        ignoredReason: null,
        lastLocationAt: fix.recordedAt,
      );
    };
    tracker = LocationTracker(
      source: source,
      send: (fix) => send(fix),
      onForcedOffline: forced.add,
      now: () => now,
      networkUp: () => networkUp,
    )..start(TrackingMode.idle, notice);
  });

  tearDown(() => tracker.dispose());

  test('sends the first fix at once and records it as accepted', () async {
    await tracker.onFix(fixAt(t0));
    expect(sent, hasLength(1));
    expect(tracker.snapshot.lastAcceptedFixAt, t0);
    expect(tracker.snapshot.problem, isNull);
  });

  test('waits 10 s while the courier stays within 30 m', () async {
    await tracker.onFix(fixAt(t0));
    now = t0.add(const Duration(seconds: 5));
    await tracker.onFix(fixAt(now, north: 20));
    expect(sent, hasLength(1), reason: '20 m in 5 s: not yet');

    now = t0.add(const Duration(seconds: 10));
    await tracker.tick();
    expect(sent, hasLength(2), reason: 'the 10 s tick sends the newest fix');
  });

  test('sends before 10 s once the courier moved 30 m', () async {
    await tracker.onFix(fixAt(t0));
    now = t0.add(const Duration(seconds: 4));
    await tracker.onFix(fixAt(now, north: 35));
    expect(sent, hasLength(2));
  });

  test('never sends twice within 3 s (server rate limit)', () async {
    await tracker.onFix(fixAt(t0));
    now = t0.add(const Duration(seconds: 1));
    await tracker.onFix(fixAt(now, north: 100));
    expect(sent, hasLength(1));
    now = t0.add(const Duration(seconds: 3));
    await tracker.tick();
    expect(sent, hasLength(2));
  });

  test('asks for a fresh fix when the distance filter keeps the stream '
      'quiet', () async {
    await tracker.onFix(fixAt(t0));
    now = t0.add(const Duration(seconds: 10));
    source.nextCurrent = fixAt(now);
    await tracker.tick();
    expect(source.currentCalls, 1);
    expect(sent, hasLength(2));
  });

  test('without network keeps only the newest point and sends it when the '
      'network returns', () async {
    networkUp = false;
    await tracker.onFix(fixAt(t0));
    now = t0.add(const Duration(seconds: 10));
    await tracker.onFix(fixAt(now, north: 50));
    now = t0.add(const Duration(seconds: 20));
    await tracker.onFix(fixAt(now, north: 100));
    expect(sent, isEmpty);
    expect(tracker.snapshot.problem, TrackingProblem.noConnection);

    networkUp = true;
    await tracker.onNetworkRestored();
    expect(sent, hasLength(1));
    expect(sent.single.recordedAt, now, reason: 'only the latest point');
    expect(tracker.snapshot.problem, isNull);
  });

  test('a failed send is kept and sent on the next try', () async {
    send = (_) async => throw const NoConnectionFailure();
    await tracker.onFix(fixAt(t0));
    expect(tracker.snapshot.problem, TrackingProblem.noConnection);

    send = (fix) async {
      sent.add(fix);
      return LocationReceipt(
        accepted: true,
        ignoredReason: null,
        lastLocationAt: fix.recordedAt,
      );
    };
    now = t0.add(const Duration(seconds: 3));
    await tracker.onNetworkRestored();
    expect(sent.single.recordedAt, t0);
  });

  test('drops a point older than 2 minutes instead of sending it', () async {
    networkUp = false;
    await tracker.onFix(fixAt(t0));
    now = t0.add(const Duration(minutes: 3));
    networkUp = true;
    await tracker.onNetworkRestored();
    expect(sent, isEmpty);
    expect(tracker.snapshot.problem, TrackingProblem.noFix);
  });

  test('409 INVALID_COURIER_STATUS reports a forced offline', () async {
    send = (_) async => throw const ServerFailure(
      statusCode: 409,
      code: 'INVALID_COURIER_STATUS',
      details: {'status': 'suspended'},
    );
    await tracker.onFix(fixAt(t0));
    expect(forced.single.details['status'], 'suspended');
  });

  test('is stale after 2 minutes without an accepted point', () async {
    await tracker.onFix(fixAt(t0));
    expect(tracker.snapshot.isStale(t0.add(const Duration(minutes: 1))), false);
    expect(tracker.snapshot.isStale(t0.add(const Duration(minutes: 3))), true);
  });

  test('switching to delivering restarts the stream at high accuracy', () {
    tracker.setMode(TrackingMode.delivering);
    expect(source.watched, [TrackingMode.idle, TrackingMode.delivering]);
    expect(tracker.snapshot.mode, TrackingMode.delivering);
  });

  test('stop forgets the unsent point and ignores later fixes', () async {
    networkUp = false;
    await tracker.onFix(fixAt(t0));
    await tracker.stop();
    networkUp = true;
    await tracker.onNetworkRestored();
    await tracker.onFix(fixAt(t0.add(const Duration(seconds: 30))));
    expect(sent, isEmpty);
    expect(tracker.snapshot.running, false);
  });
}
