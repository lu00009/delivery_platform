import 'package:flutter/foundation.dart';

import '../models/merchant.dart';

/// Africa/Addis_Ababa is UTC+3 all year (no daylight saving time). Opening
/// hours are wall-clock times there.
const Duration addisAbabaOffset = Duration(hours: 3);

/// When a closed merchant opens next.
@immutable
class NextOpening {
  const NextOpening({
    required this.daysAhead,
    required this.weekday,
    required this.hour,
    required this.minute,
  });

  /// 0 = later today, 1 = tomorrow, up to 7 (the same weekday next week).
  final int daysAhead;

  /// 0 = Monday … 6 = Sunday, as in [OpeningHours.weekday].
  final int weekday;
  final int hour;
  final int minute;

  @override
  bool operator ==(Object other) =>
      other is NextOpening &&
      other.daysAhead == daysAhead &&
      other.weekday == weekday &&
      other.hour == hour &&
      other.minute == minute;

  @override
  int get hashCode => Object.hash(daysAhead, weekday, hour, minute);

  @override
  String toString() => 'NextOpening(+$daysAhead d, $weekday, $hour:$minute)';
}

/// The next opening time after [now] by [hours], or null when no day has
/// hours. Meant for a merchant that is closed now: a merchant switched off
/// by hand during its hours opens, by this, at the next day's opening.
NextOpening? nextOpening(List<OpeningHours> hours, DateTime now) {
  final local = now.toUtc().add(addisAbabaOffset);
  final today = local.weekday - 1;
  final nowMinutes = local.hour * 60 + local.minute;
  for (var d = 0; d <= 7; d++) {
    final weekday = (today + d) % 7;
    final opens = _opensAt(hours, weekday);
    if (opens == null || (d == 0 && opens <= nowMinutes)) {
      continue;
    }
    return NextOpening(
      daysAhead: d,
      weekday: weekday,
      hour: opens ~/ 60,
      minute: opens % 60,
    );
  }
  return null;
}

/// Today's row in Addis Ababa, or null when today has no hours set.
OpeningHours? hoursToday(List<OpeningHours> hours, DateTime now) {
  final weekday = now.toUtc().add(addisAbabaOffset).weekday - 1;
  for (final h in hours) {
    if (h.weekday == weekday) {
      return h;
    }
  }
  return null;
}

/// `HH:MM[:SS]` as (hour, minute), or null.
(int, int)? parseWallTime(String? value) {
  if (value == null) {
    return null;
  }
  final parts = value.split(':');
  if (parts.length < 2) {
    return null;
  }
  final h = int.tryParse(parts[0]);
  final m = int.tryParse(parts[1]);
  if (h == null || m == null || h < 0 || h > 23 || m < 0 || m > 59) {
    return null;
  }
  return (h, m);
}

int? _opensAt(List<OpeningHours> hours, int weekday) {
  for (final h in hours) {
    if (h.weekday == weekday && !h.closed) {
      final t = parseWallTime(h.opensAt);
      return t == null ? null : t.$1 * 60 + t.$2;
    }
  }
  return null;
}
