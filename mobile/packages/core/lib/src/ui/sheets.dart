import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../theme/adamago_tokens.dart';

/// Bottom sheet (Design Brief §3 "Feedback and overlays"): drag handle,
/// optional title, scrollable [body] and an optional sticky action at the
/// bottom (e.g. "Add to cart · ETB 240.00"). [full] opens it at full height.
Future<T?> showAgBottomSheet<T>({
  required BuildContext context,
  required Widget body,
  String? title,
  Widget? stickyAction,
  bool full = false,
}) {
  return showModalBottomSheet<T>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (context) {
      final c = AdamaGoColors.of(context);
      final height = MediaQuery.sizeOf(context).height;
      final t = title;
      final action = stickyAction;
      return Semantics(
        hint: context.l10n.sheetHandleLabel,
        child: ConstrainedBox(
          constraints: BoxConstraints(
            minHeight: full ? height * 0.9 : 0,
            maxHeight: height * 0.9,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (t != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(
                    AdamaGoSpace.s16,
                    0,
                    AdamaGoSpace.s16,
                    AdamaGoSpace.s8,
                  ),
                  child: Text(t, style: Theme.of(context).textTheme.titleLarge),
                ),
              Flexible(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AdamaGoSpace.s16,
                  ),
                  child: body,
                ),
              ),
              if (action != null)
                DecoratedBox(
                  decoration: BoxDecoration(
                    color: c.surface,
                    border: Border(top: BorderSide(color: c.border)),
                  ),
                  child: SafeArea(
                    top: false,
                    child: Padding(
                      padding: const EdgeInsets.all(AdamaGoSpace.s16),
                      child: action,
                    ),
                  ),
                ),
            ],
          ),
        ),
      );
    },
  );
}
