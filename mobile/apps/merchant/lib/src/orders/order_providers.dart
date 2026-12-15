import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import '../store/store_providers.dart';

String orderPath(String orderId) => '/orders/${Uri.encodeComponent(orderId)}';

/// How often lists reload while the realtime connection is down.
const pollInterval = Duration(seconds: 15);

/// The inbox tabs.
enum InboxTab { newOrders, preparing, ready, completed }

/// Statuses of each active tab. Accepted orders sit under Preparing until
/// the kitchen starts them; Ready keeps orders until the courier picks
/// them up.
const _tabStatuses = {
  InboxTab.newOrders: [OrderStatus.paymentConfirmed],
  InboxTab.preparing: [OrderStatus.accepted, OrderStatus.preparing],
  InboxTab.ready: [OrderStatus.readyForPickup, OrderStatus.courierAssigned],
};

/// Statuses under Completed: the order left the store or ended.
const completedStatuses = {
  OrderStatus.pickedUp,
  OrderStatus.onTheWay,
  OrderStatus.delivered,
  OrderStatus.rejected,
  OrderStatus.cancelled,
  OrderStatus.failed,
};

/// The active orders, by tab.
@immutable
class ActiveOrders {
  const ActiveOrders({
    required this.newOrders,
    required this.preparing,
    required this.ready,
  }) : isKnown = true;

  /// No store is chosen yet: nothing is known about its orders.
  const ActiveOrders.noStore()
    : newOrders = const [],
      preparing = const [],
      ready = const [],
      isKnown = false;

  /// False for [ActiveOrders.noStore].
  final bool isKnown;

  /// Oldest first: the one closest to auto-reject on top.
  final List<MerchantOrderSummary> newOrders;

  /// Accepted and preparing, the one due first on top.
  final List<MerchantOrderSummary> preparing;

  /// Waiting for the courier, oldest first.
  final List<MerchantOrderSummary> ready;

  List<MerchantOrderSummary> of(InboxTab tab) => switch (tab) {
    InboxTab.newOrders => newOrders,
    InboxTab.preparing => preparing,
    InboxTab.ready => ready,
    InboxTab.completed => const [],
  };
}

/// Reloads [ref]'s provider on realtime order events (those [matches]
/// accepts), after a reconnect, when the app comes back to the foreground,
/// and every [pollInterval] while the realtime connection is down and the
/// app is in the foreground.
void _keepFresh(Ref ref, {bool Function(RealtimeEvent event)? matches}) {
  ref
    ..listen(realtimeEventsProvider, (_, next) {
      final event = next.value;
      if (event != null &&
          event.type == RealtimeEvent.orderUpdated &&
          (matches?.call(event) ?? true)) {
        ref.invalidateSelf();
      }
    })
    ..listen(realtimeReconnectsProvider, (_, _) => ref.invalidateSelf())
    ..listen(appForegroundProvider, (was, now) {
      if (now && was == false) {
        ref.invalidateSelf();
      }
    });
  final connected =
      ref.watch(realtimeStatusProvider).value == RealtimeStatus.connected;
  if (!connected && ref.read(appForegroundProvider)) {
    final timer = Timer(pollInterval, ref.invalidateSelf);
    ref.onDispose(timer.cancel);
  }
}

