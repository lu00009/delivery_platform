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
