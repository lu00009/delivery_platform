import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../parcels/parcel_models.dart';
import '../payout_account/payout_account_screen.dart';
import 'earnings_providers.dart';

/// `/earnings`: today, this week and this month (parcels and cancellation
/// fees apart), then the delivery list, the parcel earnings and the payouts
/// history in three tabs.
class EarningsScreen extends ConsumerWidget {
  const EarningsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: Text(s.earningsTitle),
          actions: [
            IconButton(
              tooltip: s.payoutAccountTitle,
              icon: const Icon(AgIcons.wallet),
              onPressed: () => unawaited(context.push<void>(payoutAccountPath)),
            ),
          ],
        ),
        body: ConnectivityBanner(
          child: LayoutBuilder(
            builder: (context, constraints) => Column(
              children: [
                // With large text it scrolls by itself, so the lists keep room.
                ConstrainedBox(
                  constraints: BoxConstraints(
                    maxHeight: constraints.maxHeight / 2,
                  ),
                  child: const SingleChildScrollView(child: _Summary()),
                ),
                TabBar(
                  // As wide as their names, which are long in Afaan Oromo.
                  isScrollable: true,
                  tabAlignment: TabAlignment.start,
                  tabs: [
                    Tab(text: s.earningsTabDeliveries),
                    Tab(text: s.earningsTabParcels),
                    Tab(text: s.earningsTabPayouts),
                  ],
                ),
                Expanded(
                  child: TabBarView(
                    children: [
                      _PagedList<PastDelivery>(
                        provider: pastDeliveriesProvider,
                        emptyTitle: s.deliveriesEmpty,
                        emptyIcon: AgIcons.package,
                        onRefresh: () async {
                          ref.invalidate(earningsSummaryProvider);
                          await ref
                              .read(pastDeliveriesProvider.notifier)
                              .reload();
                        },
                        item: (d) => _DeliveryRow(delivery: d),
                      ),
                      _PagedList<ParcelEarning>(
                        provider: parcelEarningsProvider,
                        emptyTitle: s.parcelEarningsEmpty,
                        emptyIcon: AgIcons.package,
                        onRefresh: () async {
                          ref.invalidate(earningsSummaryProvider);
                          await ref
                              .read(parcelEarningsProvider.notifier)
                              .reload();
                        },
                        item: (e) => _ParcelEarningRow(earning: e),
                      ),
                      _PagedList<Payout>(
                        provider: payoutsProvider,
                        emptyTitle: s.payoutsEmpty,
                        emptyIcon: AgIcons.wallet,
                        onRefresh: () async {
                          ref.invalidate(earningsSummaryProvider);
                          await ref.read(payoutsProvider.notifier).reload();
                        },
                        item: (p) => _PayoutRow(payout: p),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Summary extends ConsumerWidget {
  const _Summary();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final summary = ref.watch(earningsSummaryProvider);
    return Padding(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      child: AsyncValueView<EarningsSummary>(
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
            Text(
              s.earningsPending(
                moneyText(ref, Money(e.range.pendingPayoutSantim)),
              ),
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ),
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

/// A paged list with pull to refresh, infinite scroll, and the empty,
/// loading, error and offline states.
class _PagedList<T> extends ConsumerWidget {
  const _PagedList({
    required this.provider,
    required this.emptyTitle,
    required this.emptyIcon,
    required this.onRefresh,
    required this.item,
  });

  final NotifierProvider<PagedController<T>, PagedState<T>> provider;
  final String emptyTitle;
  final IconData emptyIcon;
  final Future<void> Function() onRefresh;
  final Widget Function(T item) item;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final state = ref.watch(provider);
    final controller = ref.read(provider.notifier);
    final more = state.moreError;
    return RefreshIndicator(
      onRefresh: onRefresh,
      child: AsyncValueView<void>(
        value: state.first,
        onRetry: () => unawaited(controller.reload()),
        isEmpty: (_) => state.items.isEmpty,
        empty: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: [AgEmptyState(icon: emptyIcon, title: emptyTitle)],
        ),
        data: (_) => NotificationListener<ScrollNotification>(
          onNotification: (n) {
            if (n.metrics.extentAfter < 400) {
              unawaited(controller.loadMore());
            }
            return false;
          },
          child: ListView.builder(
            physics: const AlwaysScrollableScrollPhysics(),
            itemCount: state.items.length + 1,
            itemBuilder: (context, i) {
              if (i < state.items.length) {
                return item(state.items[i]);
              }
              if (more != null) {
                return ListTile(
                  title: Text(s.loadMoreFailed),
                  trailing: TextButton(
                    onPressed: () => unawaited(controller.loadMore()),
                    child: Text(context.l10n.commonRetry),
                  ),
                );
              }
              if (state.hasNext) {
                // Short lists never scroll: ask for the next page here.
                unawaited(Future.microtask(controller.loadMore));
                return const Padding(
                  padding: EdgeInsets.all(AdamaGoSpace.s16),
                  child: Center(child: CircularProgressIndicator()),
                );
              }
              return const SizedBox(height: AdamaGoSpace.s16);
            },
          ),
        ),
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

class _PayoutRow extends ConsumerWidget {
  const _PayoutRow({required this.payout});

  final Payout payout;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final reference = payout.reference;
    final via = reference == null
        ? null
        : switch (payout.method) {
            PayoutMethod.telebirr => s.payoutViaTelebirr(reference),
            _ => s.payoutViaBank(reference),
          };
    final (label, icon, tone) = switch (payout.status) {
      PayoutStatus.paid => (
        s.payoutPaid,
        AgIcons.checkCircle,
        StatusTone.success,
      ),
      PayoutStatus.cancelled => (
        s.payoutCancelled,
        AgIcons.xCircle,
        StatusTone.neutral,
      ),
      PayoutStatus.requested || PayoutStatus.unknown => (
        s.payoutRequested,
        AgIcons.hourglass,
        StatusTone.info,
      ),
    };
    return ListTile(
      key: ValueKey('payout-${payout.id}'),
      title: Text(moneyText(ref, Money(payout.amountSantim))),
      subtitle: Text(
        [
          s.payoutPeriod(
            formatDay(context, payout.periodStart),
            formatDay(context, payout.periodEnd),
          ),
          ?via,
        ].join('\n'),
      ),
      isThreeLine: via != null,
      trailing: AgStatusPill(label: label, icon: icon, tone: tone),
    );
  }
}
