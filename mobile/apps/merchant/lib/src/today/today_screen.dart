import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../earnings/earnings_screen.dart';
import '../orders/order_providers.dart';
import '../providers.dart';
import '../store/store_providers.dart';

/// Today's orders in numbers.
@immutable
class TodaySales {
  const TodaySales({
    required this.orderCount,
    required this.sales,
    required this.inProgress,
    required this.dropped,
  });

  /// From today's orders (placed today, Addis Ababa day): rejected,
  /// cancelled and failed ones are left out of [orderCount] and [sales].
  factory TodaySales.of(List<MerchantOrderSummary> orders) {
    var count = 0;
    var sales = 0;
    var inProgress = 0;
    var dropped = 0;
    for (final o in orders) {
      switch (o.status) {
        case OrderStatus.rejected ||
            OrderStatus.cancelled ||
            OrderStatus.failed:
          dropped++;
        case final s:
          count++;
          sales += o.subtotalSantim;
          if (!completedStatuses.contains(s)) {
            inProgress++;
          }
      }
    }
    return TodaySales(
      orderCount: count,
      sales: Money(sales),
      inProgress: inProgress,
      dropped: dropped,
    );
  }

  final int orderCount;

  /// Items total before commission.
  final Money sales;
  final int inProgress;
  final int dropped;
}

/// Today's ledger earnings (`GET /merchant/earnings`), owners only: null
/// for staff.
final todayEarningsProvider = FutureProvider.autoDispose<MerchantEarnings?>((
  ref,
) {
  final store = ref.watch(currentStoreProvider);
  if (store == null || !store.isOwner) {
    return null;
  }
  final today = addisToday(ref.read(clockProvider)());
  return ref
      .read(merchantApiProvider)
      .earnings(from: today, to: today, merchantId: store.id);
}, retry: noRetry);

/// Today's sales (from today's orders) and, for the owner, today's earnings
/// (from the ledger: orders delivered today, after commission).
class TodayScreen extends ConsumerWidget {
  const TodayScreen({super.key});

  Future<void> _refresh(WidgetRef ref) async {
    ref.invalidate(todayEarningsProvider);
    await ref.refresh(todayOrdersProvider.future).then((_) {});
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final orders = ref.watch(todayOrdersProvider);
    final earnings = ref.watch(todayEarningsProvider);
    return Scaffold(
      appBar: AppBar(title: Text(l.storeTodayTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView<List<MerchantOrderSummary>>(
          value: orders,
          onRetry: () => _refresh(ref),
          data: (list) {
            final sales = TodaySales.of(list);
            return RefreshIndicator(
              onRefresh: () => _refresh(ref),
              child: ListView(
                padding: const EdgeInsets.all(AdamaGoSpace.s16),
                children: [
                  _Stat(
                    label: l.storeTodaySales,
                    value: formatMoney(context, sales.sales),
                    emphasis: true,
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                  _StatRow(
                    stats: [
                      _Stat(
                        label: l.storeTodayOrders,
                        value: '${sales.orderCount}',
                      ),
                      _Stat(
                        label: l.storeTodayActive,
                        value: '${sales.inProgress}',
                      ),
                      _Stat(
                        label: l.storeTodayDropped,
                        value: '${sales.dropped}',
                      ),
                    ],
                  ),
                  const SizedBox(height: AdamaGoSpace.s8),
                  Text(
                    l.storeTodaySalesNote,
                    style: AdamaGoText.bodySmall.copyWith(
                      color: c.textSecondary,
                    ),
                  ),
                  const SizedBox(height: AdamaGoSpace.s24),
                  Text(l.storeTodayEarnings, style: AdamaGoText.heading2),
                  const SizedBox(height: AdamaGoSpace.s12),
                  _Earnings(
                    value: earnings,
                    onRetry: () => ref.invalidate(todayEarningsProvider),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}

class _Earnings extends StatelessWidget {
  const _Earnings({required this.value, required this.onRetry});

  final AsyncValue<MerchantEarnings?> value;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    if (value.hasValue && value.value == null) {
      return AgBanner(message: l.storeTodayOwnerOnly);
    }
    final e = value.value;
    if (e == null) {
      if (value.hasError) {
        final failure = AppFailure.from(value.error!);
        return AgBanner(
          message: failure.message(l),
          tone: StatusTone.error,
          actionLabel: l.commonRetry,
          onAction: onRetry,
        );
      }
      return const Padding(
        padding: EdgeInsets.all(AdamaGoSpace.s16),
        child: Center(child: CircularProgressIndicator()),
      );
    }
    final t = e.totals;
    Widget row(String label, Money amount, {bool bold = false}) => Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
      child: Row(
        children: [
          Expanded(
            child: Text(
              label,
              style: bold ? AdamaGoText.title : AdamaGoText.body,
            ),
          ),
          MoneyText(amount, style: bold ? AdamaGoText.title : AdamaGoText.body),
        ],
      ),
    );
    return AgCard(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
            child: Row(
              children: [
                Expanded(
                  child: Text(l.storeTodayOrders, style: AdamaGoText.body),
                ),
                Text('${t.orderCount}', style: AdamaGoText.body),
              ],
            ),
          ),
          row(l.storeTodaySales, Money(t.grossSantim)),
          row(l.storeCommission, Money(-t.commissionSantim)),
          if (t.refundsSantim != 0)
            row(l.storeTodayRefunds, Money(t.refundsSantim)),
          Divider(color: c.border),
          row(l.storeTodayNet, Money(t.netSantim), bold: true),
          const SizedBox(height: AdamaGoSpace.s8),
          row(l.storeTodayPendingPayout, Money(e.pendingPayoutSantim)),
          const SizedBox(height: AdamaGoSpace.s8),
          AgButton(
            label: l.payoutsOpen,
            variant: AgButtonVariant.secondary,
            expand: true,
            onPressed: () => unawaited(context.push<void>(earningsPath)),
          ),
        ],
      ),
    );
  }
}

/// Stats of the same size beside each other, their numbers in one line; one
/// under the other with large text.
class _StatRow extends StatelessWidget {
  const _StatRow({required this.stats});

  final List<_Stat> stats;

  @override
  Widget build(BuildContext context) => hasLargeText(context)
      ? Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: AdamaGoSpace.s12,
          children: stats,
        )
      : IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: AdamaGoSpace.s12,
            children: [for (final s in stats) Expanded(child: s)],
          ),
        );
}

class _Stat extends StatelessWidget {
  const _Stat({
    required this.label,
    required this.value,
    this.emphasis = false,
  });

  final String label;
  final String value;

  /// A larger number.
  final bool emphasis;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return AgCard(
      padding: const EdgeInsets.all(AdamaGoSpace.s12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: AdamaGoText.bodySmall.copyWith(color: c.textSecondary),
          ),
          const SizedBox(height: AdamaGoSpace.s4),
          // An amount shrinks rather than break over two lines.
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              value,
              style: AdamaGoText.tabular(
                (emphasis ? AdamaGoText.display : AdamaGoText.heading1)
                    .copyWith(color: c.text),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
