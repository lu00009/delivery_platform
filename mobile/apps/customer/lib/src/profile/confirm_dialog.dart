import 'package:core/core.dart';
import 'package:flutter/material.dart';

/// Asks before signing out or deleting something; true when confirmed.
Future<bool> confirmProfileAction(
  BuildContext context, {
  required String title,
  required String body,
  required String action,
  bool destructive = false,
}) async {
  final l = context.l10n;
  final answer = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(body),
      actions: [
        AgButton(
          label: l.commonCancel,
          variant: AgButtonVariant.tertiary,
          onPressed: () => Navigator.of(context).pop(false),
        ),
        AgButton(
          label: action,
          variant: destructive
              ? AgButtonVariant.destructive
              : AgButtonVariant.primary,
          onPressed: () => Navigator.of(context).pop(true),
        ),
      ],
    ),
  );
  return answer ?? false;
}
