import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

String orderPath(String orderId) => '/orders/${Uri.encodeComponent(orderId)}';

// ---------------------------------------------------------------------------
// Order history

/// Orders loaded so far, and the state of the next page.
@immutable
class OrderHistoryState {
  const OrderHistoryState({
    required this.items,
    required this.page,
    required this.hasNext,
    this.loadingMore = false,
    this.loadMoreError,
  });

  final List<OrderSummary> items;
  final int page;
  final bool hasNext;
  final bool loadingMore;
  final AppFailure? loadMoreError;

  List<OrderSummary> get active =>
      items.where((o) => !o.status.isFinal).toList();
  List<OrderSummary> get past => items.where((o) => o.status.isFinal).toList();

  OrderHistoryState copyWith({
    List<OrderSummary>? items,
    int? page,
    bool? hasNext,
    bool loadingMore = false,
    AppFailure? loadMoreError,
  }) => OrderHistoryState(
    items: items ?? this.items,
    page: page ?? this.page,
    hasNext: hasNext ?? this.hasNext,
    loadingMore: loadingMore,
    loadMoreError: loadMoreError,
  );
}

/// `GET /orders`, a page at a time (newest first). The screen splits it into
/// active and past orders.
final orderHistoryProvider =
    AsyncNotifierProvider.autoDispose<OrderHistory, OrderHistoryState>(
      OrderHistory.new,
      retry: noRetry,
    );

class OrderHistory extends AsyncNotifier<OrderHistoryState> {
  static const pageSize = 20;

  @override
  Future<OrderHistoryState> build() async {
    // A status change of any order: reload what is shown.
    ref.listen(realtimeEventsProvider, (_, next) {
      if (next.value?.type == 'order.updated') {
        ref.invalidateSelf();
      }
    });
    ref.listen(realtimeReconnectsProvider, (_, _) => ref.invalidateSelf());
    final first = await ref.read(orderApiProvider).list(pageSize: pageSize);
    return OrderHistoryState(
      items: first.items,
      page: 1,
      hasNext: first.hasNext,
    );
  }

  /// Loads the next page. After a failure only an explicit [retry] tries
  /// again, so an offline list does not retry in a loop.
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
          .read(orderApiProvider)
          .list(page: current.page + 1, pageSize: pageSize);
      if (!ref.mounted) {
        return;
      }
      final seen = {for (final o in current.items) o.id};
      state = AsyncData(
        current.copyWith(
          items: [
            ...current.items,
            ...next.items.where((o) => !seen.contains(o.id)),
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
// One order, kept fresh

/// Whether the app is in the foreground (resumed or briefly inactive, e.g.
/// under the notification shade). Polling stops while it is not.
final appForegroundProvider = NotifierProvider<AppForeground, bool>(
  AppForeground.new,
);

class AppForeground extends Notifier<bool> {
  @override
  bool build() {
    final listener = AppLifecycleListener(
      onStateChange: (s) => state = _isForeground(s),
    );
    ref.onDispose(listener.dispose);
    final current = WidgetsBinding.instance.lifecycleState;
    return current == null || _isForeground(current);
  }

  static bool _isForeground(AppLifecycleState s) =>
      s == AppLifecycleState.resumed || s == AppLifecycleState.inactive;
}

/// `GET /orders/{id}`, kept fresh while it is watched:
///
/// - an `order.updated` event for this order, or any realtime reconnect,
///   loads it again (the event only signals; the API is the truth);
/// - `courier.location` events move the courier on the map without a reload;
/// - while the realtime connection is down it is polled every [pollEvery],
///   but only in the foreground and until the order is final;
/// - coming back to the foreground loads it again.
///
/// A failed reload keeps the order shown; only the first load shows an error.
final orderTrackerProvider = AsyncNotifierProvider.autoDispose
    .family<OrderTracker, OrderDetail, String>(
      OrderTracker.new,
      retry: noRetry,
    );

class OrderTracker extends AsyncNotifier<OrderDetail> {
  OrderTracker(this.orderId);

  final String orderId;

  static const pollEvery = Duration(seconds: 15);

  /// Statuses in which the courier carries the order (map and code shown).
  static const delivering = {OrderStatus.pickedUp, OrderStatus.onTheWay};

  Timer? _poll;
  Future<void>? _loading;

  @override
  Future<OrderDetail> build() async {
    ref.onDispose(() => _poll?.cancel());
    ref.listen(realtimeEventsProvider, (_, next) {
      final event = next.value;
      if (event != null && event.data['order_id'] == orderId) {
        _onEvent(event);
      }
    });
    ref.listen(realtimeReconnectsProvider, (_, _) => unawaited(reload()));
    ref.listen(realtimeStatusProvider, (_, _) => _updatePolling());
    ref.listen(appForegroundProvider, (was, now) {
      if (now && was == false) {
        unawaited(reload());
      }
      _updatePolling();
    });
    final order = await ref.read(orderApiProvider).get(orderId);
    _updatePolling(order.status);
    return order;
  }

  /// Loads the order again; concurrent calls share one request.
  Future<void> reload() => _loading ??= _reload().whenComplete(() {
    _loading = null;
  });

  Future<void> _reload() async {
    try {
      final order = await ref.read(orderApiProvider).get(orderId);
      if (!ref.mounted) {
        return;
      }
      state = AsyncData(order);
      _updatePolling(order.status);
    } on AppFailure catch (f, st) {
      if (ref.mounted && !state.hasValue) {
        state = AsyncError(f, st);
      }
      // Otherwise keep showing the last order; the next signal or poll
      // tries again.
    }
  }

  /// After the customer cancelled: the answer is the new order.
  void replace(OrderDetail order) {
    state = AsyncData(order);
    _updatePolling(order.status);
  }

  void _onEvent(RealtimeEvent event) {
    switch (event.type) {
      case 'order.updated':
        unawaited(reload());
      case 'courier.location':
        _moveCourier(event.data);
    }
  }

  void _moveCourier(Map<String, Object?> data) {
    final order = state.value;
    final courier = order?.courier;
    final lat = data['lat'];
    final lng = data['lng'];
    if (order == null ||
        courier == null ||
        !delivering.contains(order.status) ||
        lat is! num ||
        lng is! num) {
      return;
    }
    final at = DateTime.tryParse('${data['recorded_at']}');
    final last = courier.locationAt;
    if (at != null && last != null && at.isBefore(last)) {
      return; // an older point than the one shown
    }
    state = AsyncData(
      order.copyWith(
        courier: courier.copyWith(
          latitude: lat.toDouble(),
          longitude: lng.toDouble(),
          locationAt: at ?? last,
        ),
      ),
    );
  }

  void _updatePolling([OrderStatus? status]) {
    final current = status ?? state.value?.status;
    final live =
        ref.read(realtimeStatusProvider).value == RealtimeStatus.connected;
    final shouldPoll =
        current != null &&
        !current.isFinal &&
        !live &&
        ref.read(appForegroundProvider);
    if (shouldPoll) {
      _poll ??= Timer.periodic(pollEvery, (_) => unawaited(reload()));
    } else {
      _poll?.cancel();
      _poll = null;
    }
  }
}
