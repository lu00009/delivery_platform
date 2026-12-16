import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'order_providers.dart';

/// [instant] as Addis Ababa wall-clock time (UTC+3, no daylight saving), in
/// the locale's format, whatever the device's time zone.
String addisTimeText(BuildContext context, DateTime instant) {
  final local = instant.toUtc().add(const Duration(hours: 3));
  return formatWallTime(context, local.hour, local.minute);
}

/// `m:ss` (or `h:mm:ss`) of [d], never negative.
String countdownText(Duration d) {
  final s = d.isNegative ? 0 : d.inSeconds;
  final h = s ~/ 3600;
  final m = (s % 3600) ~/ 60;
  final sec = (s % 60).toString().padLeft(2, '0');
  return h > 0 ? '$h:${m.toString().padLeft(2, '0')}:$sec' : '$m:$sec';
}

/// "Auto-reject in 3:12", ticking; a warning under a minute.
class AutoRejectCountdown extends ConsumerWidget {
  const AutoRejectCountdown({
    super.key,
    required this.deadline,
    this.large = false,
  });

  final DateTime deadline;
  final bool large;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final left = deadline.difference(watchNow(ref));
    final urgent = left < const Duration(minutes: 1);
    final color = urgent ? c.error : c.warning;
    final text = left.isNegative
        ? l.storeAutoRejecting
        : l.storeAutoRejectIn(countdownText(left));
    final style = (large ? AdamaGoText.title : AdamaGoText.bodySmall).copyWith(
      color: color,
      fontWeight: FontWeight.w600,
    );
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(AgIcons.timer, size: large ? 20 : 16, color: color),
        const SizedBox(width: AdamaGoSpace.s4),
        Flexible(child: Text(text, style: AdamaGoText.tabular(style))),
      ],
    );
  }
}

/// One order in an inbox tab.
class InboxOrderTile extends StatelessWidget {
  const InboxOrderTile({super.key, required this.order, required this.onTap});

  final MerchantOrderSummary order;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final deadline = order.acceptDeadlineAt;
    final readyBy = order.readyBy;
    final Widget footer;
    if (order.status == OrderStatus.paymentConfirmed && deadline != null) {
      footer = AutoRejectCountdown(deadline: deadline);
    } else if (order.status == OrderStatus.courierAssigned ||
        order.status == OrderStatus.readyForPickup) {
      footer = _Caption(l.storeWaitingCourier);
    } else if (!completedStatuses.contains(order.status) && readyBy != null) {
      footer = _Caption(l.storeReadyBy(addisTimeText(context, readyBy)));
    } else {
      footer = _Caption(
        l.storePlacedAt(addisTimeText(context, order.createdAt)),
      );
    }
    return AgCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  l.orderTitle(order.shortCode),
                  style: AdamaGoText.title.copyWith(color: c.text),
                ),
              ),
              AgStatusPill.order(context, order.status),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          Row(
            children: [
              Expanded(
                child: Text(
                  l.orderItemCount(order.itemCount),
                  style: AdamaGoText.body.copyWith(color: c.textSecondary),
                ),
              ),
              MoneyText(order.subtotal, style: AdamaGoText.title),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          footer,
        ],
      ),
    );
  }
}

class _Caption extends StatelessWidget {
  const _Caption(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Text(
    text,
    style: AdamaGoText.bodySmall.copyWith(
      color: AdamaGoColors.of(context).textSecondary,
    ),
  );
}

/// The order's lines: quantity, name, chosen options and the customer's note.
class OrderItemsList extends StatelessWidget {
  const OrderItemsList({super.key, required this.items});

  final List<OrderItem> items;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (i, item) in items.indexed) ...[
          if (i > 0) Divider(height: AdamaGoSpace.s24, color: c.border),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SizedBox(
                width: 48,
                child: Text(
                  '${item.quantity}×',
                  style: AdamaGoText.tabular(
                    AdamaGoText.heading2.copyWith(color: c.brand),
                  ),
                ),
              ),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      item.productName,
                      style: AdamaGoText.heading2.copyWith(color: c.text),
                    ),
                    for (final o in item.options)
                      Text(
                        '${o.groupName}: ${o.name}',
                        style: AdamaGoText.body.copyWith(color: c.text),
                      ),
                    if (item.note case final String note
                        when note.trim().isNotEmpty) ...[
                      const SizedBox(height: AdamaGoSpace.s4),
                      Container(
                        padding: const EdgeInsets.all(AdamaGoSpace.s8),
                        decoration: BoxDecoration(
                          color: c.surface2,
                          borderRadius: AdamaGoRadius.inputAll,
                          border: Border(
                            left: BorderSide(color: c.warning, width: 3),
                          ),
                        ),
                        child: Text(
                          l.storeItemNote(note.trim()),
                          style: AdamaGoText.body.copyWith(
                            color: c.text,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              MoneyText(item.lineTotal, style: AdamaGoText.body),
            ],
          ),
        ],
      ],
    );
  }
}
