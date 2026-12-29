import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../models/money.dart';
import '../theme/adamago_tokens.dart';
import 'large_text.dart';
import 'money_text.dart';

enum AgButtonVariant {
  /// Filled `action`: the single most important action on a screen.
  primary,

  /// Neutral outline: everything that is not the main action.
  secondary,

  /// Text only.
  tertiary,

  /// Filled `error`, for destructive confirmations.
  destructive,
}

enum AgButtonSize {
  /// 48 dp.
  regular(48),

  /// 52 dp: the checkout Pay button.
  pay(52),

  /// 64 dp, full width: courier primary actions.
  large(64);

  const AgButtonSize(this.height);
  final double height;
}

/// Button from the Design Brief §3 "Actions".
///
/// [loading] swaps the label for a spinner and keeps the width; a null
/// [onPressed] disables it (the theme fades it to 40 %).
class AgButton extends StatelessWidget {
  const AgButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.variant = AgButtonVariant.primary,
    this.size = AgButtonSize.regular,
    this.icon,
    this.loading = false,
    this.expand = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final AgButtonVariant variant;
  final AgButtonSize size;
  final IconData? icon;
  final bool loading;

  /// Full width. Always true for [AgButtonSize.large].
  final bool expand;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final fullWidth = expand || size == AgButtonSize.large;
    final minimum = Size(fullWidth ? double.infinity : 64, size.height);
    final textStyle = size == AgButtonSize.large
        ? AdamaGoText.heading2
        : AdamaGoText.title;

    final spinnerColor = switch (variant) {
      AgButtonVariant.primary || AgButtonVariant.destructive => c.onAction,
      _ => c.action,
    };
    final content = Stack(
      alignment: Alignment.center,
      children: [
        Opacity(
          opacity: loading ? 0 : 1,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (icon != null) ...[
                Icon(icon, size: 20),
                const SizedBox(width: AdamaGoSpace.s8),
              ],
              Flexible(child: Text(label, textAlign: TextAlign.center)),
            ],
          ),
        ),
        if (loading)
          SizedBox.square(
            dimension: 20,
            child: CircularProgressIndicator(
              strokeWidth: 2.5,
              color: spinnerColor,
            ),
          ),
      ],
    );

    final pressed = loading ? null : onPressed;
    final style = ButtonStyle(
      minimumSize: WidgetStatePropertyAll(minimum),
      textStyle: WidgetStatePropertyAll(textStyle),
    );
    final Widget button = switch (variant) {
      AgButtonVariant.primary => FilledButton(
        onPressed: pressed,
        style: style,
        child: content,
      ),
      AgButtonVariant.destructive => FilledButton(
        onPressed: pressed,
        style: style.copyWith(
          backgroundColor: WidgetStateProperty.resolveWith(
            (states) => states.contains(WidgetState.disabled)
                ? c.error.withValues(alpha: 0.4)
                : c.error,
          ),
          foregroundColor: WidgetStatePropertyAll(c.onAction),
        ),
        child: content,
      ),
      AgButtonVariant.secondary => OutlinedButton(
        onPressed: pressed,
        style: style,
        child: content,
      ),
      AgButtonVariant.tertiary => TextButton(
        onPressed: pressed,
        style: style,
        child: content,
      ),
    };
    return Semantics(
      button: true,
      enabled: pressed != null,
      label: loading ? context.l10n.commonLoading : null,
      child: button,
    );
  }
}

/// Two answers side by side, e.g. Decline and Accept, in equal halves so no
/// label breaks. With large text they go one under the other, [primary] first.
class AgAnswerButtons extends StatelessWidget {
  const AgAnswerButtons({
    super.key,
    required this.primary,
    required this.secondary,
  });

  final Widget primary;
  final Widget secondary;

  @override
  Widget build(BuildContext context) => hasLargeText(context)
      ? Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: AdamaGoSpace.s8,
          children: [primary, secondary],
        )
      : Row(
          spacing: AdamaGoSpace.s12,
          children: [
            Expanded(child: secondary),
            Expanded(child: primary),
          ],
        );
}

