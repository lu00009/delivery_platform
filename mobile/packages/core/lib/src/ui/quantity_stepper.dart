import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../theme/adamago_tokens.dart';
import 'icons.dart';

/// − quantity + with 48 dp targets. A null [onChanged] disables it.
class AgQuantityStepper extends StatelessWidget {
  const AgQuantityStepper({
    super.key,
    required this.value,
    required this.onChanged,
    this.min = 1,
    this.max = 50,
  });

  final int value;
  final ValueChanged<int>? onChanged;
  final int min;
  final int max;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final change = onChanged;
    return Semantics(
      container: true,
      label: l.quantityLabel,
      value: '$value',
      child: DecoratedBox(
        decoration: BoxDecoration(
          border: Border.all(color: c.border),
          borderRadius: AdamaGoRadius.inputAll,
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            IconButton(
              tooltip: l.quantityDecrease,
              onPressed: change == null || value <= min
                  ? null
                  : () => change(value - 1),
              icon: const Icon(AgIcons.minus),
            ),
            ConstrainedBox(
              constraints: const BoxConstraints(minWidth: 28),
              child: ExcludeSemantics(
                child: Text(
                  '$value',
                  textAlign: TextAlign.center,
                  style: AdamaGoText.tabular(
                    Theme.of(context).textTheme.titleMedium!,
                  ),
                ),
              ),
            ),
            IconButton(
              tooltip: l.quantityIncrease,
              onPressed: change == null || value >= max
                  ? null
                  : () => change(value + 1),
              icon: const Icon(AgIcons.plus),
            ),
          ],
        ),
      ),
    );
  }
}
