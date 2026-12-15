import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

OpeningHours open(int weekday, String opens, String closes) => OpeningHours(
  weekday: weekday,
  closed: false,
  opensAt: opens,
  closesAt: closes,
);

OpeningHours closed(int weekday) =>
    OpeningHours(weekday: weekday, closed: true, opensAt: null, closesAt: null);

/// [hour]:[minute] in Addis Ababa (UTC+3) on Monday 14 December 2026.
DateTime addis(int hour, [int minute = 0, int day = 14]) =>
    DateTime.utc(2026, 12, day, hour, minute).subtract(addisAbabaOffset);

void main() {
  final everyDay = [
    for (var d = 0; d < 7; d++) open(d, '08:00:00', '22:00:00'),
  ];

  test('before opening: opens later today', () {
    expect(
      nextOpening(everyDay, addis(6, 30)),
      const NextOpening(daysAhead: 0, weekday: 0, hour: 8, minute: 0),
    );
  });

  test('after closing: opens tomorrow', () {
    expect(
      nextOpening(everyDay, addis(23)),
      const NextOpening(daysAhead: 1, weekday: 1, hour: 8, minute: 0),
    );
  });

  test('uses Addis Ababa time, not UTC', () {
    // 21:30 UTC on Monday is 00:30 on Tuesday in Addis Ababa.
    final now = DateTime.utc(2026, 12, 14, 21, 30);
    expect(nextOpening(everyDay, now)!.weekday, 1);
    expect(nextOpening(everyDay, now)!.daysAhead, 0);
  });

  test('skips closed days and days without hours', () {
    final hours = [closed(1), open(3, '09:30:00', '18:00:00')];
    expect(
      nextOpening(hours, addis(12)),
      const NextOpening(daysAhead: 3, weekday: 3, hour: 9, minute: 30),
    );
  });

  test('only today has hours and they are past: same day next week', () {
    expect(
      nextOpening([open(0, '08:00:00', '10:00:00')], addis(12)),
      const NextOpening(daysAhead: 7, weekday: 0, hour: 8, minute: 0),
    );
  });

  test('no hours at all: null', () {
    expect(nextOpening(const [], addis(12)), isNull);
    expect(
      nextOpening([for (var d = 0; d < 7; d++) closed(d)], addis(12)),
      isNull,
    );
  });

  test('hoursToday picks the Addis Ababa weekday', () {
    expect(hoursToday(everyDay, addis(12))!.weekday, 0);
    expect(hoursToday(const [], addis(12)), isNull);
  });

  test('parseWallTime', () {
    expect(parseWallTime('08:05:00'), (8, 5));
    expect(parseWallTime('23:59'), (23, 59));
    expect(parseWallTime('24:00'), isNull);
    expect(parseWallTime('x'), isNull);
    expect(parseWallTime(null), isNull);
  });
}
