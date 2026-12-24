import 'package:core/core.dart';
import 'package:flutter/material.dart';

/// [t] on the Addis Ababa wall clock (UTC+3 all year), whatever the
/// phone's time zone.
DateTime addisWallClock(DateTime t) => t.toUtc().add(addisAbabaOffset);

String formatAddisTime(BuildContext context, DateTime t) {
  final local = addisWallClock(t);
  return MaterialLocalizations.of(context).formatTimeOfDay(
    TimeOfDay(hour: local.hour, minute: local.minute),
    alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
  );
}

String formatAddisDateTime(BuildContext context, DateTime t) {
  final date = MaterialLocalizations.of(context)
      .formatMediumDate(addisWallClock(t));
  return '$date, ${formatAddisTime(context, t)}';
}

String vehicleLabel(CoreLocalizations l, VehicleType v) => switch (v) {
  VehicleType.bicycle => l.vehicleBicycle,
  VehicleType.motorbike => l.vehicleMotorbike,
  VehicleType.car => l.vehicleCar,
  VehicleType.bajaj => l.vehicleBajaj,
  VehicleType.onFoot => l.vehicleOnFoot,
  VehicleType.unknown => l.orderCourierTitle,
};

IconData vehicleIcon(VehicleType v) => switch (v) {
  VehicleType.bicycle => AgIcons.bicycle,
  VehicleType.car => AgIcons.car,
  VehicleType.onFoot => AgIcons.personSimpleWalk,
  // Phosphor has no auto rickshaw: a bajaj gets the motorcycle.
  VehicleType.motorbike ||
  VehicleType.bajaj ||
  VehicleType.unknown => AgIcons.motorcycle,
};

String paymentMethodLabel(CoreLocalizations l, PaymentMethod m) => switch (m) {
  PaymentMethod.telebirr => l.paymentMethodTelebirr,
  PaymentMethod.cbeBirr => l.paymentMethodCbeBirr,
  PaymentMethod.chapa || PaymentMethod.unknown => l.paymentMethodChapa,
};

/// A titled card section.
class OrderSection extends StatelessWidget {
  const OrderSection({super.key, required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) => AgCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Text(title, style: Theme.of(context).textTheme.titleMedium),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        child,
      ],
    ),
  );
}

/// Every status change, oldest first, with its time in Addis Ababa.
class OrderTimeline extends StatelessWidget {
  const OrderTimeline({super.key, required this.history});

