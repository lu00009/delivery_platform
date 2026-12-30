import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../errors/app_failure.dart';
import '../errors/failure_messages.dart';
import '../l10n/gen/core_localizations.dart';
import '../l10n/localization.dart';
import '../models/money.dart';
import '../theme/adamago_tokens.dart';
import '../ui/addis_time.dart';
import '../ui/banners.dart';
import '../ui/buttons.dart';
import '../ui/cards.dart';
import '../ui/chips_and_pills.dart';
import '../ui/icons.dart';
import '../ui/money_text.dart';
import '../ui/states.dart';
import 'payout_account_screen.dart';
import 'payout_models.dart';
import 'payout_providers.dart';
import 'withdraw_sheet.dart';

/// The available and pending balance and the Withdraw button, or why nothing
/// can be withdrawn now.
class PayoutBalances extends ConsumerWidget {
  const PayoutBalances({super.key, required this.merchantId});

  final PayeeId merchantId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final provider = payoutSummaryProvider(merchantId);
    return AsyncValueView<PayoutSummary>(
      value: ref.watch(provider),
      onRetry: () => ref.invalidate(provider),
      loading: const SizedBox(
        height: 120,
        child: Center(child: CircularProgressIndicator()),
      ),
      data: (s) => _Balances(merchantId: merchantId, summary: s),
    );
  }
}

class _Balances extends StatelessWidget {
  const _Balances({required this.merchantId, required this.summary});

  final PayeeId merchantId;
  final PayoutSummary summary;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final blocked = summary.blocked;
    final fixAccount =
        blocked == WithdrawalBlock.noAccount ||
        blocked == WithdrawalBlock.accountUnverified;
    return AgCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(l.payoutAvailable, style: text.bodySmall),
          MoneyText(
            Money(summary.availableSantim),
            key: const ValueKey('payout-available'),
            style: text.headlineMedium,
          ),
          const SizedBox(height: AdamaGoSpace.s12),
          _AmountLine(
            key: const ValueKey('payout-pending'),
            label: l.payoutPending,
            santim: summary.pendingSantim,
          ),
          Text(
            l.payoutPendingHint(summary.settlementHoldDays),
            style: text.bodySmall!.copyWith(color: c.textSecondary),
          ),
          if (summary.requestedSantim > 0) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            _AmountLine(
              key: const ValueKey('payout-requested'),
              label: l.payoutOnTheWay,
              santim: summary.requestedSantim,
            ),
          ],
          const SizedBox(height: AdamaGoSpace.s12),
          if (blocked != null) ...[
            AgBanner(
              message: _blockedText(context, blocked, summary),
              tone: blocked == WithdrawalBlock.belowMinimum
                  ? StatusTone.info
                  : StatusTone.warning,
              actionLabel: !fixAccount
                  ? null
                  : blocked == WithdrawalBlock.noAccount
                  ? l.payoutAccountAdd
                  : l.payoutAccountChange,
              onAction: () => unawaited(context.push<void>(payoutAccountPath)),
            ),
            const SizedBox(height: AdamaGoSpace.s12),
          ],
          AgButton(
            key: const ValueKey('payout-withdraw'),
            label: l.payoutWithdraw,
            icon: AgIcons.wallet,
            expand: true,
            onPressed: blocked == null
                ? () => unawaited(
                    showWithdrawSheet(
                      context,
                      merchantId: merchantId,
                      summary: summary,
                    ),
                  )
                : null,
          ),
        ],
      ),
    );
  }

  static String _blockedText(
    BuildContext context,
    WithdrawalBlock blocked,
    PayoutSummary s,
  ) {
    final l = context.l10n;
    final account = s.payoutAccount;
    final until = account?.withdrawalsBlockedUntil;
    return switch (blocked) {
      WithdrawalBlock.noAccount => l.payoutBlockedNoAccount,
      WithdrawalBlock.accountUnverified => l.payoutBlockedUnverified(
        account?.expectedName ?? '',
      ),
      WithdrawalBlock.accountChanged =>
        until == null
            ? l.errorWithdrawalsPaused
            : l.payoutBlockedChanged(formatAddisDateTime(context, until)),
      WithdrawalBlock.dailyLimit => l.payoutBlockedDailyLimit(
        s.maxWithdrawalsPerDay,
      ),
      WithdrawalBlock.belowMinimum => l.payoutBlockedBelowMinimum(
        formatMoney(context, Money(s.minWithdrawalSantim)),
      ),
      WithdrawalBlock.notActive ||
      WithdrawalBlock.unknown => l.payoutBlockedNotActive,
    };
  }
}

class _AmountLine extends StatelessWidget {
  const _AmountLine({super.key, required this.label, required this.santim});

  final String label;
  final int santim;

  @override
  Widget build(BuildContext context) => Wrap(
    // Under each other when they do not fit beside each other.
    alignment: WrapAlignment.spaceBetween,
    spacing: AdamaGoSpace.s8,
    children: [
      Text(label, style: AdamaGoText.body),
      MoneyText(Money(santim), style: AdamaGoText.title),
    ],
  );
}