/// `GET /merchant/orders?status=…` for every active status, kept fresh. The
/// new-order alarm listens to it.
final activeOrdersProvider = FutureProvider<ActiveOrders>((ref) async {
  final store = ref.watch(currentStoreProvider);
  if (store == null) {
    return const ActiveOrders.noStore();
  }
  _keepFresh(ref);
  final api = ref.read(merchantApiProvider);
  Future<List<MerchantOrderSummary>> tab(InboxTab t) async {
    final pages = await Future.wait([
      for (final status in _tabStatuses[t]!)
        api.orders(merchantId: store.id, status: status),
    ]);
    return [for (final p in pages) ...p.items];
  }

  final [newOrders, preparing, ready] = await Future.wait([
    tab(InboxTab.newOrders),
    tab(InboxTab.preparing),
    tab(InboxTab.ready),
  ]);
  int byCreated(MerchantOrderSummary a, MerchantOrderSummary b) =>
      a.createdAt.compareTo(b.createdAt);
  final result = ActiveOrders(
    newOrders: newOrders..sort(byCreated),
    preparing: preparing
      ..sort(
        (a, b) =>
            (a.readyBy ?? a.createdAt).compareTo(b.readyBy ?? b.createdAt),
      ),
    ready: ready..sort(byCreated),
  );
  return result;
}, retry: noRetry);

/// Most of today's orders the app loads (10 pages of 50).
const _maxTodayPages = 10;

/// Every order placed today (Addis Ababa day), newest first, kept fresh:
/// the Completed tab and today's sales.
final todayOrdersProvider =
    FutureProvider.autoDispose<List<MerchantOrderSummary>>((ref) async {
      final store = ref.watch(currentStoreProvider);
      if (store == null) {
        return const [];
      }
      _keepFresh(ref);
      final api = ref.read(merchantApiProvider);
      final today = addisToday(ref.read(clockProvider)());
      final orders = <MerchantOrderSummary>[];
      for (var page = 1; page <= _maxTodayPages; page++) {
        final result = await api.orders(
          merchantId: store.id,
          day: today,
          page: page,
        );
        orders.addAll(result.items);
        if (!result.hasNext) {
          break;
        }
      }
      return orders;
    }, retry: noRetry);

/// One order, kept fresh.
final orderDetailProvider = FutureProvider.autoDispose
    .family<MerchantOrderDetail, String>((ref, orderId) {
      _keepFresh(ref, matches: (e) => e.data['order_id'] == orderId);
      return ref.read(merchantApiProvider).order(orderId);
    }, retry: noRetry);

/// The moves on an order. Each returns the updated order, refreshes the
/// lists, and throws [AppFailure] (409 `INVALID_TRANSITION` when someone else
/// moved it first: [isConflict]).
final orderActionsProvider = Provider<OrderActions>(OrderActions.new);

class OrderActions {
  OrderActions(this._ref);

  final Ref _ref;

  MerchantApi get _api => _ref.read(merchantApiProvider);

  Future<MerchantOrderDetail> accept(String id, {required int prepMinutes}) =>
      _run(id, () => _api.accept(id, prepMinutes: prepMinutes));

  Future<MerchantOrderDetail> reject(
    String id, {
    required RejectReason reason,
    String? note,
  }) => _run(id, () => _api.reject(id, reason: reason, note: note));

  Future<MerchantOrderDetail> markPreparing(String id) =>
      _run(id, () => _api.markPreparing(id));

  Future<MerchantOrderDetail> markReady(String id) =>
      _run(id, () => _api.markReady(id));

  Future<MerchantOrderDetail> _run(
    String id,
    Future<MerchantOrderDetail> Function() move,
  ) async {
    try {
      return await move();
    } finally {
      // Success, or someone else moved it: either way the lists are stale.
      _ref
        ..invalidate(activeOrdersProvider)
        ..invalidate(todayOrdersProvider)
        ..invalidate(orderDetailProvider(id));
    }
  }

  static bool isConflict(AppFailure f) =>
      f is ServerFailure && f.code == 'INVALID_TRANSITION';
}

/// Ticks every second while watched, for countdowns.
final secondsTickerProvider = StreamProvider.autoDispose<DateTime>((ref) {
  final clock = ref.read(clockProvider);
  return Stream<DateTime>.periodic(const Duration(seconds: 1), (_) => clock());
});

/// "Now" for widgets showing countdowns: refreshed every second.
DateTime watchNow(WidgetRef ref) {
  ref.watch(secondsTickerProvider);
  return ref.read(clockProvider)();
}