  final List<StatusChange> history;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    return Column(
      children: [
        for (final (i, change) in history.indexed)
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  width: 24,
                  child: Column(
                    children: [
                      Icon(
                        i < history.length - 1
                            ? AgIconsFill.checkCircle
                            : orderStatusStyle(l, change.toStatus).$2,
                        size: 20,
                        color: i == history.length - 1
                            ? toneColor(
                                c,
                                orderStatusStyle(l, change.toStatus).$3,
                              )
                            : c.success,
                      ),
                      if (i < history.length - 1)
                        Expanded(child: Container(width: 2, color: c.success)),
                    ],
                  ),
                ),
                const SizedBox(width: AdamaGoSpace.s12),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: Text(
                            orderStatusStyle(l, change.toStatus).$1,
                            style: i == history.length - 1
                                ? text.titleSmall
                                : text.bodyMedium,
                          ),
                        ),
                        Text(
                          formatAddisTime(context, change.createdAt),
                          style: AdamaGoText.tabular(text.bodySmall!)
                              .copyWith(color: c.textSecondary),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

/// The delivery code, large: read out at the door. Deliberately plain text
/// (not selectable, no copy button): it is said, never pasted. A package's
/// pickup and return codes pass their own [title], [body] and [semantics].
class DeliveryCodeCard extends StatelessWidget {
  const DeliveryCodeCard({
    super.key,
    required this.code,
    this.title,
    this.body,
    this.semantics,
    this.codeKey = const ValueKey('delivery-code'),
  });

  final String code;
  final String? title;
  final String? body;

  /// What a screen reader says, given the digits spaced out.
  final String Function(String digits)? semantics;
  final Key codeKey;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    final spaced = code.split('').join(' ');
    return AgCard(
      child: Column(
        children: [
          Text(title ?? l.orderOtpTitle, style: text.titleMedium),
          const SizedBox(height: AdamaGoSpace.s12),
          Semantics(
            label: semantics?.call(spaced) ?? l.orderOtpSemantics(spaced),
            excludeSemantics: true,
            child: Row(
              key: codeKey,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (final digit in code.split(''))
                  Container(
                    width: 56,
                    height: 72,
                    margin: const EdgeInsets.symmetric(
                      horizontal: AdamaGoSpace.s4,
                    ),
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: c.surface2,
                      borderRadius: AdamaGoRadius.cardAll,
                    ),
                    child: Text(
                      digit,
                      style: AdamaGoText.tabular(text.displaySmall!)
                          .copyWith(fontWeight: FontWeight.w700, color: c.text),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: AdamaGoSpace.s12),
          Text(
            body ?? l.orderOtpBody,
            textAlign: TextAlign.center,
            style: text.bodyMedium!.copyWith(color: c.textSecondary),
          ),
        ],
      ),
    );
  }
}

/// The courier's name, vehicle and rating, and a call button while the API
/// gives their phone.
class CourierCard extends StatelessWidget {
  const CourierCard({super.key, required this.courier, required this.onCall});

  final OrderCourier courier;

  /// Null hides the button (no phone).
  final VoidCallback? onCall;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    final rating = courier.ratingAvg;
    return OrderSection(
      title: l.orderCourierTitle,
      child: Row(
        children: [
          CircleAvatar(
            radius: 24,
            backgroundColor: c.surface2,
            child: Icon(vehicleIcon(courier.vehicleType), color: c.brand),
          ),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(courier.fullName, style: text.titleMedium),
                const SizedBox(height: AdamaGoSpace.s4),
                Wrap(
                  spacing: AdamaGoSpace.s12,
                  runSpacing: AdamaGoSpace.s4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(vehicleLabel(l, courier.vehicleType), style: meta),
                    if (rating == null)
                      Text(l.merchantRatingNew, style: meta)
                    else
                      Semantics(
                        label: l.merchantRatingLabel(
                          rating.toStringAsFixed(1),
                          courier.ratingCount,
                        ),
                        excludeSemantics: true,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(AgIconsFill.star, size: 14, color: c.warning),
                            const SizedBox(width: AdamaGoSpace.s4),
                            Flexible(
                              child: Text(
                                '${rating.toStringAsFixed(1)} '
                                '(${courier.ratingCount})',
                                style: AdamaGoText.tabular(meta),
                              ),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),
          if (onCall != null)
            IconButton.filled(
              tooltip: l.orderCallCourier,
              onPressed: onCall,
              icon: const Icon(AgIconsFill.phone),
            ),
        ],
      ),
    );
  }
}

/// The order's lines with their options and notes.
class OrderItemsCard extends StatelessWidget {
  const OrderItemsCard({super.key, required this.items});

  final List<OrderItem> items;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    return OrderSection(
      title: context.l10n.orderItems,
      child: Column(
        children: [
          for (final item in items)
            Padding(
              padding: const EdgeInsets.only(bottom: AdamaGoSpace.s8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ItemIcon(item.icon),
                  const SizedBox(width: AdamaGoSpace.s12),
                  Text(
                    '${item.quantity}×',
                    style: AdamaGoText.tabular(text.bodyMedium!),
                  ),
                  const SizedBox(width: AdamaGoSpace.s8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(item.productName, style: text.bodyMedium),
                        if (item.options.isNotEmpty)
                          Text(
                            item.options.map((o) => o.name).join(', '),
                            style: meta,
                          ),
                        if (item.note case final note?) Text(note, style: meta),
                      ],
                    ),
                  ),
                  const SizedBox(width: AdamaGoSpace.s8),
                  MoneyText(item.lineTotal, style: text.bodyMedium),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// Amounts, payment method and reference, for the customer's records.
class ReceiptCard extends StatelessWidget {
  const ReceiptCard({super.key, required this.order});

  final OrderDetail order;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final payment = order.payment;
    final paidAt = payment?.paidAt;
    final reference = payment?.reference;
    final paidAmount = payment?.amount;
    return OrderSection(
      title: l.orderReceipt,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AmountRow(label: l.cartSubtotal, amount: order.subtotal),
          AmountRow(label: l.checkoutDeliveryFee, amount: order.deliveryFee),
          AmountRow(label: l.checkoutServiceFee, amount: order.serviceFee),
          if (!order.discount.isZero)
            AmountRow(label: l.checkoutDiscount, amount: -order.discount),
          const Divider(),
          AmountRow(label: l.checkoutTotal, amount: order.total, strong: true),
          const SizedBox(height: AdamaGoSpace.s12),
          InfoRow(
            label: l.orderPlacedAt,
            value: formatAddisDateTime(context, order.createdAt),
          ),
          if (payment != null)
            InfoRow(
              label: l.checkoutPaymentMethod,
              value: paymentMethodLabel(l, payment.method),
            ),
          if (paidAt != null)
            InfoRow(
              label: l.orderPaidAt,
              value: formatAddisDateTime(context, paidAt),
            ),
          if (reference != null)
            InfoRow(
              label: l.orderPaymentReference,
              value: reference,
              selectable: true,
            ),
          if (paidAmount != null && paidAmount != order.total) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            Text(
              l.orderPaymentShared(formatMoney(context, paidAmount)),
              style: text.bodySmall!.copyWith(color: c.textSecondary),
            ),
          ],
        ],
      ),
    );
  }
}

class AmountRow extends StatelessWidget {
  const AmountRow({
    super.key,
    required this.label,
    required this.amount,
    this.strong = false,
  });

  final String label;
  final Money amount;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final style = strong ? text.titleMedium : text.bodyMedium;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
      // A Wrap so the amount drops below the label when large text leaves
      // no room for both on one line.
      child: SizedBox(
        width: double.infinity,
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: AdamaGoSpace.s8,
          children: [
            Text(label, style: style),
            MoneyText(amount, style: style),
          ],
        ),
      ),
    );
  }
}

class InfoRow extends StatelessWidget {
  const InfoRow({
    super.key,
    required this.label,
    required this.value,
    this.selectable = false,
  });

  final String label;
  final String value;

  /// For references the customer may give support.
  final bool selectable;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final valueStyle = AdamaGoText.tabular(text.bodyMedium!);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Text(
              label,
              style: text.bodyMedium!.copyWith(color: c.textSecondary),
            ),
          ),
          const SizedBox(width: AdamaGoSpace.s12),
          Flexible(
            child: selectable
                ? SelectableText(value, style: valueStyle)
                : Text(value, style: valueStyle, textAlign: TextAlign.end),
          ),
        ],
      ),
    );
  }
}