/// The floating bar at the bottom of a screen: what it does on one side, the
/// amount (or the next step) on the other, e.g. "Checkout … ETB 1,000.00".
class AgActionBar extends StatelessWidget {
  const AgActionBar({
    super.key,
    required this.label,
    required this.trailing,
    required this.onPressed,
    this.icon,
  });

  final String label;
  final String trailing;
  final VoidCallback? onPressed;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final i = icon;
    final style = AdamaGoText.tabular(AdamaGoText.title);
    const shape = RoundedRectangleBorder(borderRadius: AdamaGoRadius.buttonAll);
    final floats =
        onPressed != null && Theme.of(context).brightness == Brightness.light;
    return DecoratedBox(
      decoration: ShapeDecoration(
        shape: shape,
        shadows: floats ? AdamaGoShadow.float : null,
      ),
      child: FilledButton(
        onPressed: onPressed,
        style: const ButtonStyle(
          minimumSize: WidgetStatePropertyAll(Size(double.infinity, 56)),
          padding: WidgetStatePropertyAll(
            EdgeInsets.symmetric(
              horizontal: AdamaGoSpace.s16,
              vertical: AdamaGoSpace.s12,
            ),
          ),
          shape: WidgetStatePropertyAll(shape),
        ),
        child: Row(
          children: [
            if (i != null) ...[
              Icon(i, size: 24),
              const SizedBox(width: AdamaGoSpace.s8),
            ],
            Expanded(
              child: Wrap(
                alignment: WrapAlignment.spaceBetween,
                spacing: AdamaGoSpace.s12,
                children: [
                  Text(label, style: style),
                  Text(trailing, style: style),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A round 48 dp icon button on the card color, e.g. Back over a cover or
/// "+" on a product.
class AgRoundButton extends StatelessWidget {
  const AgRoundButton({
    super.key,
    required this.icon,
    required this.tooltip,
    required this.onPressed,
    this.compact = false,
  });

  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;

  /// Drawn at 36 dp, e.g. on a picture. The tap area stays 48 dp.
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return IconButton(
      tooltip: tooltip,
      onPressed: onPressed,
      icon: Icon(icon, size: compact ? 20 : null),
      style: IconButton.styleFrom(
        fixedSize: Size.square(compact ? 36 : 48),
        minimumSize: compact ? const Size.square(36) : null,
        padding: compact ? EdgeInsets.zero : null,
        tapTargetSize: MaterialTapTargetSize.padded,
        foregroundColor: compact ? c.action : c.text,
        backgroundColor: c.surface,
        disabledForegroundColor: c.text.withValues(alpha: 0.4),
        disabledBackgroundColor: c.surface,
        side: BorderSide(color: compact ? c.borderStrong : c.border),
        shape: const CircleBorder(),
      ),
    );
  }
}

/// Checkout Pay button: "Pay ETB 1,120.00". When [disabledReason] is set,
/// the button is disabled and the reason shows under it.
class AgPayButton extends StatelessWidget {
  const AgPayButton({
    super.key,
    required this.amount,
    required this.onPressed,
    this.loading = false,
    this.disabledReason,
  });

  final Money amount;
  final VoidCallback? onPressed;
  final bool loading;
  final String? disabledReason;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final reason = disabledReason;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AgButton(
          label: context.l10n.payButton(formatMoney(context, amount)),
          onPressed: reason == null ? onPressed : null,
          size: AgButtonSize.pay,
          loading: loading,
          expand: true,
        ),
        if (reason != null) ...[
          const SizedBox(height: AdamaGoSpace.s8),
          Text(
            reason,
            textAlign: TextAlign.center,
            style: AdamaGoText.bodySmall.copyWith(color: c.textSecondary),
          ),
        ],
      ],
    );
  }
}
