import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../l10n/gen/courier_localizations.dart';

export '../../l10n/gen/courier_localizations.dart';

/// The courier-only strings (`lib/l10n/courier_*.arb`) in the app's
/// language. Read with `ref.watch`, so no localizations delegate is needed
/// (core's [AdamaGoApp] fixes the delegates).
final courierStringsProvider = Provider<CourierLocalizations>(
  (ref) => lookupCourierLocalizations(
    localeOf(ref.watch(effectiveLanguageProvider)),
  ),
);

/// Metres as kilometres with one decimal (`1.4`), for [CourierLocalizations.distanceKm].
String kmText(int metres) => (metres / 1000).toStringAsFixed(1);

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

/// A calendar day sent as midnight UTC (`period_start`, earnings days).
String formatDay(BuildContext context, DateTime day) =>
    MaterialLocalizations.of(context).formatMediumDate(day);

/// [money] in the app's language.
String moneyText(WidgetRef ref, Money money) =>
    money.format(languageCode: ref.watch(effectiveLanguageProvider).name);

/// An amount at the end of a list row, as clear as the row's title.
class AmountText extends StatelessWidget {
  const AmountText(this.amount, {super.key});

  final String amount;

  @override
  Widget build(BuildContext context) => Text(
    amount,
    style: AdamaGoText.tabular(
      Theme.of(context).textTheme.titleMedium ?? AdamaGoText.title,
    ),
  );
}
