import 'package:flutter/material.dart';

import '../l10n/gen/core_localizations.dart';
import '../l10n/localization.dart';
import '../models/enums.dart';
import '../theme/adamago_tokens.dart';
import 'icons.dart';

/// Filter / choice / category chip. Selected: `brand-soft` fill, `text`
/// label and a check (orange on `brand-soft` fails contrast in light mode).
class AgChip extends StatelessWidget {
  const AgChip({
    super.key,
    required this.label,
    required this.selected,
    required this.onSelected,
    this.icon,
  });

  final String label;
  final bool selected;
  final ValueChanged<bool>? onSelected;

  /// Category icon, e.g. [categoryIcon].
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return FilterChip(
      label: Text(label),
      selected: selected,
      onSelected: onSelected,
      showCheckmark: icon == null,
      avatar: icon == null
          ? null
          : Icon(icon, size: 18, color: selected ? c.text : c.brand),
      materialTapTargetSize: MaterialTapTargetSize.padded,
      padding: const EdgeInsets.symmetric(horizontal: AdamaGoSpace.s8),
    );
  }
}

/// Category icons (Design Brief: bowl for food, basket for groceries, pill
/// for pharmacy; never a red cross).
IconData categoryIcon(MerchantCategory category) => switch (category) {
  MerchantCategory.food => AgIcons.bowlFood,
  MerchantCategory.groceryShop => AgIcons.basket,
  MerchantCategory.pharmacy => AgIcons.pill,
  MerchantCategory.unknown => AgIcons.storefront,
};

enum StatusTone { neutral, info, success, warning, error }

/// Small label with an icon and a tone color, e.g. "Open", "Delivered".
/// Color is never the only signal: there is always an icon and text.
class AgStatusPill extends StatelessWidget {
  const AgStatusPill({
    super.key,
    required this.label,
    required this.icon,
    required this.tone,
  });

  /// Order status pill.
  factory AgStatusPill.order(BuildContext context, OrderStatus status) {
    final (label, icon, tone) = orderStatusStyle(context.l10n, status);
    return AgStatusPill(label: label, icon: icon, tone: tone);
  }

  final String label;
  final IconData icon;
  final StatusTone tone;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final color = toneColor(c, tone);
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AdamaGoSpace.s8,
        vertical: AdamaGoSpace.s4,
      ),
      decoration: BoxDecoration(
        color: c.surface,
        borderRadius: AdamaGoRadius.chipAll,
        border: Border.all(color: color),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: color),
          const SizedBox(width: AdamaGoSpace.s4),
          Flexible(
            child: Text(
              label,
              style: Theme.of(context).textTheme.labelSmall!
                  .copyWith(color: color),
            ),
          ),
        ],
      ),
    );
  }
}

Color toneColor(AdamaGoColors c, StatusTone tone) => switch (tone) {
  StatusTone.neutral => c.textSecondary,
  StatusTone.info => c.info,
  StatusTone.success => c.success,
  StatusTone.warning => c.warning,
  StatusTone.error => c.error,
};

(String, IconData, StatusTone) orderStatusStyle(
  CoreLocalizations l,
  OrderStatus status,
) => switch (status) {
  OrderStatus.pendingPayment => (
    l.orderStatusPendingPayment,
    AgIcons.hourglass,
    StatusTone.warning,
  ),
  OrderStatus.paymentConfirmed => (
    l.orderStatusPaymentConfirmed,
    AgIcons.creditCard,
    StatusTone.success,
  ),
  OrderStatus.accepted => (
    l.orderStatusAccepted,
    AgIcons.check,
    StatusTone.info,
  ),
  OrderStatus.preparing => (
    l.orderStatusPreparing,
    AgIcons.cookingPot,
    StatusTone.info,
  ),
  OrderStatus.readyForPickup => (
    l.orderStatusReadyForPickup,
    AgIcons.package,
    StatusTone.info,
  ),
  OrderStatus.courierAssigned => (
    l.orderStatusCourierAssigned,
    AgIcons.motorcycle,
    StatusTone.info,
  ),
  OrderStatus.pickedUp => (
    l.orderStatusPickedUp,
    AgIcons.handbagSimple,
    StatusTone.info,
  ),
  OrderStatus.onTheWay => (
    l.orderStatusOnTheWay,
    AgIcons.motorcycle,
    StatusTone.info,
  ),
  OrderStatus.delivered => (
    l.orderStatusDelivered,
    AgIcons.checkCircle,
    StatusTone.success,
  ),
  OrderStatus.cancelled => (
    l.orderStatusCancelled,
    AgIcons.xCircle,
    StatusTone.error,
  ),
  OrderStatus.rejected => (
    l.orderStatusRejected,
    AgIcons.xCircle,
    StatusTone.error,
  ),
  OrderStatus.failed => (
    l.orderStatusFailed,
    AgIcons.warningCircle,
    StatusTone.error,
  ),
  OrderStatus.unknown => (
    l.orderStatusUnknown,
    AgIcons.arrowClockwise,
    StatusTone.neutral,
  ),
};
