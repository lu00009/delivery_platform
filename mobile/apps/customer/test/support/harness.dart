import 'dart:async';

import 'package:core/core.dart';
import 'package:customer/src/providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'parcel_harness.dart';

/// [BrowseApi] that serves one merchant, a list of merchant cards and fixed
/// search results.
class FakeBrowseApi implements BrowseApi {
  FakeBrowseApi(
    this.merchantDetail, {
    this.cards = const [],
    this.searchResult = const SearchResult(merchants: [], products: []),
    this.categories = const [
      MerchantCategory.food,
      MerchantCategory.groceryShop,
      MerchantCategory.pharmacy,
    ],
  });

  MerchantDetail merchantDetail;
  List<MerchantCard> cards;
  SearchResult searchResult;

  /// What [activeCategories] serves: the types that are switched on.
  List<MerchantCategory> categories;

  /// When set, the active types arrive only once this completes.
  Completer<void>? categoriesGate;

  @override
  Future<List<MerchantCategory>> activeCategories() async {
    await categoriesGate?.future;
    return categories;
  }

  @override
  Future<MerchantDetail> merchant(
    String idOrSlug, {
    double? latitude,
    double? longitude,
  }) async => merchantDetail;

  @override
  Future<ProductPage> products(
    String idOrSlug, {
    required String sectionId,
    String? cursor,
  }) async => const ProductPage(items: [], nextCursor: null);

  @override
  Future<Paged<MerchantCard>> merchants({
    required double latitude,
    required double longitude,
    MerchantCategory? category,
    int page = 1,
    int pageSize = 20,
  }) async => Paged(
    items: page == 1 ? cards : const [],
    page: page,
    pageSize: pageSize,
    hasNext: false,
  );

  @override
  Future<SearchResult> search(
    String query, {
    required double latitude,
    required double longitude,
    CancelToken? cancelToken,
  }) async => searchResult;
}

/// [AddressApi] with fixed [addresses]; [create] saves into [created].
class FakeAddressApi implements AddressApi {
  FakeAddressApi([this.addresses = const []]);

  final List<Address> addresses;
  final List<Address> created = [];
  final List<String> deleted = [];

  @override
  Future<List<Address>> list() async =>
      addresses.where((a) => !deleted.contains(a.id)).toList();

  @override
  Future<void> delete(String addressId) async => deleted.add(addressId);

  @override
  Future<Address> create({
    required AddressLabel label,
    required double latitude,
    required double longitude,
    required String addressText,
    String? landmark,
    String? instructions,
    bool isDefault = false,
  }) async {
    final a = address(
      'new${created.length + 1}',
      label: label,
      latitude: latitude,
      longitude: longitude,
      text: addressText,
      landmark: landmark,
      instructions: instructions,
    );
    created.add(a);
    return a;
  }
}

Address address(
  String id, {
  AddressLabel label = AddressLabel.home,
  double latitude = 8.54,
  double longitude = 39.27,
  String text = 'Kebele 04',
  String? landmark = 'Near Adama University main gate',
  String? instructions,
  bool isDefault = false,
}) => Address(
  id: id,
  label: label,
  latitude: latitude,
  longitude: longitude,
  addressText: text,
  landmark: landmark,
  instructions: instructions,
  isDefault: isDefault,
  createdAt: DateTime.utc(2026),
  updatedAt: DateTime.utc(2026),
);

MerchantCard card(String id, {bool isOpenNow = true}) => MerchantCard(
  id: id,
  slug: id,
  name: 'Merchant $id with a fairly long name',
  category: MerchantCategory.food,
  description: null,
  logoUrl: null,
  coverUrl: null,
  addressText: null,
  latitude: 8.54,
  longitude: 39.27,
  distanceM: 1250,
  isOpenNow: isOpenNow,
  ratingAvg: 4.25,
  ratingCount: 120,
  prepTimeDefaultMin: 25,
);

/// One `POST /cart/items` call.
typedef AddCall = ({
  String productId,
  int quantity,
  List<String> optionIds,
  String? note,
  String idempotencyKey,
});

/// [CartApi] that records calls and answers with [respond]. `GET /cart`
/// returns [cart]; [updateItem] and [deleteItem] change it.
class FakeCartApi implements CartApi {
  FakeCartApi([Cart? cart]) : cart = cart ?? emptyCart;

  final List<AddCall> calls = [];
  final List<({String itemId, int quantity})> updates = [];
  final List<String> deletes = [];
  Cart cart;

  /// Throw an [AppFailure] here to fail the next calls.
  Future<void> Function() respond = () async {};

  /// The cart after `PATCH /cart/items/{id}`; by default the line is saved
  /// at that quantity and its problems cleared.
  Cart Function(Cart cart, String itemId, int quantity) onUpdate = savedAgain;

