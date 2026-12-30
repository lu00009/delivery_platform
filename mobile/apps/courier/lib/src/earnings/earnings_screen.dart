import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../parcels/parcel_models.dart';
import 'earnings_providers.dart';

/// `/earnings`: the balances with Withdraw, then today, this week and this
/// month (parcels and cancellation fees apart); under them the delivery
/// list, the parcel earnings, and the payouts with the weekly payout and the
/// payout account, in three tabs.
class EarningsScreen extends ConsumerWidget {
  const EarningsScreen({super.key});

  Future<void> _refresh(WidgetRef ref, Future<void> list) async {
    ref.invalidate(earningsSummaryProvider);
    await Future.wait([
      list,
      ref.read(payoutSummaryProvider(null).notifier).refresh(),
    ]);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final payouts = payoutHistoryProvider(null);
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: Text(s.earningsTitle),
          actions: [
            IconButton(
              tooltip: l.payoutAccountTitle,
              icon: const Icon(AgIcons.wallet),
              onPressed: () => unawaited(context.push<void>(payoutAccountPath)),
            ),
          ],
        ),
        body: ConnectivityBanner(
          // The summary scrolls away, so the lists get the whole screen.
          child: NestedScrollView(
            headerSliverBuilder: (context, _) => [
              const SliverToBoxAdapter(child: _Summary()),
              SliverPersistentHeader(
                pinned: true,
                delegate: _TabBarHeader(
                  color: Theme.of(context).scaffoldBackgroundColor,
                  tabBar: TabBar(
                    // As wide as their names, which are long in Afaan Oromo.
                    isScrollable: true,
                    tabAlignment: TabAlignment.start,
                    tabs: [
                      Tab(text: s.earningsTabDeliveries),
                      Tab(text: s.earningsTabParcels),
                      Tab(text: s.earningsTabPayouts),
                    ],
                  ),
                ),
              ),
            ],
            body: TabBarView(
              children: [
                AgPagedList<PastDelivery>(
                  provider: pastDeliveriesProvider,
                  emptyTitle: s.deliveriesEmpty,
                  emptyIcon: AgIcons.package,
                  onRefresh: () => _refresh(
                    ref,
                    ref.read(pastDeliveriesProvider.notifier).reload(),
                  ),
                  item: (d) => _DeliveryRow(delivery: d),
                ),
                AgPagedList<ParcelEarning>(
                  provider: parcelEarningsProvider,
                  emptyTitle: s.parcelEarningsEmpty,
                  emptyIcon: AgIcons.package,
                  onRefresh: () => _refresh(
                    ref,
                    ref.read(parcelEarningsProvider.notifier).reload(),
                  ),
                  item: (e) => _ParcelEarningRow(earning: e),
                ),
                AgPagedList<Payout>(
                  provider: payouts,
                  header: const Padding(
                    padding: EdgeInsets.all(AdamaGoSpace.s16),
                    child: PayoutOptions(merchantId: null),
                  ),
                  emptyTitle: l.payoutHistoryEmpty,
                  emptyIcon: AgIcons.wallet,
                  onRefresh: () =>
                      _refresh(ref, ref.read(payouts.notifier).reload()),
                  item: (p) => PayoutRow(payout: p),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The tabs, which stay at the top while a list scrolls.
class _TabBarHeader extends SliverPersistentHeaderDelegate {
  const _TabBarHeader({required this.tabBar, required this.color});

  final TabBar tabBar;
  final Color color;

  @override
  double get minExtent => tabBar.preferredSize.height;

  @override
  double get maxExtent => tabBar.preferredSize.height;

  @override
  Widget build(BuildContext context, double shrinkOffset, bool overlaps) =>
      Material(color: color, child: tabBar);

  @override
  bool shouldRebuild(_TabBarHeader old) =>
      old.tabBar != tabBar || old.color != color;
}

class _Summary extends ConsumerWidget {
  const _Summary();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final summary = ref.watch(earningsSummaryProvider);
    return Padding(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: AdamaGoSpace.s16,
        children: [
          const PayoutBalances(merchantId: null),
          AsyncValueView<EarningsSummary>(
            value: summary,
            onRetry: () => ref.invalidate(earningsSummaryProvider),
            loading: const SizedBox(
              height: 96,
              child: Center(child: CircularProgressIndicator()),
            ),
            data: (e) => Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Periods(
                  cards: [
                    for (final (key, label, total) in [
                      ('today', s.earningsToday, e.today),
                      ('week', s.earningsWeek, e.week),
                      ('month', s.earningsMonth, e.month),
                    ])
                      _PeriodCard(
                        key: ValueKey('earnings-$key'),
                        label: label,
                        net: moneyText(ref, total.net),
                        orders: [
                          s.earningsDeliveryCount(total.orders),
                          if (total.parcels > 0)
                            s.earningsParcelCount(total.parcels),
                        ].join(' · '),
                      ),
                  ],
                ),
                const SizedBox(height: AdamaGoSpace.s8),
                Text(
                  s.earningsMonthSplit(
                    moneyText(ref, e.month.parcelNet),
                    moneyText(ref, e.month.cancellationFees),
                  ),
                  key: const ValueKey('earnings-split'),
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// The periods beside each other at the same height, or one under the other
/// with large text.
class _Periods extends StatelessWidget {
  const _Periods({required this.cards});

  final List<_PeriodCard> cards;

  @override
  Widget build(BuildContext context) => hasLargeText(context)
      ? Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: AdamaGoSpace.s8,
          children: cards,
        )
      : IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: AdamaGoSpace.s8,
            children: [for (final c in cards) Expanded(child: c)],
          ),
        );
}

class _PeriodCard extends StatelessWidget {
  const _PeriodCard({
    super.key,
    required this.label,
    required this.net,
    required this.orders,
  });

  final String label;
  final String net;
  final String orders;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context).textTheme;
    return AgCard(
      padding: const EdgeInsets.all(AdamaGoSpace.s12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: theme.bodySmall),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: AlignmentDirectional.centerStart,
            child: Text(
              net,
              style: AdamaGoText.tabular(
                theme.titleMedium ?? const TextStyle(),
              ),
            ),
          ),
          Text(orders, style: theme.bodySmall),
        ],
      ),
    );
  }
}

class _DeliveryRow extends ConsumerWidget {
  const _DeliveryRow({required this.delivery});

  final PastDelivery delivery;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return ListTile(
      key: ValueKey('past-${delivery.orderId}'),
      title: Text('${delivery.shortCode} · ${delivery.merchantName}'),
      subtitle: Text(
        '${formatAddisDateTime(context, delivery.deliveredAt)} · '
        '${s.distanceKm(kmText(delivery.deliveryDistanceM))}',
      ),
      trailing: AmountText(
        moneyText(ref, Money(delivery.courierEarningSantim)),
      ),
    );
  }
}

/// A parcel's earning, or a cancellation fee: each is its own line.
class _ParcelEarningRow extends ConsumerWidget {
  const _ParcelEarningRow({required this.earning});

  final ParcelEarning earning;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final fee = earning.kind == ParcelEarningKind.cancellationFee;
    final outcome = switch (earning.outcome) {
      ParcelStatus.returned => s.parcelOutcomeReturned,
      ParcelStatus.failed => s.parcelOutcomeFailed,
      ParcelStatus.refusedAtPickup => s.parcelOutcomeRefused,
      ParcelStatus.cancelled => s.parcelOutcomeCancelled,
      _ => s.parcelOutcomeDelivered,
    };
    return ListTile(
      key: ValueKey('parcel-earning-${earning.id}'),
      leading: Icon(fee ? AgIcons.xCircle : parcelSizeIcon(earning.size)),
      title: Text(
        '${earning.shortCode} · '
        '${fee ? s.parcelCancellationFee : parcelSizeLabel(l, earning.size)}',
      ),
      subtitle: Text(
        '${formatAddisDateTime(context, earning.earnedAt)} · $outcome',
      ),
      trailing: AmountText(moneyText(ref, Money(earning.amountSantim))),
    );
  }
}
