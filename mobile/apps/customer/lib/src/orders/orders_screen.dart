import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../parcels/parcel_paths.dart';
import '../parcels/parcel_providers.dart';
import '../parcels/parcel_widgets.dart';
import '../widgets/list_footer.dart';
import '../widgets/nav_bar.dart';
import 'order_providers.dart';

/// The customer's orders and packages: active ones first, then past ones,
/// newest first within each. Infinite scroll and pull to refresh; order
/// status changes arrive through realtime events, package ones through
/// pushes. "Send a package" sits on top while the API offers it.
class OrdersScreen extends ConsumerStatefulWidget {
  const OrdersScreen({super.key});

  @override
  ConsumerState<OrdersScreen> createState() => _OrdersScreenState();
}

class _OrdersScreenState extends ConsumerState<OrdersScreen> {
  static const _loadMoreExtent = 600.0;

  final _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_maybeLoadMore);
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  void _maybeLoadMore() {
    if (_scroll.hasClients && _scroll.position.extentAfter < _loadMoreExtent) {
      unawaited(ref.read(orderHistoryProvider.notifier).loadMore());
      unawaited(ref.read(parcelHistoryProvider.notifier).loadMore());
    }
  }

  Future<void> _refresh() async {
    ref
      ..invalidate(orderHistoryProvider)
      ..invalidate(parcelHistoryProvider)
      ..invalidate(parcelConfigProvider);
    try {
      await ref.read(orderHistoryProvider.future);
    } on AppFailure {
      // Shown by the list.
    }
  }

  void _send() => unawaited(context.push(sendPath));

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final history = ref.watch(orderHistoryProvider);
    final parcels = ref.watch(parcelHistoryProvider);
    final canSend = ref.watch(parcelsEnabledProvider);
    // A short first page cannot be scrolled: check after layout.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _maybeLoadMore();
      }
    });
    return Scaffold(
      bottomNavigationBar: const CustomerNavBar(current: CustomerTab.orders),
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: Text(
          l.ordersTitle,
          style: Theme.of(context).textTheme.headlineMedium,
        ),
      ),
      body: ConnectivityBanner(
        child: AsyncValueView<OrderHistoryState>(
          value: history,
          onRetry: () => ref.invalidate(orderHistoryProvider),
          isEmpty: (s) =>
              s.items.isEmpty && (parcels.value?.items.isEmpty ?? true),
          empty: ListView(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            children: [
              if (canSend) SendPackageCard(onTap: _send),
              AgEmptyState(
                icon: AgIcons.receipt,
                title: l.ordersEmptyTitle,
                message: canSend ? l.parcelOrdersEmptyBody : l.ordersEmptyBody,
                actionLabel: l.ordersBrowse,
                onAction: () => context.go('/'),
              ),
            ],
          ),
          data: (s) => RefreshIndicator(
            onRefresh: _refresh,
            child: _OrderList(
              state: s,
              parcels: parcels,
              canSend: canSend,
              onSend: _send,
              controller: _scroll,
              onRetry: () => unawaited(
                ref.read(orderHistoryProvider.notifier).loadMore(retry: true),
              ),
              onRetryParcels: () => unawaited(
                ref.read(parcelHistoryProvider.notifier).loadMore(retry: true),
              ),
              onReloadParcels: () => ref.invalidate(parcelHistoryProvider),
            ),
          ),
        ),
      ),
    );
  }
}

/// An order or a package in the mixed list.
sealed class _Entry {
  const _Entry();
  DateTime get createdAt;
  bool get isFinal;
  String get id;
}

final class _OrderEntry extends _Entry {
  const _OrderEntry(this.order);
  final OrderSummary order;
  @override
  DateTime get createdAt => order.createdAt;
  @override
  bool get isFinal => order.status.isFinal;
  @override
  String get id => 'o-${order.id}';
}

