import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../auth/phone.dart';
import '../l10n/localization.dart';
import '../theme/adamago_tokens.dart';
import 'icons.dart';

/// Text field from the Design Brief §3 "Inputs": the label is always visible
/// above the field (never placeholder-only); helper or error text below, the
/// error with an icon.
class AgTextField extends StatelessWidget {
  const AgTextField({
    super.key,
    required this.label,
    this.controller,
    this.hint,
    this.helper,
    this.error,
    this.success = false,
    this.prefixText,
    this.prefixIcon,
    this.suffix,
    this.keyboardType,
    this.textInputAction,
    this.inputFormatters,
    this.autofillHints,
    this.onChanged,
    this.onSubmitted,
    this.enabled = true,
    this.readOnly = false,
    this.maxLines = 1,
    this.maxLength,
    this.autofocus = false,
  });

  final String label;
  final TextEditingController? controller;
  final String? hint;
  final String? helper;
  final String? error;
  final bool success;
  final String? prefixText;
  final IconData? prefixIcon;
  final Widget? suffix;
  final TextInputType? keyboardType;
  final TextInputAction? textInputAction;
  final List<TextInputFormatter>? inputFormatters;
  final Iterable<String>? autofillHints;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final bool enabled;
  final bool readOnly;
  final int maxLines;

  /// Characters allowed (the API's limit); shows a counter.
  final int? maxLength;
  final bool autofocus;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final err = error;
    return _Labelled(
      label: label,
      helper: helper,
      error: err,
      child: TextField(
        controller: controller,
        enabled: enabled,
        readOnly: readOnly,
        autofocus: autofocus,
        maxLines: maxLines,
        minLines: maxLines > 1 ? 3 : 1,
        maxLength: maxLength,
        keyboardType: keyboardType,
        textInputAction: textInputAction,
        inputFormatters: inputFormatters,
        autofillHints: autofillHints,
        onChanged: onChanged,
        onSubmitted: onSubmitted,
        style: text.bodyLarge,
        decoration: InputDecoration(
          hintText: hint,
          prefixText: prefixText,
          prefixStyle: AdamaGoText.tabular(text.bodyLarge!)
              .copyWith(color: c.textSecondary),
          prefixIcon: prefixIcon == null
              ? null
              : Icon(prefixIcon, color: c.textSecondary),
          suffixIcon:
              suffix ??
              (success
                  ? Icon(AgIcons.checkCircle, color: c.success)
                  : err != null
                  ? Icon(AgIcons.warningCircle, color: c.error)
                  : null),
          // Error text is drawn below (with an icon), not by InputDecoration,
          // but the red border still needs the error state.
          errorText: err == null ? null : '',
          errorStyle: const TextStyle(height: 0, fontSize: 0),
        ),
      ),
    );
  }
}

/// The label above a field and the helper or error text below it.
class _Labelled extends StatelessWidget {
  const _Labelled({
    required this.label,
    required this.helper,
    required this.error,
    required this.child,
  });

  final String label;
  final String? helper;
  final String? error;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final err = error;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          label,
          style: AdamaGoText.withWeight(
            text.bodySmall!,
            FontWeight.w600,
          ).copyWith(color: c.text),
        ),
        const SizedBox(height: AdamaGoSpace.s8),
        child,
        if (err != null || helper != null) ...[
          const SizedBox(height: AdamaGoSpace.s4),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (err != null) ...[
                Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Icon(AgIcons.warningCircle, size: 16, color: c.error),
                ),
                const SizedBox(width: AdamaGoSpace.s4),
              ],
              Expanded(
                child: Text(
                  err ?? helper!,
                  style: text.bodySmall!.copyWith(
                    color: err != null ? c.error : c.textSecondary,
                  ),
                ),
              ),
            ],
          ),
        ],
      ],
    );
  }
}

/// One of [options], chosen from a menu, in the look of [AgTextField].
class AgSelectField extends StatelessWidget {
  const AgSelectField({
    super.key,
    required this.label,
    required this.options,
    required this.value,
    required this.onChanged,
    this.hint,
    this.error,
  });

  final String label;
  final List<String> options;

  /// Null until one is chosen.
  final String? value;
  final ValueChanged<String> onChanged;
  final String? hint;
  final String? error;

