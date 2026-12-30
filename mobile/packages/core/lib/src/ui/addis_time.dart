import 'package:flutter/material.dart';

import '../catalog/opening_hours.dart';

/// [t] on the Addis Ababa wall clock (UTC+3 all year), whatever the phone's
/// time zone.
DateTime addisWallClock(DateTime t) => t.toUtc().add(addisAbabaOffset);

String formatAddisTime(BuildContext context, DateTime t) {
  final local = addisWallClock(t);
  return MaterialLocalizations.of(context).formatTimeOfDay(
    TimeOfDay(hour: local.hour, minute: local.minute),
    alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
  );
}

String formatAddisDateTime(BuildContext context, DateTime t) {
  final date = MaterialLocalizations.of(context)
      .formatMediumDate(addisWallClock(t));
  return '$date, ${formatAddisTime(context, t)}';
}
