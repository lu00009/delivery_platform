import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../errors/app_failure.dart';
import '../errors/failure_messages.dart';
import '../l10n/gen/core_localizations.dart';
import '../l10n/localization.dart';
import '../models/money.dart';
import '../theme/adamago_tokens.dart';
import '../ui/banners.dart';
import '../ui/buttons.dart';
import '../ui/chips_and_pills.dart';
import '../ui/inputs.dart';
import '../ui/money_text.dart';
import '../ui/sheets.dart';
import 'payout_account_screen.dart';
import 'payout_models.dart';
import 'payout_providers.dart';

/// How much to withdraw; the whole available balance is filled in. Shows the
/// smallest amount, the fee, what arrives and where.
Future<void> showWithdrawSheet(
  BuildContext context, {
  required PayeeId merchantId,
  required PayoutSummary summary,
}) => showAgBottomSheet<void>(
  context: context,
  title: context.l10n.payoutWithdraw,
  body: _WithdrawForm(merchantId: merchantId, summary: summary),
);

class _WithdrawForm extends ConsumerStatefulWidget {
  const _WithdrawForm({required this.merchantId, required this.summary});

  final PayeeId merchantId;
  final PayoutSummary summary;

  @override
  ConsumerState<_WithdrawForm> createState() => _WithdrawFormState();
}

class _WithdrawFormState extends ConsumerState<_WithdrawForm> {
  late final _amount = TextEditingController(
    text: birrInput(Money(widget.summary.availableSantim)),
  );

  /// One key per amount: a double tap or a retry after a timeout withdraws
  /// once.
  String _key = const Uuid().v4();
  bool _showErrors = false;
  bool _sending = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  /// As last loaded: a refused withdrawal loads it again.
  PayoutSummary get _summary =>
      ref.read(payoutSummaryProvider(widget.merchantId)).value ??
      widget.summary;

  String? _error(CoreLocalizations l) {
    final amount = parseBirr(_amount.text);
    final min = Money(_summary.minWithdrawalSantim);
    final max = Money(_summary.availableSantim);
    if (amount == null) {
      return l.payoutAmountInvalid;
    }
    if (amount.compareTo(min) < 0) {
      return l.payoutAmountBelow(formatMoney(context, min));
    }
    if (amount.compareTo(max) > 0) {
      return l.payoutAmountAbove(formatMoney(context, max));
    }
    return null;
  }

  Future<void> _withdraw() async {
    final l = context.l10n;
    setState(() => _showErrors = true);
    final amount = parseBirr(_amount.text);
    if (_sending || amount == null || _error(l) != null) {
      return;
    }
    setState(() {
      _sending = true;
      _failure = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final navigator = Navigator.of(context);
    final summary = ref.read(payoutSummaryProvider(widget.merchantId).notifier);
    final history = ref.read(payoutHistoryProvider(widget.merchantId).notifier);
    try {
      await ref
          .read(payoutApiProvider(widget.merchantId))
          .withdraw(amountSantim: amount.santim, idempotencyKey: _key);
      unawaited(summary.refresh());
      unawaited(history.reload());
      if (mounted) {
        navigator.pop();
      }
      messenger.showSnackBar(SnackBar(content: Text(l.payoutWithdrawn)));
    } on AppFailure catch (f) {
      // The balance or the rules may have changed since they were loaded.
      unawaited(summary.refresh());
      if (mounted) {
        setState(() => _failure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _sending = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    ref.watch(payoutSummaryProvider(widget.merchantId));
    final s = _summary;
    final fee = Money(s.withdrawalFeeSantim);
    final account = s.payoutAccount;
    final failure = _failure;
    final error = _error(l);
    final amount = error == null ? parseBirr(_amount.text) : null;
    Widget row(String label, String value) => Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(child: Text(label, style: AdamaGoText.body)),
          const SizedBox(width: AdamaGoSpace.s8),
          Expanded(
            child: Text(
              value,
              textAlign: TextAlign.end,
              style: AdamaGoText.tabular(AdamaGoText.title),
            ),
          ),
        ],
      ),
    );
    return Padding(
      padding: EdgeInsets.only(
        bottom: AdamaGoSpace.s16 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AgTextField(
            label: l.payoutAmount,
            controller: _amount,
            helper: l.payoutAmountHint(
              formatMoney(context, Money(s.minWithdrawalSantim)),
              formatMoney(context, Money(s.availableSantim)),
            ),
            error: _showErrors ? error : null,
            enabled: !_sending,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp('[0-9.,]')),
            ],
            onChanged: (_) => setState(() => _key = const Uuid().v4()),
          ),
          const SizedBox(height: AdamaGoSpace.s12),
          row(l.payoutFee, formatMoney(context, fee)),
          row(
            l.payoutYouReceive,
            amount == null ? '—' : formatMoney(context, amount - fee),
          ),
          if (account != null)
            row(l.payoutSentTo, payoutAccountSummary(l, account)),
          row(l.payoutLeftToday, '${s.withdrawalsLeftToday}'),
          if (failure != null) ...[
            const SizedBox(height: AdamaGoSpace.s12),
            AgBanner(message: failure.message(l), tone: StatusTone.error),
          ],
          const SizedBox(height: AdamaGoSpace.s16),
          AgButton(
            key: const ValueKey('payout-withdraw-send'),
            label: l.payoutWithdraw,
            size: AgButtonSize.large,
            loading: _sending,
            onPressed: () => unawaited(_withdraw()),
          ),
        ],
      ),
    );
  }
}
