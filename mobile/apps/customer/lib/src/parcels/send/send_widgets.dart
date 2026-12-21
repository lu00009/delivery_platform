import 'package:core/core.dart';
import 'package:flutter/material.dart';

import 'send_controller.dart';

/// A titled group of fields in a step.
class SendSection extends StatelessWidget {
  const SendSection({super.key, required this.title, required this.children});

  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: AdamaGoSpace.s24),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Text(title, style: Theme.of(context).textTheme.titleMedium),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        for (final (i, child) in children.indexed) ...[
          if (i > 0) const SizedBox(height: AdamaGoSpace.s12),
          child,
        ],
      ],
    ),
  );
}

/// A selectable card: the action border and a filled check when selected.
class ChoiceCard extends StatelessWidget {
  const ChoiceCard({
    super.key,
    required this.selected,
    required this.onTap,
    required this.icon,
    required this.title,
    this.subtitle,
    this.trailing,
  });

  final bool selected;
  final VoidCallback? onTap;
  final IconData icon;
  final String title;
  final String? subtitle;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final sub = subtitle;
    return Semantics(
      selected: selected,
      button: true,
      child: AgCard(
        highlighted: selected,
        onTap: onTap,
        padding: const EdgeInsets.all(AdamaGoSpace.s12),
        child: Row(
          children: [
            Icon(icon, size: 28, color: selected ? c.action : c.brand),
            const SizedBox(width: AdamaGoSpace.s12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: text.titleSmall),
                  if (sub != null && sub.isNotEmpty)
                    Text(
                      sub,
                      style: text.bodySmall!.copyWith(color: c.textSecondary),
                    ),
                ],
              ),
            ),
            ?trailing,
            const SizedBox(width: AdamaGoSpace.s8),
            Icon(
              selected ? AgIcons.checkCircle : AgIcons.caretRight,
              color: selected ? c.action : c.textSecondary,
            ),
          ],
        ),
      ),
    );
  }
}

/// An Ethiopian mobile number field with its own [label] (`AgPhoneField`
/// always says "Phone number").
class SendPhoneField extends StatelessWidget {
  const SendPhoneField({
    super.key,
    required this.label,
    required this.controller,
    required this.onChanged,
    this.error,
    this.helper,
    this.suffix,
  });

  final String label;
  final TextEditingController controller;
  final ValueChanged<String> onChanged;
  final String? error;
  final String? helper;
  final Widget? suffix;

  @override
  Widget build(BuildContext context) => AgTextField(
    label: label,
    controller: controller,
    hint: context.l10n.authPhoneHint,
    error: error,
    helper: helper,
    prefixText: '+251  ',
    keyboardType: TextInputType.phone,
    textInputAction: TextInputAction.next,
    autofillHints: const [AutofillHints.telephoneNumberNational],
    inputFormatters: [EthiopianPhoneInputFormatter()],
    onChanged: onChanged,
    suffix: suffix,
  );
}

/// A message under a group that has no field of its own (a pin, a size).
class GroupError extends StatelessWidget {
  const GroupError(this.message, {super.key});

  final String message;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return Semantics(
      liveRegion: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Icon(AgIcons.warningCircle, size: 16, color: c.error),
          ),
          const SizedBox(width: AdamaGoSpace.s4),
          Expanded(
            child: Text(
              message,
              style: Theme.of(context).textTheme.bodySmall!
                  .copyWith(color: c.error),
            ),
          ),
        ],
      ),
    );
  }
}

/// The words for a phone field's [error].
String? phoneErrorText(CoreLocalizations l, FieldError? error) =>
    switch (error) {
      null => null,
      FieldError.required => l.parcelPhoneRequired,
      FieldError.recipientIsSender => l.errorRecipientIsSender,
      _ => l.errorInvalidPhone,
    };

/// Sets [controller]'s text when it differs (keeps the cursor otherwise).
void syncText(TextEditingController controller, String value) {
  if (controller.text != value) {
    controller.value = TextEditingValue(
      text: value,
      selection: TextSelection.collapsed(offset: value.length),
    );
  }
}
