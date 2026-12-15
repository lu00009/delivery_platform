import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

OptionGroup group(
  String id, {
  required int min,
  required int max,
  bool required = false,
  int sortOrder = 0,
  List<ProductOption>? options,
}) => OptionGroup(
  id: id,
  name: id,
  minSelect: min,
  maxSelect: max,
  required: required,
  sortOrder: sortOrder,
  options: options ?? [option('$id-a'), option('$id-b'), option('$id-c')],
);

ProductOption option(String id, {int delta = 0, bool available = true}) =>
    ProductOption(
      id: id,
      name: id,
      priceDeltaSantim: delta,
      isAvailable: available,
      sortOrder: 0,
    );

Product product(List<OptionGroup> groups, {int price = 10000}) => Product(
  id: 'p1',
  sectionId: 's1',
  platformCategoryId: null,
  name: 'Burger',
  description: null,
  priceSantim: price,
  imageUrls: const [],
  requiresPrescription: false,
  optionGroups: groups,
);

void main() {
  test('a required single-choice group needs one choice; a new one replaces '
      'it and it cannot be cleared', () {
    final size = group('size', min: 1, max: 1, required: true);
    final s = ProductSelection(product([size]));
    expect(s.errorOf(size), isA<TooFewOptions>());
    expect(s.isValid, isFalse);

    s.toggle(size, size.options[0]);
    s.toggle(size, size.options[1]);
    expect(s.optionIds, ['size-b']);
    expect(s.isValid, isTrue);

    s.toggle(size, size.options[1]);
    expect(s.optionIds, ['size-b'], reason: 'required: stays chosen');
  });

  test('required counts as at least one even when min_select is 0', () {
    final g = group('g', min: 0, max: 2, required: true);
    expect(ProductSelection.minSelectOf(g), 1);
    final s = ProductSelection(product([g]));
    expect((s.errorOf(g)! as TooFewOptions).min, 1);
  });

  test('a multi-choice group stops at max_select', () {
    final extras = group('extras', min: 0, max: 2);
    final s = ProductSelection(product([extras]));
    s
      ..toggle(extras, extras.options[0])
      ..toggle(extras, extras.options[1]);
    expect(s.canToggle(extras, extras.options[2]), isFalse);
    s.toggle(extras, extras.options[2]);
    expect(s.chosenCount(extras), 2);
    expect(s.isValid, isTrue);

    // Un-choosing frees a slot.
    s.toggle(extras, extras.options[0]);
    expect(s.canToggle(extras, extras.options[2]), isTrue);
  });

  test('min_select above 1 is enforced', () {
    final g = group('g', min: 2, max: 3, required: true);
    final s = ProductSelection(product([g]))..toggle(g, g.options[0]);
    expect((s.errorOf(g)! as TooFewOptions).min, 2);
    s.toggle(g, g.options[1]);
    expect(s.errorOf(g), isNull);
  });

  test('an optional single-choice group can be cleared', () {
    final g = group('g', min: 0, max: 1);
    final s = ProductSelection(product([g]))
      ..toggle(g, g.options[0])
      ..toggle(g, g.options[0]);
    expect(s.chosenCount(g), 0);
    expect(s.isValid, isTrue);
  });

  test('unavailable options cannot be chosen', () {
    final g = group(
      'g',
      min: 0,
      max: 2,
      options: [option('x', available: false)],
    );
    final s = ProductSelection(product([g]))..toggle(g, g.options[0]);
    expect(s.chosenCount(g), 0);
  });

  test('validate shows errors once and reports validity', () {
    final g = group('g', min: 1, max: 1, required: true);
    final s = ProductSelection(product([g]));
    var notified = 0;
    s.addListener(() => notified++);
    expect(s.showErrors, isFalse);
    expect(s.validate(), isFalse);
    expect(s.showErrors, isTrue);
    expect(s.firstInvalidGroup, g);
    expect(notified, 1);
  });

  test('price adds option deltas and multiplies by quantity (santim)', () {
    final size = group(
      'size',
      min: 1,
      max: 1,
      required: true,
      options: [option('small'), option('large', delta: 3000)],
    );
    final extras = group(
      'extras',
      min: 0,
      max: 2,
      sortOrder: 1,
      options: [option('cheese', delta: 1000), option('egg', delta: 500)],
    );
    final s = ProductSelection(product([extras, size], price: 12000))
      ..toggle(size, size.options[1])
      ..toggle(extras, extras.options[0])
      ..toggle(extras, extras.options[1])
      ..quantity = 3;
    expect(s.unitPrice, const Money(16500));
    expect(s.total, const Money(49500));
    expect(s.optionIds, ['large', 'cheese', 'egg'], reason: 'menu order');
  });

  test('quantity stays between 1 and 50; note is trimmed', () {
    final s = ProductSelection(product(const []))..quantity = 0;
    expect(s.quantity, 1);
    s.quantity = 99;
    expect(s.quantity, maxCartItemQuantity);
    s.note = '   ';
    expect(s.noteToSend, isNull);
    s.note = ' no onions ';
    expect(s.noteToSend, 'no onions');
  });
}
