import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('Money.format', () {
    test('English and Afaan Oromo: "ETB 1,250.00"', () {
      expect(const Money(125000).format(), 'ETB 1,250.00');
      expect(const Money(125000).format(languageCode: 'om'), 'ETB 1,250.00');
    });

    test('Amharic: "1,250.00 ብር"', () {
      expect(const Money(125000).format(languageCode: 'am'), '1,250.00 ብር');
    });

    test('always two decimals, from integer santim', () {
      expect(const Money(0).format(), 'ETB 0.00');
      expect(const Money(5).format(), 'ETB 0.05');
      expect(const Money(99).format(), 'ETB 0.99');
      expect(const Money(100).format(), 'ETB 1.00');
      expect(const Money(112050).format(), 'ETB 1,120.50');
    });

    test('thousands grouping', () {
      expect(const Money(99999).format(), 'ETB 999.99');
      expect(const Money(100000).format(), 'ETB 1,000.00');
      expect(const Money(123456789).format(), 'ETB 1,234,567.89');
      expect(const Money(100000000000).format(), 'ETB 1,000,000,000.00');
    });

    test('negative amounts (discounts)', () {
      expect(const Money(-3000).format(), '-ETB 30.00');
      expect(const Money(-3000).format(languageCode: 'am'), '-30.00 ብር');
    });

    test('whole birr on browse cards drops only .00', () {
      expect(const Money(25000).format(wholeBirr: true), 'ETB 250');
      expect(const Money(25050).format(wholeBirr: true), 'ETB 250.50');
      expect(
        const Money(125000).format(languageCode: 'am', wholeBirr: true),
        '1,250 ብር',
      );
    });

    test('no floating point drift', () {
      // 0.1 + 0.2 style sums stay exact in santim.
      final sum = const Money(10) + const Money(20);
      expect(sum.format(), 'ETB 0.30');
      expect((const Money(33333) * 3).format(), 'ETB 999.99');
    });
  });

  test('arithmetic and equality', () {
    expect(const Money.birr(30), const Money(3000));
    expect(const Money(500) - const Money(800), const Money(-300));
    expect(-const Money(100), const Money(-100));
    expect(const Money(1).compareTo(const Money(2)), lessThan(0));
    expect(1250.santim, const Money(1250));
  });

  test('parseBirr reads amounts as typed', () {
    expect(parseBirr('1500'), const Money(150000));
    expect(parseBirr('1,500'), const Money(150000));
    expect(parseBirr(' 12.5 '), const Money(1250));
    expect(parseBirr('12.50'), const Money(1250));
    for (final wrong in ['', '15,50', '1.234', '-5', 'abc', '1,50,000']) {
      expect(parseBirr(wrong), isNull, reason: wrong);
    }
  });

  test('birrInput is read back as the same amount', () {
    for (final santim in [0, 5, 150050]) {
      expect(parseBirr(birrInput(Money(santim))), Money(santim));
    }
    expect(birrInput(const Money(150050)), '1500.50');
  });
}
