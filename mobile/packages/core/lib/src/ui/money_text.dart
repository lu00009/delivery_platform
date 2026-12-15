import 'package:flutter/material.dart';

import '../models/money.dart';
import '../theme/adamago_tokens.dart';

/// [money] formatted for the current language ("ETB 1,250.00" / "1,250.00 ብር").
String formatMoney(
  BuildContext context,
  Money money, {
  bool wholeBirr = false,
}) {
  return money.format(
    languageCode: Localizations.localeOf(context).languageCode,
    wholeBirr: wholeBirr,
  );
}

/// An amount with tabular figures, so columns of prices line up.
class MoneyText extends StatelessWidget {
  const MoneyText(this.money, {super.key, this.style, this.wholeBirr = false});

  final Money money;
  final TextStyle? style;
  final bool wholeBirr;

  @override
  Widget build(BuildContext context) {
    final base = style ?? DefaultTextStyle.of(context).style;
    return Text(
      formatMoney(context, money, wholeBirr: wholeBirr),
      style: AdamaGoText.tabular(base),
    );
  }
}