  @override
  Widget build(BuildContext context) => _Labelled(
    label: label,
    helper: null,
    error: error,
    child: DropdownButtonFormField<String>(
      initialValue: value,
      isExpanded: true,
      style: Theme.of(context).textTheme.bodyLarge,
      decoration: InputDecoration(
        hintText: hint,
        errorText: error == null ? null : '',
        errorStyle: const TextStyle(height: 0, fontSize: 0),
      ),
      items: [
        for (final option in options)
          DropdownMenuItem(
            value: option,
            child: Text(option, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: (option) {
        if (option != null) {
          onChanged(option);
        }
      },
    ),
  );
}

/// Ethiopian phone field: `+251` prefix, accepts `09…`/`07…` or the 9 digits
/// after +251, formats as you type (`09 11 22 33 44`).
class AgPhoneField extends StatelessWidget {
  const AgPhoneField({
    super.key,
    required this.controller,
    this.error,
    this.onSubmitted,
    this.autofocus = false,
  });

  final TextEditingController controller;
  final String? error;
  final ValueChanged<String>? onSubmitted;
  final bool autofocus;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AgTextField(
      label: l.authPhoneLabel,
      controller: controller,
      hint: l.authPhoneHint,
      error: error,
      prefixText: '+251  ',
      keyboardType: TextInputType.phone,
      textInputAction: TextInputAction.done,
      autofillHints: const [AutofillHints.telephoneNumberNational],
      inputFormatters: [EthiopianPhoneInputFormatter()],
      onSubmitted: onSubmitted,
      autofocus: autofocus,
    );
  }
}

/// OTP boxes (6 for sign-in, 4 for the delivery code). One hidden text field
/// takes the input, so paste and SMS autofill (`oneTimeCode`) work; the boxes
/// only draw it. [error] shakes the boxes once (not with Reduce Motion).
class AgOtpInput extends StatefulWidget {
  const AgOtpInput({
    super.key,
    required this.controller,
    this.length = 6,
    this.error,
    this.onCompleted,
    this.autofocus = true,
    this.enabled = true,
  });

  final TextEditingController controller;
  final int length;
  final String? error;
  final ValueChanged<String>? onCompleted;
  final bool autofocus;
  final bool enabled;

  @override
  State<AgOtpInput> createState() => _AgOtpInputState();
}

class _AgOtpInputState extends State<AgOtpInput>
    with SingleTickerProviderStateMixin {
  final _focus = FocusNode();
  late final AnimationController _shake = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 400),
  );

  @override
  void initState() {
    super.initState();
    widget.controller.addListener(_changed);
    _focus.addListener(_changed);
  }

  @override
  void didUpdateWidget(AgOtpInput old) {
    super.didUpdateWidget(old);
    if (old.controller != widget.controller) {
      old.controller.removeListener(_changed);
      widget.controller.addListener(_changed);
    }
    if (widget.error != null && widget.error != old.error) {
      final reduceMotion =
          MediaQuery.maybeDisableAnimationsOf(context) ?? false;
      if (!reduceMotion) {
        _shake.forward(from: 0);
      }
    }
  }

  @override
  void dispose() {
    widget.controller.removeListener(_changed);
    _focus.dispose();
    _shake.dispose();
    super.dispose();
  }

  String? _completed;

  void _changed() {
    setState(() {});
    final text = widget.controller.text;
    if (text.length == widget.length && text != _completed) {
      _completed = text;
      widget.onCompleted?.call(text);
    } else if (text.length < widget.length) {
      _completed = null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = widget.controller.text;
    final err = widget.error;

    final boxes = Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        for (var i = 0; i < widget.length; i++) ...[
          if (i > 0) const SizedBox(width: AdamaGoSpace.s8),
          _Box(
            digit: i < text.length ? text[i] : '',
            active:
                _focus.hasFocus &&
                (i == text.length ||
                    (i == widget.length - 1 && text.length == widget.length)),
            error: err != null,
            colors: c,
          ),
        ],
      ],
    );

    return Semantics(
      label: l.authCodeLabel,
      value: l.otpDigitsEntered(text.length, widget.length),
      textField: true,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: widget.enabled ? _focus.requestFocus : null,
            child: Stack(
              alignment: Alignment.center,
              children: [
                AnimatedBuilder(
                  animation: _shake,
                  builder: (context, child) => Transform.translate(
                    offset: Offset(
                      math.sin(_shake.value * math.pi * 6) *
                          8 *
                          (1 - _shake.value),
                      0,
                    ),
                    child: child,
                  ),
                  child: ExcludeSemantics(child: boxes),
                ),
                // The real input: invisible, on top, so taps and paste reach it.
                Positioned.fill(
                  child: Opacity(
                    opacity: 0,
                    child: TextField(
                      controller: widget.controller,
                      focusNode: _focus,
                      enabled: widget.enabled,
                      autofocus: widget.autofocus,
                      keyboardType: TextInputType.number,
                      autofillHints: const [AutofillHints.oneTimeCode],
                      inputFormatters: [
                        FilteringTextInputFormatter.digitsOnly,
                        LengthLimitingTextInputFormatter(widget.length),
                      ],
                      showCursor: false,
                      enableInteractiveSelection: true,
                      decoration: const InputDecoration(
                        border: InputBorder.none,
                        enabledBorder: InputBorder.none,
                        focusedBorder: InputBorder.none,
                        filled: false,
                        counterText: '',
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
          if (err != null) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(AgIcons.warningCircle, size: 16, color: c.error),
                const SizedBox(width: AdamaGoSpace.s4),
                Flexible(
                  child: Text(
                    err,
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.bodySmall!
                        .copyWith(color: c.error),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _Box extends StatelessWidget {
  const _Box({
    required this.digit,
    required this.active,
    required this.error,
    required this.colors,
  });

  final String digit;
  final bool active;
  final bool error;
  final AdamaGoColors colors;

  @override
  Widget build(BuildContext context) {
    final borderColor = error
        ? colors.error
        : active
        ? colors.action
        : colors.border;
    return AnimatedContainer(
      duration: const Duration(milliseconds: 120),
      width: 48,
      height: 56,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: AdamaGoRadius.inputAll,
        border: Border.all(color: borderColor, width: active || error ? 2 : 1),
      ),
      child: Text(
        digit,
        style: AdamaGoText.tabular(AdamaGoText.heading1)
            .copyWith(color: colors.text),
      ),
    );
  }
}