  @override
  Future<Cart> get() async => cart;

  @override
  Future<Cart> updateItem(String itemId, {required int quantity}) async {
    updates.add((itemId: itemId, quantity: quantity));
    await respond();
    return cart = onUpdate(cart, itemId, quantity);
  }

  @override
  Future<void> deleteItem(String itemId) async {
    deletes.add(itemId);
    await respond();
    cart = mapItems(cart, (i) => i.id == itemId ? null : i);
  }

  @override
  Future<Cart> addItem({
    required String productId,
    required int quantity,
    required List<String> optionIds,
    required String idempotencyKey,
    String? note,
  }) async {
    calls.add((
      productId: productId,
      quantity: quantity,
      optionIds: optionIds,
      note: note,
      idempotencyKey: idempotencyKey,
    ));
    await respond();
    return const Cart(
      merchants: [],
      maxMerchants: 3,
      itemCount: 1,
      subtotalSantim: 0,
      hasProblems: false,
    );
  }
}

ProductOption option(String id, String name, {int delta = 0}) => ProductOption(
  id: id,
  name: name,
  priceDeltaSantim: delta,
  isAvailable: true,
  sortOrder: 0,
);

const emptyCart = Cart(
  merchants: [],
  maxMerchants: 3,
  itemCount: 0,
  subtotalSantim: 0,
  hasProblems: false,
);

/// [cart] with each line replaced by [f] (null drops it), totals and
/// `has_problems` worked out again.
Cart mapItems(Cart cart, CartItem? Function(CartItem) f) {
  final merchants = <CartMerchant>[];
  for (final m in cart.merchants) {
    final items = m.items.map(f).whereType<CartItem>().toList();
    if (items.isNotEmpty) {
      merchants.add(
        m.copyWith(
          items: items,
          subtotalSantim: items.fold(0, (s, i) => s + i.lineTotalSantim),
        ),
      );
    }
  }
  final all = merchants.expand((m) => m.items);
  return cart.copyWith(
    merchants: merchants,
    itemCount: all.fold(0, (s, i) => s + i.quantity),
    subtotalSantim: merchants.fold(0, (s, m) => s + m.subtotalSantim),
    hasProblems: all.any((i) => i.problems.isNotEmpty),
  );
}

/// The line saved again at [quantity] and the current price: no problems.
Cart savedAgain(Cart cart, String itemId, int quantity) => mapItems(
  cart,
  (i) => i.id != itemId
      ? i
      : i.copyWith(
          quantity: quantity,
          unitPriceSnapshotSantim: i.unitPriceSantim,
          lineTotalSantim: i.unitPriceSantim * quantity,
          problems: const [],
        ),
);

CartItem cartItem(
  String id, {
  String name = 'Burger',
  int quantity = 1,
  int unitPrice = 12000,
  int? snapshotPrice,
  List<CartItemProblem> problems = const [],
}) => CartItem(
  id: id,
  productId: 'p-$id',
  productName: name,
  imageUrl: null,
  quantity: quantity,
  note: null,
  options: const [],
  unitPriceSantim: unitPrice,
  unitPriceSnapshotSantim: snapshotPrice ?? unitPrice,
  lineTotalSantim: unitPrice * quantity,
  problems: problems,
  createdAt: DateTime.utc(2026),
  updatedAt: DateTime.utc(2026),
);

/// A cart with one merchant per entry of [merchants] (name → lines).
Cart cartOf(Map<String, List<CartItem>> merchants, {bool isOpenNow = true}) =>
    mapItems(
      emptyCart.copyWith(
        merchants: [
          for (final e in merchants.entries)
            CartMerchant(
              merchantId: 'm-${e.key}',
              name: e.key,
              slug: null,
              logoUrl: null,
              isOpenNow: isOpenNow,
              subtotalSantim: 0,
              items: e.value,
            ),
        ],
      ),
      (i) => i,
    );

/// Burger, ETB 120: Size (required, pick 1: Small, Large +ETB 30) and
/// Extras (optional, up to 2: Cheese +ETB 10, Egg +ETB 5, Avocado +ETB 15).
Product burger() => Product(
  id: 'burger',
  sectionId: 'mains',
  platformCategoryId: null,
  name: 'Burger',
  description: 'Beef, tomato, lettuce',
  priceSantim: 12000,
  imageUrls: const [],
  requiresPrescription: false,
  optionGroups: [
    OptionGroup(
      id: 'size',
      name: 'Size',
      minSelect: 1,
      maxSelect: 1,
      required: true,
      sortOrder: 0,
      options: [
        option('small', 'Small'),
        option('large', 'Large', delta: 3000),
      ],
    ),
    OptionGroup(
      id: 'extras',
      name: 'Extras',
      minSelect: 0,
      maxSelect: 2,
      required: false,
      sortOrder: 1,
      options: [
        option('cheese', 'Cheese', delta: 1000),
        option('egg', 'Egg', delta: 500),
        option('avocado', 'Avocado', delta: 1500),
      ],
    ),
  ],
);