/// The automatic weekly payout and where payouts go. Empty until the summary
/// is loaded ([PayoutBalances] shows its loading and error states).
class PayoutOptions extends ConsumerStatefulWidget {
  const PayoutOptions({super.key, required this.merchantId});

  final PayeeId merchantId;

  @override
  ConsumerState<PayoutOptions> createState() => _PayoutOptionsState();
}

class _PayoutOptionsState extends ConsumerState<PayoutOptions> {
  bool _saving = false;

  Future<void> _setWeekly(bool on) async {
    final messenger = ScaffoldMessenger.of(context);
    final l = context.l10n;
    setState(() => _saving = true);
    try {
      await ref
          .read(payoutSummaryProvider(widget.merchantId).notifier)
          .setAutoWeekly(on: on);
    } on AppFailure catch (f) {
      messenger.showSnackBar(SnackBar(content: Text(f.message(l))));
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final summary = ref.watch(payoutSummaryProvider(widget.merchantId)).value;
    if (summary == null) {
      return const SizedBox.shrink();
    }
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final next = summary.nextAutoPayoutAt;
    final account = summary.payoutAccount;
    return AgCard(
      padding: EdgeInsets.zero,
      child: Column(
        children: [
          SwitchListTile(
            key: const ValueKey('payout-weekly'),
            title: Text(l.payoutWeeklyTitle, style: AdamaGoText.title),
            subtitle: Text(
              '${l.payoutWeeklyHint}\n'
              '${next == null ? l.payoutWeeklyOff : l.payoutWeeklyNext(formatAddisDateTime(context, next))}',
            ),
            value: summary.autoWeeklyPayout,
            onChanged: _saving ? null : (on) => unawaited(_setWeekly(on)),
          ),
          Divider(height: 1, color: c.border),
          ListTile(
            key: const ValueKey('payout-account'),
            leading: const Icon(AgIcons.bank),
            title: Text(l.payoutAccountTitle, style: AdamaGoText.title),
            subtitle: Text(
              account == null
                  ? l.payoutAccountNone
                  : '${payoutAccountSummary(l, account)}\n'
                        '${account.accountHolderName}',
            ),
            trailing: const Icon(AgIcons.caretRight),
            onTap: () => unawaited(context.push<void>(payoutAccountPath)),
          ),
        ],
      ),
    );
  }
}

/// One payout in the history: amount, status, when and how, and where to.
class PayoutRow extends StatelessWidget {
  const PayoutRow({super.key, required this.payout});

  final Payout payout;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final (label, icon, tone) = _status(l, payout.status);
    final sentTo = payout.sentTo;
    final reference = payout.reference;
    return Padding(
      key: ValueKey('payout-${payout.id}'),
      padding: const EdgeInsets.symmetric(
        horizontal: AdamaGoSpace.s16,
        vertical: AdamaGoSpace.s12,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: AdamaGoSpace.s8,
            runSpacing: AdamaGoSpace.s4,
            children: [
              MoneyText(Money(payout.amountSantim), style: AdamaGoText.title),
              AgStatusPill(label: label, icon: icon, tone: tone),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s4),
          Text(
            [
              '${formatAddisDateTime(context, payout.createdAt)} · '
                  '${_kind(l, payout.kind)}',
              if (sentTo != null) '${l.payoutSentTo}: $sentTo',
              if (payout.feeSantim > 0)
                '${l.payoutFee}: '
                    '${formatMoney(context, Money(payout.feeSantim))}',
              if (reference != null) l.payoutReference(reference),
            ].join('\n'),
            style: AdamaGoText.bodySmall.copyWith(color: c.textSecondary),
          ),
        ],
      ),
    );
  }

  static String _kind(CoreLocalizations l, PayoutKind kind) => switch (kind) {
    PayoutKind.onDemand => l.payoutKindOnDemand,
    PayoutKind.weekly => l.payoutKindWeekly,
    PayoutKind.admin || PayoutKind.unknown => l.payoutKindAdmin,
  };

  static (String, IconData, StatusTone) _status(
    CoreLocalizations l,
    PayoutStatus status,
  ) => switch (status) {
    PayoutStatus.processing => (
      l.payoutStatusProcessing,
      AgIcons.clock,
      StatusTone.info,
    ),
    PayoutStatus.paid => (
      l.payoutStatusPaid,
      AgIcons.checkCircle,
      StatusTone.success,
    ),
    PayoutStatus.failed => (
      l.payoutStatusFailed,
      AgIcons.warningCircle,
      StatusTone.error,
    ),
    PayoutStatus.cancelled => (
      l.payoutStatusCancelled,
      AgIcons.xCircle,
      StatusTone.neutral,
    ),
    PayoutStatus.requested || PayoutStatus.unknown => (
      l.payoutStatusRequested,
      AgIcons.hourglass,
      StatusTone.info,
    ),
  };
}
