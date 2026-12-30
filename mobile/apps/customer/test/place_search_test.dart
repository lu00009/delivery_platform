// Place search on the map pickers: debounce, results with icons, recent
// searches, places outside the delivery area, and names for pins.
import 'dart:async';

import 'package:core/core.dart';
import 'package:customer/src/location/delivery_location.dart';
import 'package:customer/src/location/map_picker_screen.dart';
import 'package:customer/src/location/place_providers.dart';
import 'package:customer/src/location/place_search.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';
import 'support/order_harness.dart' show OrderFakes, pumpOrderApp;

Place place(
  String name, {
  double lat = 8.5634,
  double lng = 39.2898,
  String? area = 'Adama',
  PlaceSource source = PlaceSource.landmark,
  LandmarkCategory? category = LandmarkCategory.university,
  bool inZone = true,
}) => Place(
  name: name,
  area: area,
  lat: lat,
  lng: lng,
  source: source,
  category: category,
  inZone: inZone,
);

final Finder _search = find.descendant(
  of: find.byKey(const ValueKey('place-search')),
  matching: find.byType(TextField),
);

Future<void> _type(WidgetTester tester, String text) async {
  await tester.enterText(_search, text);
  await tester.pump(PlaceSearch.debounce);
  await pumpABit(tester);
}

/// Lets the picker name and check the point after the map moved.
Future<void> _settle(WidgetTester tester) async {
  await tester.pump(MapPickerScreen.settleDelay);
  await pumpABit(tester);
}

/// Opens the map picker on top of home; the future is what it pops with.
Future<Future<PickedPoint?>> _openPicker(
  WidgetTester tester,
  CheckoutFakes fakes, {
  String language = 'en',
  double textScale = 1,
}) async {
  final GoRouter router = await pumpRoutes(
    tester,
    fakes,
    location: '/',
    language: language,
    textScale: textScale,
  );
  final picked = router.push<PickedPoint>('/location/map');
  await pumpABit(tester);
  await _settle(tester);
  return picked;
}

