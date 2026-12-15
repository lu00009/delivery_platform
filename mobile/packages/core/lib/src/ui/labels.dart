import 'package:flutter/material.dart';

import '../catalog/opening_hours.dart';
import '../l10n/gen/core_localizations.dart';
import '../l10n/localization.dart';
import '../models/enums.dart';
import '../models/merchant.dart';

/// "Food", "Groceries", "Pharmacy".
String categoryLabel(CoreLocalizations l, MerchantCategory category) =>
    switch (category) {
      MerchantCategory.food => l.categoryFood,
      MerchantCategory.groceryShop => l.categoryGroceries,
      MerchantCategory.pharmacy => l.categoryPharmacy,
      MerchantCategory.unknown => l.categoryFood,
    };

/// "Home", "Work", "Other".
String addressLabel(CoreLocalizations l, AddressLabel label) => switch (label) {
  AddressLabel.home => l.addressLabelHome,
  AddressLabel.work => l.addressLabelWork,
  AddressLabel.other || AddressLabel.unknown => l.addressLabelOther,
};

/// Weekday name; [weekday] 0 = Monday, as in [OpeningHours].
String weekdayName(CoreLocalizations l, int weekday) => switch (weekday % 7) {
  0 => l.weekdayMonday,
  1 => l.weekdayTuesday,
  2 => l.weekdayWednesday,
  3 => l.weekdayThursday,
  4 => l.weekdayFriday,
  5 => l.weekdaySaturday,
  _ => l.weekdaySunday,
};

/// A wall-clock time (`HH:MM[:SS]` from the API) in the locale's format.
String formatWallTime(BuildContext context, int hour, int minute) =>
    MaterialLocalizations.of(context).formatTimeOfDay(
      TimeOfDay(hour: hour, minute: minute),
      alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
    );

/// "Opens today at 17:00", "Opens tomorrow at 08:00", "Opens Monday at 08:00".
String nextOpeningText(BuildContext context, NextOpening next) {
  final l = context.l10n;
  final time = formatWallTime(context, next.hour, next.minute);
  return switch (next.daysAhead) {
    0 => l.merchantOpensToday(time),
    1 => l.merchantOpensTomorrow(time),
    _ => l.merchantOpensOn(weekdayName(l, next.weekday), time),
  };
}

/// "08:00 – 22:00", "Closed", or "Hours not set" for [hours] (null: no row).
String hoursText(BuildContext context, OpeningHours? hours) {
  final l = context.l10n;
  if (hours == null) {
    return l.merchantHoursNotSet;
  }
  final opens = parseWallTime(hours.opensAt);
  final closes = parseWallTime(hours.closesAt);
  if (hours.closed || opens == null || closes == null) {
    return l.merchantHoursClosedDay;
  }
  return l.merchantHoursRange(
    formatWallTime(context, opens.$1, opens.$2),
    formatWallTime(context, closes.$1, closes.$2),
  );
}
