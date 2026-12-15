import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../alarm/order_alarm.dart';
import '../store/store_switch.dart';
import 'order_providers.dart';
import 'order_widgets.dart';

/// The selected inbox tab; the alarm switches it to New.
final inboxTabProvider = NotifierProvider<InboxTabController, InboxTab>(
  InboxTabController.new,
);

class InboxTabController extends Notifier<InboxTab> {
  @override
  InboxTab build() => InboxTab.newOrders;

  void select(InboxTab tab) => state = tab;
}

/// Orders by stage: New (with the time left before auto-reject),
/// Preparing, Ready and today's Completed ones. The store's open / closed
/// switch is in the app bar.
class InboxScreen extends ConsumerStatefulWidget {
  const InboxScreen({super.key});

  @override
  ConsumerState<InboxScreen> createState() => _InboxScreenState();
}

class _InboxScreenState extends ConsumerState<InboxScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(
    length: InboxTab.values.length,
    vsync: this,
    initialIndex: ref.read(inboxTabProvider).index,
  );

  @override
  void initState() {
    super.initState();
    _tabs.addListener(() {
      if (!_tabs.indexIsChanging) {
        ref
            .read(inboxTabProvider.notifier)
            .select(InboxTab.values[_tabs.index]);
      }
    });
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(inboxTabProvider, (_, tab) {
      if (_tabs.index != tab.index) {
        _tabs.animateTo(tab.index);
      }
    });
    final l = context.l10n;
    final active = ref.watch(activeOrdersProvider).value;
    String label(InboxTab tab, String name) {
      final count = active?.of(tab).length ?? 0;
      return count == 0 ? name : l.storeTabCount(name, count);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(l.storeNavOrders),
        actions: const [StoreOpenSwitch()],
        bottom: TabBar(
          controller: _tabs,
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          tabs: [
            Tab(text: label(InboxTab.newOrders, l.storeTabNew)),
            Tab(text: label(InboxTab.preparing, l.storeTabPreparing)),
            Tab(text: label(InboxTab.ready, l.storeTabReady)),
            Tab(text: l.storeTabCompleted),
          ],
        ),
      ),
      body: ConnectivityBanner(
        child: Column(
          children: [
            const _AlertBanners(),
            Expanded(
              child: TabBarView(
                controller: _tabs,
                children: const [
                  _ActiveTab(InboxTab.newOrders),
                  _ActiveTab(InboxTab.preparing),
                  _ActiveTab(InboxTab.ready),
                  _CompletedTab(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Warnings that new orders may go unnoticed: notifications off, or live
/// updates paused.
class _AlertBanners extends ConsumerStatefulWidget {
  const _AlertBanners();

  @override
  ConsumerState<_AlertBanners> createState() => _AlertBannersState();
}

class _AlertBannersState extends ConsumerState<_AlertBanners> {
  bool _notificationsOff = false;

  @override
  void initState() {
    super.initState();
    unawaited(_check());
  }

  Future<void> _check() async {
    final player = ref.read(orderAlarmPlayerProvider);
    final enabled = await player?.notificationsEnabled() ?? true;
    if (mounted) {
      setState(() => _notificationsOff = !enabled);
    }
  }

  Future<void> _allow() async {
    await ref.read(orderAlarmPlayerProvider)?.requestNotifications();
    await _check();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final status = ref.watch(realtimeStatusProvider).value;
    final paused =
        status != null &&
        status != RealtimeStatus.connected &&
        status != RealtimeStatus.stopped;
    if (!_notificationsOff && !paused) {
      return const SizedBox.shrink();
    }
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AdamaGoSpace.s16,
        AdamaGoSpace.s8,
        AdamaGoSpace.s16,
        0,
      ),
      child: Column(
        children: [
          if (_notificationsOff)
            AgBanner(
              message: l.storeNotificationsOff,
              tone: StatusTone.error,
              actionLabel: l.storeAllow,
              onAction: _allow,
            ),
          if (_notificationsOff && paused)
            const SizedBox(height: AdamaGoSpace.s8),
          if (paused) AgBanner(message: l.orderLivePaused),
        ],
      ),
    );
  }
}

class _ActiveTab extends ConsumerWidget {
  const _ActiveTab(this.tab);

  final InboxTab tab;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final (empty, icon) = switch (tab) {
      InboxTab.newOrders => (l.storeEmptyNew, AgIcons.bell),
      InboxTab.preparing => (l.storeEmptyPreparing, AgIcons.cookingPot),
      _ => (l.storeEmptyReady, AgIcons.package),
    };
    return AsyncValueView<ActiveOrders>(
      value: ref.watch(activeOrdersProvider),
      onRetry: () => ref.invalidate(activeOrdersProvider),
      isEmpty: (a) => a.of(tab).isEmpty,
      empty: _Refreshable(
        onRefresh: () => ref.refresh(activeOrdersProvider.future),
        child: AgEmptyState(title: empty, icon: icon),
      ),
      data: (a) => _OrderList(
        orders: a.of(tab),
        onRefresh: () => ref.refresh(activeOrdersProvider.future),
      ),
    );
  }
}

class _CompletedTab extends ConsumerWidget {
  const _CompletedTab();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(todayOrdersProvider);
    List<MerchantOrderSummary> completed(List<MerchantOrderSummary> all) =>
        all.where((o) => completedStatuses.contains(o.status)).toList();
    return AsyncValueView<List<MerchantOrderSummary>>(
      value: value,
      onRetry: () => ref.invalidate(todayOrdersProvider),
      isEmpty: (all) => completed(all).isEmpty,
      empty: _Refreshable(
        onRefresh: () => ref.refresh(todayOrdersProvider.future),
        child: AgEmptyState(
          title: context.l10n.storeEmptyCompleted,
          icon: AgIcons.checkCircle,
        ),
      ),
      data: (all) => _OrderList(
        orders: completed(all),
        onRefresh: () => ref.refresh(todayOrdersProvider.future),
      ),
    );
  }
}

class _OrderList extends StatelessWidget {
  const _OrderList({required this.orders, required this.onRefresh});

  final List<MerchantOrderSummary> orders;
  final Future<Object?> Function() onRefresh;

  @override
  Widget build(BuildContext context) => RefreshIndicator(
    onRefresh: onRefresh,
    child: ListView.separated(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      physics: const AlwaysScrollableScrollPhysics(),
      itemCount: orders.length,
      separatorBuilder: (_, _) => const SizedBox(height: AdamaGoSpace.s12),
      itemBuilder: (context, i) => InboxOrderTile(
        order: orders[i],
        onTap: () => context.push(orderPath(orders[i].id)),
      ),
    ),
  );
}

/// Pull to refresh on an empty state too.
class _Refreshable extends StatelessWidget {
  const _Refreshable({required this.onRefresh, required this.child});

  final Future<Object?> Function() onRefresh;
  final Widget child;

  @override
  Widget build(BuildContext context) => RefreshIndicator(
    onRefresh: onRefresh,
    child: LayoutBuilder(
      builder: (context, constraints) => SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        child: SizedBox(height: constraints.maxHeight, child: child),
      ),
    ),
  );
}