/// A merchant open every day 08:00–22:00 (Addis Ababa) with one section.
MerchantDetail merchant({required bool isOpenNow, List<Product>? products}) =>
    MerchantDetail(
      id: 'm1',
      slug: 'abebe-burgers',
      name: 'Abebe Burgers',
      category: MerchantCategory.food,
      description: null,
      logoUrl: null,
      coverUrl: null,
      addressText: null,
      latitude: 8.54,
      longitude: 39.27,
      distanceM: 1200,
      isOpenNow: isOpenNow,
      ratingAvg: 4.5,
      ratingCount: 12,
      prepTimeDefaultMin: 20,
      hours: [
        for (var d = 0; d < 7; d++)
          OpeningHours(
            weekday: d,
            closed: false,
            opensAt: '08:00:00',
            closesAt: '22:00:00',
          ),
      ],
      sections: [
        MenuSection(
          id: 'mains',
          name: 'Mains',
          productCount: 1,
          products: products ?? [burger()],
          nextCursor: null,
        ),
      ],
    );

/// [GeoApi] answering [places] (or [error]) and naming every pin [pinName].
class FakeGeoApi implements GeoApi {
  FakeGeoApi({
    this.places = const [],
    this.attribution,
    this.pinName = const PinName(name: null, source: null),
  });

  List<Place> places;
  String? attribution;
  PinName pinName;
  AppFailure? error;
  final List<({String text, GeoPoint near})> searches = [];
  final List<GeoPoint> named = [];

  @override
  Future<PlaceSearchResult> search(
    String text, {
    required GeoPoint near,
    CancelToken? cancelToken,
  }) async {
    searches.add((text: text, near: near));
    if (error case final error?) {
      throw error;
    }
    return PlaceSearchResult(items: places, attribution: attribution);
  }

  @override
  Future<PinName> reverse(GeoPoint point) async {
    named.add(point);
    return pinName;
  }
}

/// Monday 14 December 2026, 23:00 in Addis Ababa: after closing time.
final DateTime mondayNightAddis = DateTime.utc(2026, 12, 14, 20);

/// A delivery location stored as the app saves it.
const String storedLocation =
    '{"lat":8.54,"lng":39.27,"source":"saved","address_id":"a1",'
    '"address_label":"home","address_text":"Near Adama University main gate"}';

/// Pumps [home] in the AdamaGo theme (360 × 800 by default) with fakes.
Future<void> pumpCustomer(
  WidgetTester tester, {
  required Widget home,
  FakeBrowseApi? browse,
  FakeCartApi? cart,
  FakeAddressApi? addresses,
  FakeParcelApi? parcels,
  FakeGeoApi? geo,
  DateTime? now,
  String language = 'en',
  double textScale = 1,
  bool withLocation = false,
  bool settle = true,
  List<Override> extraOverrides = const [],
}) async {
  SharedPreferences.setMockInitialValues({
    'settings.language': language,
    if (withLocation) 'customer.delivery_location': storedLocation,
  });
  final prefs = await SharedPreferences.getInstance();
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final lang = AppLanguage.values.byName(language);
  final overrides = <Override>[
    sharedPreferencesProvider.overrideWithValue(prefs),
    connectivityProvider.overrideWith((ref) => Stream.value(true)),
    browseApiProvider.overrideWithValue(
      browse ?? FakeBrowseApi(merchant(isOpenNow: true)),
    ),
    cartApiProvider.overrideWithValue(cart ?? FakeCartApi()),
    addressApiProvider.overrideWithValue(addresses ?? FakeAddressApi()),
    parcelApiProvider.overrideWithValue(parcels ?? FakeParcelApi()),
    geoApiProvider.overrideWithValue(geo ?? FakeGeoApi()),
    if (now != null) clockProvider.overrideWithValue(() => now),
    ...extraOverrides,
  ];
  await tester.pumpWidget(
    ProviderScope(
      overrides: overrides,
      child: MaterialApp(
        theme: adamaGoThemes(lang).light,
        darkTheme: adamaGoThemes(lang).dark,
        locale: localeOf(lang),
        supportedLocales: supportedLocales,
        localizationsDelegates: localizationsDelegates,
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(textScale)),
          child: child!,
        ),
        home: home,
      ),
    ),
  );
  if (settle) {
    await tester.pumpAndSettle();
  }
}

/// The enabled state of the filled button labelled [label].
bool filledEnabled(WidgetTester tester, String label) => tester
    .widget<FilledButton>(find.widgetWithText(FilledButton, label))
    .enabled;
