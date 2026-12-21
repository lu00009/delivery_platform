import 'dart:async';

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

/// A list loaded page by page (`Page[...]` endpoints).
@immutable
class PagedState<T> {
  const PagedState({
    this.first = const AsyncLoading(),
    this.items = const [],
    this.page = 0,
    this.hasNext = true,
    this.loadingMore = false,
    this.moreError,
  });

  /// The first page: loading, its error, or done.
  final AsyncValue<void> first;
  final List<T> items;
  final int page;
  final bool hasNext;
  final bool loadingMore;

  /// A later page failed: the list stays, with a retry at the end.
  final AppFailure? moreError;

  PagedState<T> copyWith({
    AsyncValue<void>? first,
    List<T>? items,
    int? page,
    bool? hasNext,
    bool? loadingMore,
    AppFailure? moreError,
    bool clearMoreError = false,
  }) => PagedState(
    first: first ?? this.first,
    items: items ?? this.items,
    page: page ?? this.page,
    hasNext: hasNext ?? this.hasNext,
    loadingMore: loadingMore ?? this.loadingMore,
    moreError: clearMoreError ? null : (moreError ?? this.moreError),
  );
}

class PagedController<T> extends Notifier<PagedState<T>> {
  PagedController(this._fetch);

  final Future<ListPage<T>> Function(Ref ref, int page) _fetch;

  @override
  PagedState<T> build() {
    unawaited(Future.microtask(reload));
    return PagedState<T>();
  }

  /// Loads the first page again (pull to refresh, retry).
  Future<void> reload() async {
    if (!state.first.hasValue) {
      state = PagedState<T>();
    }
    try {
      final p = await _fetch(ref, 1);
      if (ref.mounted) {
        state = PagedState(
          first: const AsyncData(null),
          items: p.items,
          page: 1,
          hasNext: p.hasNext,
        );
      }
    } on AppFailure catch (f, st) {
      if (ref.mounted && !state.first.hasValue) {
        state = PagedState(first: AsyncError(f, st));
      }
    }
  }

  /// The next page, once at a time.
  Future<void> loadMore() async {
    if (!state.first.hasValue || !state.hasNext || state.loadingMore) {
      return;
    }
    state = state.copyWith(loadingMore: true, clearMoreError: true);
    try {
      final p = await _fetch(ref, state.page + 1);
      if (ref.mounted) {
        state = state.copyWith(
          items: [...state.items, ...p.items],
          page: p.page,
          hasNext: p.hasNext,
          loadingMore: false,
        );
      }
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = state.copyWith(loadingMore: false, moreError: f);
      }
    }
  }
}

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

/// `GET /courier/payouts`, newest first.
final payoutsProvider =
    NotifierProvider.autoDispose<PagedController<Payout>, PagedState<Payout>>(
      () => PagedController(
        (ref, page) => ref.read(deliveryApiProvider).payouts(page: page),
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
