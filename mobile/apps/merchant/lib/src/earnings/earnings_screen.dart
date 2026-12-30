import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../store/store_providers.dart';

const earningsPath = '/earnings';

/// `/earnings` (owner only): the store's balances with Withdraw, the weekly
/// payout, the payout account and every payout.
class EarningsScreen extends StatelessWidget {
  const EarningsScreen({super.key});

  @override
  Widget build(BuildContext context) => OwnerOnly(
    title: context.l10n.payoutsTitle,
    builder: (store) => _Earnings(merchantId: store.id),
  );
}

/// `/payout-account` (owner only): where the store's payouts are sent.
class StorePayoutAccountScreen extends StatelessWidget {
  const StorePayoutAccountScreen({super.key});

  @override
  Widget build(BuildContext context) => OwnerOnly(
    title: context.l10n.payoutAccountTitle,
    builder: (store) =>
        PayoutAccountScreen(merchantId: store.id, payeeName: store.name),
  );
}

/// [builder] with the store this device serves, or a note for its staff.
class OwnerOnly extends ConsumerWidget {
  const OwnerOnly({super.key, required this.title, required this.builder});

  final String title;
  final Widget Function(MerchantMe store) builder;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final store = ref.watch(currentStoreProvider);
    if (store != null && store.isOwner) {
      return builder(store);
    }
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: AgEmptyState(
        icon: AgIcons.wallet,
        title: context.l10n.storeTodayOwnerOnly,
      ),
    );
  }
}

class _Earnings extends ConsumerWidget {
  const _Earnings({required this.merchantId});

  final String merchantId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final history = payoutHistoryProvider(merchantId);
    return Scaffold(
      appBar: AppBar(title: Text(l.payoutsTitle)),
      body: ConnectivityBanner(
        child: AgPagedList<Payout>(
          provider: history,
          emptyTitle: l.payoutHistoryEmpty,
          emptyIcon: AgIcons.wallet,
          onRefresh: () async {
            await Future.wait([
              ref.read(payoutSummaryProvider(merchantId).notifier).refresh(),
              ref.read(history.notifier).reload(),
            ]);
          },
          header: Padding(
            padding: const EdgeInsets.fromLTRB(
              AdamaGoSpace.s16,
              AdamaGoSpace.s16,
              AdamaGoSpace.s16,
              AdamaGoSpace.s4,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                PayoutBalances(merchantId: merchantId),
                const SizedBox(height: AdamaGoSpace.s16),
                PayoutOptions(merchantId: merchantId),
                const SizedBox(height: AdamaGoSpace.s24),
                Text(l.payoutHistoryTitle, style: AdamaGoText.heading2),
              ],
            ),
          ),
          item: (p) => PayoutRow(payout: p),
        ),
      ),
    );
  }
}
