import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../orders/order_providers.dart' show appForegroundProvider;
import '../providers.dart';

/// `GET /parcels/config`. AdamaGo Send is offered only when this says
/// `enabled`: while it loads, fails or is off, every way in stays hidden.
final parcelConfigProvider = FutureProvider.autoDispose<ParcelConfig>(
  (ref) => ref.watch(parcelApiProvider).config(),
  retry: noRetry,
);

/// Whether to show "Send a package".
final parcelsEnabledProvider = Provider.autoDispose<bool>(
  (ref) => ref.watch(parcelConfigProvider).value?.enabled ?? false,
);

/// A push about a package (`data.parcel_id`): screens showing it reload.
/// Parcels have no realtime events, so pushes are the cue besides polling.
final parcelPushProvider = NotifierProvider<ParcelPushes, String?>(
  ParcelPushes.new,
);

class ParcelPushes extends Notifier<String?> {
  @override
  String? build() => null;

  void received(String parcelId) {
    // Same id twice in a row must still notify.
    state = null;
    state = parcelId;
  }
}

// ---------------------------------------------------------------------------
// The sender's packages

@immutable
class ParcelHistoryState {
  const ParcelHistoryState({
    required this.items,
    required this.page,
    required this.hasNext,
    this.loadingMore = false,
    this.loadMoreError,
  });

  final List<ParcelSummary> items;
  final int page;
  final bool hasNext;
  final bool loadingMore;
  final AppFailure? loadMoreError;

  ParcelHistoryState copyWith({
    List<ParcelSummary>? items,
    int? page,
    bool? hasNext,
    bool loadingMore = false,
    AppFailure? loadMoreError,
  }) => ParcelHistoryState(
    items: items ?? this.items,
    page: page ?? this.page,
    hasNext: hasNext ?? this.hasNext,
    loadingMore: loadingMore,
    loadMoreError: loadMoreError,
  );
}

/// `GET /parcels`, a page at a time (newest first); the orders screen mixes
/// it with the orders.
final parcelHistoryProvider =
    AsyncNotifierProvider.autoDispose<ParcelHistory, ParcelHistoryState>(
      ParcelHistory.new,
      retry: noRetry,
    );

class ParcelHistory extends AsyncNotifier<ParcelHistoryState> {
  static const pageSize = 20;

  @override
  Future<ParcelHistoryState> build() async {
    ref.listen(parcelPushProvider, (_, next) {
      if (next != null) {
        ref.invalidateSelf();
      }
    });
    final first = await ref.read(parcelApiProvider).list(pageSize: pageSize);
    return ParcelHistoryState(
      items: first.items,
      page: 1,
      hasNext: first.hasNext,
    );
  }

  /// Like `OrderHistory.loadMore`: after a failure only [retry] tries again.
  Future<void> loadMore({bool retry = false}) async {
    final current = state.value;
    if (current == null ||
        state.isLoading ||
        !current.hasNext ||
        current.loadingMore ||
        (current.loadMoreError != null && !retry)) {
      return;
    }
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      final next = await ref
          .read(parcelApiProvider)
          .list(page: current.page + 1, pageSize: pageSize);
      if (!ref.mounted) {
        return;
      }
      final seen = {for (final p in current.items) p.id};
      state = AsyncData(
        current.copyWith(
          items: [
            ...current.items,
            ...next.items.where((p) => !seen.contains(p.id)),
          ],
          page: current.page + 1,
          hasNext: next.hasNext,
        ),
      );
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = AsyncData(current.copyWith(loadMoreError: f));
      }
    }
  }
}

// ---------------------------------------------------------------------------
// One package, kept fresh

/// `GET /parcels/{id}`, kept fresh while watched: polled every [pollEvery]
/// in the foreground until final (parcels have no realtime events), reloaded
/// on a push about it and on coming back to the foreground. A failed reload
/// keeps the parcel shown; only the first load shows an error.
final parcelTrackerProvider = AsyncNotifierProvider.autoDispose
    .family<ParcelTracker, ParcelDetail, String>(
      ParcelTracker.new,
      retry: noRetry,
    );

class ParcelTracker extends AsyncNotifier<ParcelDetail> {
  ParcelTracker(this.parcelId);

  final String parcelId;

  static const pollEvery = Duration(seconds: 10);

  Timer? _poll;
  Future<void>? _loading;

  @override
  Future<ParcelDetail> build() async {
    ref.onDispose(() => _poll?.cancel());
    ref.listen(parcelPushProvider, (_, next) {
      if (next == parcelId) {
        unawaited(reload());
      }
    });
    ref.listen(appForegroundProvider, (was, now) {
      if (now && was == false) {
        unawaited(reload());
      }
      _updatePolling();
    });
    final parcel = await ref.read(parcelApiProvider).get(parcelId);
    _updatePolling(parcel.status);
    return parcel;
  }

  /// Loads the parcel again; concurrent calls share one request.
  Future<void> reload() => _loading ??= _reload().whenComplete(() {
    _loading = null;
  });

  Future<void> _reload() async {
    try {
      final parcel = await ref.read(parcelApiProvider).get(parcelId);
      if (!ref.mounted) {
        return;
      }
      state = AsyncData(parcel);
      _updatePolling(parcel.status);
    } on AppFailure catch (f, st) {
      if (ref.mounted && !state.hasValue) {
        state = AsyncError(f, st);
      }
    }
  }

  /// After the sender cancelled: the answer is the new parcel.
  void replace(ParcelDetail parcel) {
    state = AsyncData(parcel);
    _updatePolling(parcel.status);
  }

  void _updatePolling([ParcelStatus? status]) {
    final current = status ?? state.value?.status;
    final shouldPoll =
        current != null && !current.isFinal && ref.read(appForegroundProvider);
    if (shouldPoll) {
      _poll ??= Timer.periodic(pollEvery, (_) => unawaited(reload()));
    } else {
      _poll?.cancel();
      _poll = null;
    }
  }
}
