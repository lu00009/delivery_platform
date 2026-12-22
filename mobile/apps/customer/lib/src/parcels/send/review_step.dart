import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../orders/order_widgets.dart';
import '../parcel_providers.dart';
import 'send_controller.dart';

/// Step 4: the price breakdown, the vehicles that may carry it, the
/// cancellation policy in plain words and a summary with Edit links. Pay is
/// the screen's bottom button.
class ReviewStep extends ConsumerWidget {
  const ReviewStep({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final s = ref.watch(sendControllerProvider);
    final send = ref.read(sendControllerProvider.notifier);
    final config = ref.watch(parcelConfigProvider).value;
    final quote = s.quote;
    final quoteFailure = s.quoteFailure;
    final payFailure = s.payFailure;
    const gap = SizedBox(height: AdamaGoSpace.s12);

    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        if (s.priceChanged) ...[
          AgBanner(tone: StatusTone.warning, message: l.parcelPriceChanged),
          gap,
        ],
        if (payFailure != null) ...[
          AgBanner(tone: StatusTone.error, message: payFailure.message(l)),
          gap,
        ],
        OrderSection(
          title: l.parcelPriceTitle,
          child: switch ((quote, quoteFailure)) {
            (final ParcelQuote q, _) => _Breakdown(quote: q),
            (_, final AppFailure f) => AgBanner(
              tone: StatusTone.error,
              message: f.message(l),
              actionLabel: l.commonRetry,
              onAction: () => unawaited(send.quote()),
            ),
            _ => Row(
              children: [
                const SizedBox.square(
                  dimension: 20,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                const SizedBox(width: AdamaGoSpace.s12),
                Text(l.parcelQuoting),
              ],
            ),
          },
        ),
        if (quote != null && quote.eligibleVehicleTypes.isNotEmpty) ...[
          gap,
          OrderSection(
            title: l.parcelVehicleTitle,
            child: Wrap(
              spacing: AdamaGoSpace.s8,
              runSpacing: AdamaGoSpace.s8,
              children: [
                for (final v in quote.eligibleVehicleTypes)
                  AgStatusPill(
                    label: vehicleLabel(l, v),
                    icon: vehicleIcon(v),
                    tone: StatusTone.neutral,
                  ),
              ],
            ),
          ),
        ],
        gap,
        OrderSection(
          title: l.parcelCancelPolicyTitle,
          child: CancellationPolicy(fee: config?.cancellationFee),
        ),
        gap,
        _Summary(state: s, onEdit: s.locked ? null : send.goTo),
        gap,
        Text(
          l.parcelPayWith,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodySmall!
              .copyWith(color: AdamaGoColors.of(context).textSecondary),
        ),
      ],
    );
  }
}

class _Breakdown extends StatelessWidget {
  const _Breakdown({required this.quote});

  final ParcelQuote quote;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final km = (quote.distanceM / 1000).toStringAsFixed(1);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AmountRow(
          label: l.parcelBaseFee(parcelSizeLabel(l, quote.size)),
          amount: quote.baseFee,
        ),
        AmountRow(label: l.parcelDistanceFee(km), amount: quote.distanceFee),
        const Divider(),
        AmountRow(
          key: const ValueKey('quote-total'),
          label: l.parcelTotal,
          amount: quote.total,
          strong: true,
        ),
      ],
    );
  }
}

/// The cancellation rules in plain words; the fee when the API gives it.
class CancellationPolicy extends StatelessWidget {
  const CancellationPolicy({super.key, this.fee});

  final Money? fee;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final f = fee;
    final lines = [
      l.parcelCancelPolicyFree,
      if (f == null || f.isZero)
        l.parcelCancelPolicyFeeGeneric
      else
        l.parcelCancelPolicyFee(formatMoney(context, f)),
      l.parcelCancelPolicyPickedUp,
      l.parcelCancelPolicyRefused,
    ];
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final line in lines)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Padding(
                  padding: EdgeInsets.only(top: 2),
                  child: Icon(AgIcons.info, size: 16),
                ),
                const SizedBox(width: AdamaGoSpace.s8),
                Expanded(child: Text(line, style: text.bodyMedium)),
              ],
            ),
          ),
      ],
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary({required this.state, required this.onEdit});

  final SendState state;
  final ValueChanged<SendStep>? onEdit;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final s = state;
    final size = s.size;
    final value = parseBirr(s.declaredValue);
    return OrderSection(
      title: l.parcelSummaryTitle,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SummaryRow(
            title: l.parcelStepPickup,
            lines: [
              s.pickupAddress,
              s.pickupLandmark,
              '${s.pickupName} · ${EthiopianPhone.format(s.pickupPhone)}',
            ],
            onEdit: onEdit == null ? null : () => onEdit!(SendStep.pickup),
          ),
          const Divider(),
          _SummaryRow(
            title: l.parcelStepDropoff,
            lines: [
              s.dropoffAddress,
              s.dropoffLandmark,
              '${s.recipientName} · '
                  '${EthiopianPhone.format(s.recipientPhone)}',
            ],
            onEdit: onEdit == null ? null : () => onEdit!(SendStep.dropoff),
          ),
          const Divider(),
          _SummaryRow(
            title: l.parcelStepItem,
            lines: [
              if (size != null) parcelSizeLabel(l, size),
              s.description,
              if (value != null)
                '${l.parcelDeclaredValueShown}: ${formatMoney(context, value)}',
            ],
            onEdit: onEdit == null ? null : () => onEdit!(SendStep.item),
          ),
        ],
      ),
    );
  }
}

class _SummaryRow extends StatelessWidget {
  const _SummaryRow({
    required this.title,
    required this.lines,
    required this.onEdit,
  });

  final String title;
  final List<String> lines;
  final VoidCallback? onEdit;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final c = AdamaGoColors.of(context);
    final edit = onEdit;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: text.titleSmall),
              for (final line in lines.where((x) => x.trim().isNotEmpty))
                Text(
                  line,
                  style: text.bodySmall!.copyWith(color: c.textSecondary),
                ),
            ],
          ),
        ),
        if (edit != null)
          TextButton(onPressed: edit, child: Text(context.l10n.parcelEdit)),
      ],
    );
  }
}

/// "Pay ETB 120.00 with Chapa": off while there is no quote.
class SendPayButton extends ConsumerWidget {
  const SendPayButton({super.key, required this.onPay});

  final VoidCallback onPay;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final s = ref.watch(sendControllerProvider);
    final quote = s.quote;
    final total = s.created?.total ?? quote?.total;
    final ready = (quote != null || s.created != null) && !s.quoting;
    return AgButton(
      key: const ValueKey('pay'),
      label: total == null
          ? l.parcelQuoting
          : l.parcelPayChapa(formatMoney(context, total)),
      icon: AgIcons.creditCard,
      size: AgButtonSize.pay,
      expand: true,
      loading: s.paying,
      onPressed: ready ? onPay : null,
    );
  }
}
