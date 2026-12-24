import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../theme/adamago_tokens.dart';
import 'buttons.dart';
import 'icons.dart';

/// Bottom sheet (Design Brief §3 "Feedback and overlays"): drag handle,
/// optional title, scrollable [body] and an optional sticky action at the
/// bottom (e.g. "Add to cart · ETB 240.00"). [full] opens it at full height.
///
/// [hero] (a photo) runs to the edges at the top and scrolls with [body]; the
/// sheet then has a round close button instead of the handle.
Future<T?> showAgBottomSheet<T>({
  required BuildContext context,
  required Widget body,
  String? title,
  Widget? stickyAction,
  Widget? hero,
  bool full = false,
}) {
  return showModalBottomSheet<T>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: hero == null,
    clipBehavior: Clip.antiAlias,
    backgroundColor: hero == null ? null : AdamaGoColors.of(context).bg,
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
          child: Stack(
            children: [
              Column(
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
                      child: Text(
                        t,
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                    ),
                  Flexible(
                    child: SingleChildScrollView(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (hero != null) ...[
                            hero,
                            const SizedBox(height: AdamaGoSpace.s16),
                          ],
                          Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: AdamaGoSpace.s16,
                            ),
                            child: body,
                          ),
                        ],
                      ),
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
              if (hero != null)
                PositionedDirectional(
                  top: AdamaGoSpace.s12,
                  end: AdamaGoSpace.s12,
                  child: AgRoundButton(
                    icon: AgIcons.x,
                    tooltip: MaterialLocalizations.of(context)
                        .closeButtonTooltip,
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ),
            ],
          ),
        ),
      );
    },
  );
}
