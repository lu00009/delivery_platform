import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/delivery_models.dart';
import '../parcels/parcel_api.dart';
import '../parcels/parcel_models.dart';
import '../part2_api.dart';
import '../providers.dart';

/// Today, this week (from Monday) and this month, as Addis Ababa days at
/// midnight UTC.
@immutable
class EarningsPeriods {
  const EarningsPeriods({
    required this.today,
    required this.weekStart,
    required this.monthStart,
  });

  factory EarningsPeriods.at(DateTime now) {
    final today = addisToday(now);
    return EarningsPeriods(
      today: today,
      weekStart: today.subtract(Duration(days: today.weekday - 1)),
      monthStart: DateTime.utc(today.year, today.month),
    );
  }

  final DateTime today;
  final DateTime weekStart;
  final DateTime monthStart;

  /// The first day one request needs to cover all three periods.
  DateTime get from => weekStart.isBefore(monthStart) ? weekStart : monthStart;
}

@immutable
class EarningsSummary {
  const EarningsSummary({required this.periods, required this.range});

  final EarningsPeriods periods;
  final EarningsRange range;

  EarningsTotal get today => range.since(periods.today);
  EarningsTotal get week => range.since(periods.weekStart);
  EarningsTotal get month => range.since(periods.monthStart);
}

/// One `GET /courier/earnings` from the earlier of Monday and the 1st to
/// today, summed per period.
final earningsSummaryProvider = FutureProvider.autoDispose<EarningsSummary>((
  ref,
) async {
  final periods = EarningsPeriods.at(ref.watch(clockProvider)());
  final range = await ref
      .watch(deliveryApiProvider)
      .earnings(periods.from, periods.today);
  return EarningsSummary(periods: periods, range: range);
}, retry: noRetry);

/// `GET /courier/deliveries`, newest first.
final pastDeliveriesProvider =
    NotifierProvider.autoDispose<
      PagedController<PastDelivery>,
      PagedState<PastDelivery>
    >(
      () => PagedController(
        (ref, page) => ref.read(deliveryApiProvider).deliveries(page: page),
      ),
    );

/// `GET /courier/parcel-earnings`: parcel earnings and cancellation fees,
/// newest first.
final parcelEarningsProvider =
    NotifierProvider.autoDispose<
      PagedController<ParcelEarning>,
      PagedState<ParcelEarning>
    >(
      () => PagedController(
        (ref, page) => ref.read(courierParcelApiProvider).earnings(page: page),
      ),
    );
