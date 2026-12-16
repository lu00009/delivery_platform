import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../widgets/list_footer.dart';
import 'order_providers.dart';

/// The customer's orders: active ones first, then past ones, newest first
/// within each. Infinite scroll and pull to refresh; status changes arrive
/// through realtime events.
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
    }
  }

  Future<void> _refresh() async {
    ref.invalidate(orderHistoryProvider);
    try {
      await ref.read(orderHistoryProvider.future);
    } on AppFailure {
      // Shown by the list.
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final history = ref.watch(orderHistoryProvider);
    // A short first page cannot be scrolled: check after layout.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _maybeLoadMore();
      }
    });
    return Scaffold(
      appBar: AppBar(title: Text(l.ordersTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView<OrderHistoryState>(
          value: history,
          onRetry: () => ref.invalidate(orderHistoryProvider),
          isEmpty: (s) => s.items.isEmpty,
          empty: AgEmptyState(
            icon: AgIcons.receipt,
            title: l.ordersEmptyTitle,
            message: l.ordersEmptyBody,
            actionLabel: l.ordersBrowse,
            onAction: () => context.go('/'),
          ),
          data: (s) => RefreshIndicator(
            onRefresh: _refresh,
            child: _OrderList(
              state: s,
              controller: _scroll,
              onRetry: () => unawaited(
                ref.read(orderHistoryProvider.notifier).loadMore(retry: true),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _OrderList extends StatelessWidget {
  const _OrderList({
    required this.state,
    required this.controller,
    required this.onRetry,
  });

  final OrderHistoryState state;
  final ScrollController controller;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final active = state.active;
    final past = state.past;
    final footer = state.loadingMore || state.loadMoreError != null;
    final rows = <Widget>[
      if (active.isNotEmpty) ...[
        _Heading(l.ordersActive),
        for (final o in active) _OrderRow(order: o),
      ],
      if (past.isNotEmpty) ...[
        _Heading(l.ordersPast),
        for (final o in past) _OrderRow(order: o),
      ],
      if (footer)
        ListFooter(failed: state.loadMoreError != null, onRetry: onRetry),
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

class _OrderRow extends StatelessWidget {
  const _OrderRow({required this.order});

  final OrderSummary order;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
    child: AgOrderCard(
      key: ValueKey(order.id),
      order: order,
      onTap: () => unawaited(context.push(orderPath(order.id))),
    ),
  );
}