final class _ParcelEntry extends _Entry {
  const _ParcelEntry(this.parcel);
  final ParcelSummary parcel;
  @override
  DateTime get createdAt => parcel.createdAt;
  @override
  bool get isFinal => parcel.status.isFinal;
  @override
  String get id => 'p-${parcel.id}';
}

/// Orders and packages merged newest first. Each list comes a page at a
/// time, so only what is newer than both lists' loaded ends is shown (a
/// list with more pages may still hold something newer than the other's
/// end); scrolling loads more of both.
class _OrderList extends StatelessWidget {
  const _OrderList({
    required this.state,
    required this.parcels,
    required this.canSend,
    required this.onSend,
    required this.controller,
    required this.onRetry,
    required this.onRetryParcels,
    required this.onReloadParcels,
  });

  final OrderHistoryState state;
  final AsyncValue<ParcelHistoryState> parcels;
  final bool canSend;
  final VoidCallback onSend;
  final ScrollController controller;
  final VoidCallback onRetry;
  final VoidCallback onRetryParcels;
  final VoidCallback onReloadParcels;

  List<_Entry> _merged() {
    final p = parcels.value;
    final entries = <_Entry>[
      ...state.items.map(_OrderEntry.new),
      ...?p?.items.map(_ParcelEntry.new),
    ]..sort((a, b) => b.createdAt.compareTo(a.createdAt));
    DateTime? cut;
    void limit(DateTime? end) {
      if (end != null && (cut == null || end.isAfter(cut!))) {
        cut = end;
      }
    }

    if (state.hasNext && state.items.isNotEmpty) {
      limit(state.items.last.createdAt);
    }
    if (p != null && p.hasNext && p.items.isNotEmpty) {
      limit(p.items.last.createdAt);
    }
    final c = cut;
    return c == null
        ? entries
        : entries.where((e) => !e.createdAt.isBefore(c)).toList();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final entries = _merged();
    final active = entries.where((e) => !e.isFinal).toList();
    final past = entries.where((e) => e.isFinal).toList();
    final p = parcels.value;
    final failed = state.loadMoreError != null || p?.loadMoreError != null;
    final footer = state.loadingMore || (p?.loadingMore ?? false) || failed;
    final rows = <Widget>[
      if (canSend) ...[
        SendPackageCard(onTap: onSend),
        const SizedBox(height: AdamaGoSpace.s12),
      ],
      if (parcels.hasError && !parcels.hasValue) ...[
        AgBanner(
          tone: StatusTone.warning,
          message: l.parcelListFailed,
          actionLabel: l.commonRetry,
          onAction: onReloadParcels,
        ),
        const SizedBox(height: AdamaGoSpace.s12),
      ],
      if (active.isNotEmpty) ...[
        _Heading(l.ordersActive),
        for (final e in active) _EntryRow(entry: e),
      ],
      if (past.isNotEmpty) ...[
        _Heading(l.ordersPast),
        for (final e in past) _EntryRow(entry: e),
      ],
      if (footer)
        ListFooter(
          failed: failed,
          onRetry: () {
            if (state.loadMoreError != null) {
              onRetry();
            }
            if (p?.loadMoreError != null) {
              onRetryParcels();
            }
          },
        ),
    ];
    return ListView(
      controller: controller,
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: rows,
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(
      top: AdamaGoSpace.s8,
      bottom: AdamaGoSpace.s12,
    ),
    child: Semantics(
      header: true,
      child: Text(text, style: Theme.of(context).textTheme.titleLarge),
    ),
  );
}

class _EntryRow extends StatelessWidget {
  const _EntryRow({required this.entry});

  final _Entry entry;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
    child: switch (entry) {
      _OrderEntry(:final order) => AgOrderCard(
        key: ValueKey(entry.id),
        order: order,
        onTap: () => unawaited(context.push(orderPath(order.id))),
      ),
      _ParcelEntry(:final parcel) => ParcelCard(
        key: ValueKey(entry.id),
        parcel: parcel,
        onTap: () => unawaited(context.push(parcelPath(parcel.id))),
      ),
    },
  );
}
