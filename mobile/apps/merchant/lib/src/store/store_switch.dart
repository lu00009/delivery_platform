import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'store_providers.dart';

/// "Open / Closed" with a switch. Closing asks first; a failed change keeps
/// the switch where it was and says so.
class StoreOpenSwitch extends ConsumerWidget {
  const StoreOpenSwitch({super.key});

  Future<void> _set(BuildContext context, WidgetRef ref, bool open) async {
    final l = context.l10n;
    if (!open) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(l.storeCloseTitle),
          content: Text(l.storeCloseBody),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(l.commonCancel),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(l.storeCloseConfirm),
            ),
          ],
        ),
      );
      if (confirmed != true) {
        return;
      }
    }
    try {
      await ref.read(storeOpenProvider.notifier).set(open: open);
    } on AppFailure catch (f) {
      rootScaffoldMessengerKey.currentState?.showSnackBar(
        SnackBar(
          content: Text(
            f is ServerFailure ? f.message(l) : l.storeSwitchFailed,
          ),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final state = ref.watch(storeOpenProvider);
    final color = state.isOpen ? c.success : c.textSecondary;
    return Semantics(
      label: state.isOpen ? l.storeOpenHint : l.storeClosedHint,
      child: Padding(
        padding: const EdgeInsets.only(right: AdamaGoSpace.s8),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              state.isOpen ? l.storeIsOpen : l.storeIsClosed,
              style: AdamaGoText.title.copyWith(color: color),
            ),
            const SizedBox(width: AdamaGoSpace.s4),
            if (state.saving)
              const Padding(
                padding: EdgeInsets.all(AdamaGoSpace.s12),
                child: SizedBox.square(
                  dimension: 24,
                  child: CircularProgressIndicator(strokeWidth: 2.5),
                ),
              )
            else
              Switch(
                value: state.isOpen,
                onChanged: (open) => _set(context, ref, open),
              ),
          ],
        ),
      ),
    );
  }
}
