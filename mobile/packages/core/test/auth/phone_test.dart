import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('EthiopianPhone.normalize (same rules as the API)', () {
    test('accepts national, E.164 and E.164 without +', () {
      expect(EthiopianPhone.normalize('0911223344'), '+251911223344');
      expect(EthiopianPhone.normalize('0711223344'), '+251711223344');
      expect(EthiopianPhone.normalize('+251911223344'), '+251911223344');
      expect(EthiopianPhone.normalize('251711223344'), '+251711223344');
    });

    test('accepts spaces, dashes and the 9 digits after +251', () {
      expect(EthiopianPhone.normalize(' 09 11 22 33 44 '), '+251911223344');
      expect(EthiopianPhone.normalize('091-122-3344'), '+251911223344');
      expect(EthiopianPhone.normalize('911223344'), '+251911223344');
      expect(EthiopianPhone.normalize('+251 91 122 3344'), '+251911223344');
    });

    test('rejects anything else', () {
      for (final bad in [
        '',
        '0811223344', // not 9/7
        '091122334', // too short
        '09112233445', // too long
        '+252911223344', // other country
        '+2510911223344',
        '0911abc344',
        '11223344',
        '+1 911 223 3445',
      ]) {
        expect(EthiopianPhone.normalize(bad), isNull, reason: bad);
      }
    });
  });

  test('validatePhone', () {
    expect(validatePhone(null), PhoneError.empty);
    expect(validatePhone('  '), PhoneError.empty);
    expect(validatePhone('0811223344'), PhoneError.invalid);
    expect(validatePhone('0911223344'), isNull);
  });

  test('format for display: 09 11 22 33 44', () {
    expect(EthiopianPhone.format('+251911223344'), '09 11 22 33 44');
    expect(EthiopianPhone.format('0711223344'), '07 11 22 33 44');
    expect(EthiopianPhone.format('nonsense'), 'nonsense');
  });

  group('EthiopianPhoneInputFormatter', () {
    String typed(String text) => EthiopianPhoneInputFormatter()
        .formatEditUpdate(TextEditingValue.empty, TextEditingValue(text: text))
        .text;

    test('groups as you type', () {
      expect(typed('09'), '09');
      expect(typed('0911'), '09 11');
      expect(typed('0911223344'), '09 11 22 33 44');
      expect(typed('911223344'), '9 11 22 33 44');
    });

    test('drops non-digits and extra digits', () {
      expect(typed('09-11 22a33 44'), '09 11 22 33 44');
      expect(typed('091122334455'), '09 11 22 33 44');
      expect(typed('9112233445'), '9 11 22 33 44');
    });
  });
}