void main() {
  testWidgets('searches 300 ms after typing stops, around the pin', (
    tester,
  ) async {
    final fakes = CheckoutFakes();
    fakes.geo.places = [place('Adama University')];
    unawaited(await _openPicker(tester, fakes));

    await tester.enterText(_search, 'adama');
    await tester.pump(const Duration(milliseconds: 200));
    await tester.enterText(_search, 'adama univrsity');
    await tester.pump(const Duration(milliseconds: 299));
    expect(fakes.geo.searches, isEmpty);
    await tester.pump(const Duration(milliseconds: 1));
    await pumpABit(tester);

    expect(fakes.geo.searches, [
      (text: 'adama univrsity', near: const GeoPoint(8.54, 39.27)),
    ]);
    expect(find.text('Adama University'), findsOneWidget);
    expect(find.byIcon(AgIcons.graduationCap), findsOneWidget);
  });

  testWidgets('one letter is not searched', (tester) async {
    final fakes = CheckoutFakes();
    unawaited(await _openPicker(tester, fakes));

    await _type(tester, 'a');

    expect(fakes.geo.searches, isEmpty);
  });

  testWidgets('choosing a place moves the map there; the customer confirms', (
    tester,
  ) async {
    final fakes = CheckoutFakes();
    fakes.geo.places = [place('Adama University')];
    final picked = await _openPicker(tester, fakes);
    await _type(tester, 'univ');

    await tester.tap(find.widgetWithText(ListTile, 'Adama University'));
    await _settle(tester);

    expect(find.byType(ListTile), findsNothing, reason: 'the list is closed');
    expect(fakes.zones.checks.last, const GeoPoint(8.5634, 39.2898));
    await tester.tap(find.text('Deliver here'));
    await pumpABit(tester);
    final answer = await picked;
    expect(answer?.name, 'Adama University');
    expect(answer?.point.latitude, closeTo(8.5634, 1e-6));
    expect(answer?.point.longitude, closeTo(39.2898, 1e-6));
  });

  testWidgets('moving far from the chosen place drops its name', (
    tester,
  ) async {
    final fakes = CheckoutFakes();
    fakes.geo
      ..places = [place('Adama University')]
      ..pinName = const PinName(
        name: 'Ras Hotel',
        source: PinNameSource.landmark,
      );
    final picked = await _openPicker(tester, fakes);
    expect(find.text('Near Ras Hotel'), findsOneWidget);
    await _type(tester, 'univ');
    await tester.tap(find.widgetWithText(ListTile, 'Adama University'));
    await _settle(tester);
    expect(find.text('Near Ras Hotel'), findsNothing);

    await tester.dragFrom(const Offset(180, 450), const Offset(0, 200));
    await _settle(tester);
    expect(find.text('Near Ras Hotel'), findsOneWidget);
    await tester.tap(find.text('Deliver here'));
    await pumpABit(tester);

    expect((await picked)?.name, isNull);
  });

  testWidgets('places outside the delivery area are greyed and refused', (
    tester,
  ) async {
    final fakes = CheckoutFakes();
    fakes.geo
      ..places = [
        place('Ras Hotel', category: LandmarkCategory.hotel),
        place('Far Hotel', lat: 9.03, area: null, inZone: false),
      ]
      ..attribution = '© OpenStreetMap contributors';
    unawaited(await _openPicker(tester, fakes));
    final checks = fakes.zones.checks.length;

    await _type(tester, 'hotel');

    expect(find.text('Outside delivery area'), findsOneWidget);
    expect(find.text('© OpenStreetMap contributors'), findsWidgets);
    ListTile tile(String name) =>
        tester.widget(find.widgetWithText(ListTile, name));
    expect(tile('Ras Hotel').enabled, isTrue);
    expect(tile('Far Hotel').enabled, isFalse);
    await tester.tap(find.text('Far Hotel'));
    await _settle(tester);
    expect(find.text('Far Hotel'), findsOneWidget, reason: 'nothing chosen');
    expect(fakes.zones.checks.length, checks);
  });

  testWidgets('a pin outside the delivery area cannot be confirmed', (
    tester,
  ) async {
    final fakes = CheckoutFakes(zones: FakeZoneApi(outside: (_, _) => true));
    unawaited(await _openPicker(tester, fakes));

    expect(
      find.textContaining('This point is outside our delivery area.'),
      findsOneWidget,
    );
    expect(filledEnabled(tester, 'Deliver here'), isFalse);
  });

  testWidgets('no result, then an error with a retry', (tester) async {
    final fakes = CheckoutFakes();
    unawaited(await _openPicker(tester, fakes));

    await _type(tester, 'zzz');
    expect(find.textContaining('No places found.'), findsOneWidget);

    fakes.geo.error = const NoConnectionFailure();
    await _type(tester, 'hotel');
    expect(find.byType(AgBanner), findsOneWidget);
    fakes.geo
      ..error = null
      ..places = [place('Ras Hotel')];
    await tester.tap(find.text('Try again'));
    await pumpABit(tester);
    expect(find.text('Ras Hotel'), findsOneWidget);
  });

  testWidgets('recent searches are offered before typing', (tester) async {
    final fakes = OrderFakes();
    fakes.geo.places = [place('Adama University')];
    final (router, container) = await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
    );
    for (
      var i = 0;
      i < 20 && container.read(sessionProvider) is! SignedIn;
      i++
    ) {
      await pumpABit(tester);
    }
    unawaited(router.push('/location/map'));
    await pumpABit(tester);
    await _settle(tester);
    await _type(tester, 'univ');
    await tester.tap(find.widgetWithText(ListTile, 'Adama University'));
    await _settle(tester);
    final searches = fakes.geo.searches.length;

    await tester.tap(find.byTooltip('Clear search'));
    await pumpABit(tester);

    expect(find.text('Recent searches'), findsOneWidget);
    expect(find.widgetWithText(ListTile, 'Adama University'), findsOneWidget);
    expect(fakes.geo.searches.length, searches);
    // Kept on the device: a new provider reads them back.
    container.invalidate(recentPlacesProvider);
    expect(container.read(recentPlacesProvider), [place('Adama University')]);
  });

  testWidgets('new address: a chosen place fills the pin and the address', (
    tester,
  ) async {
    final fakes = CheckoutFakes();
    fakes.geo.places = [
      place('Adama University'),
      place('Home', source: PlaceSource.savedAddress, category: null),
    ];
    await pumpRoutes(tester, fakes, location: '/checkout');
    await tester.tap(find.text('Change'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add a new address'));
    await tester.pumpAndSettle();
    await _type(tester, 'univ');
    expect(find.byIcon(AgIcons.house), findsOneWidget);

    await tester.tap(find.widgetWithText(ListTile, 'Adama University'));
    await _settle(tester);

    expect(fakes.zones.checks.last, const GeoPoint(8.5634, 39.2898));
    await tester.tap(find.text('Save address'));
    await tester.pumpAndSettle();
    final saved = fakes.addresses.created.single;
    expect(saved.addressText, 'Adama University');
    expect(saved.latitude, 8.5634);
  });

  test('pin labels follow what is known', () {
    final l = lookupCoreLocalizations(const Locale('en'));
    String label(String? name, PinNameSource? source) =>
        pinLabel(l, AsyncData(PinName(name: name, source: source)));
    expect(
      label('Adama University', PinNameSource.landmark),
      'Near Adama University',
    );
    expect(label('Adama', PinNameSource.area), 'Adama');
    expect(label(null, null), 'Pinned location');
    expect(pinLabel(l, const AsyncLoading()), 'Pinned location');
  });

  test('a map pin keeps the name it was searched by', () {
    const location = DeliveryLocation(
      point: GeoPoint(8.5634, 39.2898),
      source: LocationSource.map,
      addressText: 'Adama University',
    );
    expect(DeliveryLocation.tryParse(location.toJson()), location);
  });

  for (final language in ['en', 'am', 'om']) {
    testWidgets('lays out with large text ($language)', (tester) async {
      final fakes = CheckoutFakes();
      fakes.geo.places = [
        place('Adama Science and Technology University'),
        place('Far Hotel', lat: 9.03, inZone: false),
      ];
      unawaited(
        await _openPicker(tester, fakes, language: language, textScale: 2),
      );
      await _type(tester, 'adama');
      expect(find.byType(ListTile), findsWidgets);
    });
  }
}
