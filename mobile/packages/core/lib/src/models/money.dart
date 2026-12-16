import 'package:flutter/foundation.dart';

/// An amount in santim (1 ETB = 100 santim), as the API sends it
/// (`*_santim` integer fields). Never a double.
@immutable
class Money implements Comparable<Money> {
  const Money(this.santim);

  const Money.zero() : santim = 0;

  /// From whole birr, e.g. `Money.birr(30)` is 3,000 santim.
  const Money.birr(int birr) : santim = birr * 100;

  final int santim;

  Money operator +(Money other) => Money(santim + other.santim);
  Money operator -(Money other) => Money(santim - other.santim);
  Money operator *(int quantity) => Money(santim * quantity);
  Money operator -() => Money(-santim);

  bool get isZero => santim == 0;
  bool get isNegative => santim < 0;

  /// Formats for display:
  ///
  /// - English and Afaan Oromo (`en`, `om`): `ETB 1,250.00`;
  /// - Amharic (`am`): `1,250.00 ብር`;
  /// - negative amounts get a leading minus: `-ETB 30.00`.
  ///
  /// Western digits always. [wholeBirr] drops `.00` on exact birr amounts
  /// (browse cards only; checkout, receipts and earnings keep 2 decimals).
  String format({String languageCode = 'en', bool wholeBirr = false}) {
    final abs = santim.abs();
    final birr = abs ~/ 100;
    final cents = abs % 100;
    final number = (wholeBirr && cents == 0)
        ? _group(birr)
        : '${_group(birr)}.${cents.toString().padLeft(2, '0')}';
    final sign = santim < 0 ? '-' : '';
    return languageCode == 'am' ? '$sign$number ብር' : '${sign}ETB $number';
  }

  static String _group(int value) {
    final digits = value.toString();
    final out = StringBuffer();
    for (var i = 0; i < digits.length; i++) {
      if (i > 0 && (digits.length - i) % 3 == 0) {
        out.write(',');
      }
      out.write(digits[i]);
    }
    return out.toString();
  }

  @override
  int compareTo(Money other) => santim.compareTo(other.santim);

  @override
  bool operator ==(Object other) => other is Money && other.santim == santim;

  @override
  int get hashCode => santim.hashCode;

  @override
  String toString() => 'Money($santim santim)';
}

/// `int` santim JSON fields as [Money].
extension SantimToMoney on int {
  Money get santim => Money(this);
}
