import 'package:flutter/services.dart';

/// Ethiopian mobile numbers, with the same rules as the API
/// (`backend/app/core/phone.py`): `09…`/`07…` national, `+2519…`/`+2517…`
/// E.164, or E.164 without the `+`. The UI also accepts spaces, dashes and
/// the 9 digits after `+251` (`911223344`).
abstract final class EthiopianPhone {
  static final RegExp _mobile = RegExp(r'^(?:\+?251|0)?([79][0-9]{8})$');

  /// `+2519xxxxxxxx` / `+2517xxxxxxxx`, or null if [raw] is not a valid
  /// Ethiopian mobile number.
  static String? normalize(String raw) {
    final compact = raw.replaceAll(RegExp(r'[\s\-().]'), '');
    final match = _mobile.firstMatch(compact);
    return match == null ? null : '+251${match.group(1)}';
  }

  static bool isValid(String raw) => normalize(raw) != null;

  /// Display format: `09 11 22 33 44`. Returns [raw] unchanged if invalid.
  static String format(String raw) {
    final e164 = normalize(raw);
    if (e164 == null) {
      return raw;
    }
    final national = '0${e164.substring(4)}';
    return '${national.substring(0, 2)} ${national.substring(2, 4)} '
        '${national.substring(4, 6)} ${national.substring(6, 8)} '
        '${national.substring(8, 10)}';
  }
}

/// Validation result of a phone field.
enum PhoneError { empty, invalid }

PhoneError? validatePhone(String? value) {
  final v = value?.trim() ?? '';
  if (v.isEmpty) {
    return PhoneError.empty;
  }
  return EthiopianPhone.isValid(v) ? null : PhoneError.invalid;
}

/// Formats as the user types: digits only, grouped `09 11 22 33 44`
/// (10 digits max; 9 if the user starts without the 0).
class EthiopianPhoneInputFormatter extends TextInputFormatter {
  @override
  TextEditingValue formatEditUpdate(
    TextEditingValue oldValue,
    TextEditingValue newValue,
  ) {
    var digits = newValue.text.replaceAll(RegExp(r'\D'), '');
    final max = digits.startsWith('0') ? 10 : 9;
    if (digits.length > max) {
      digits = digits.substring(0, max);
    }
    final groups = digits.startsWith('0')
        ? const [2, 2, 2, 2, 2]
        : const [1, 2, 2, 2, 2];
    final out = StringBuffer();
    var i = 0;
    for (final size in groups) {
      if (i >= digits.length) {
        break;
      }
      if (i > 0) {
        out.write(' ');
      }
      final end = (i + size).clamp(0, digits.length);
      out.write(digits.substring(i, end));
      i = end;
    }
    final text = out.toString();
    return TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
  }
}
