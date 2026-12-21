import 'package:dio/dio.dart';

import '../models/address.dart';
import '../models/cart.dart';
import '../models/enums.dart';
import '../models/merchant.dart';
import '../models/page.dart';
import '../models/product.dart';
import '../models/search.dart';
import 'api_call.dart';

/// Browse calls: `/merchants`, `/merchants/{id}`, `/merchants/{id}/products`
/// and `/search`. No authentication needed (the token is sent anyway). Every
/// method throws `AppFailure` on error.
class BrowseApi {
  BrowseApi(this._dio);

  final Dio _dio;

  /// `GET /merchants`: approved merchants within 15 km, nearest first.
  Future<Paged<MerchantCard>> merchants({
    required double latitude,
    required double longitude,
    MerchantCategory? category,
    int page = 1,
    int pageSize = 20,
  }) => _getJson('merchants', {
    'lat': latitude,
    'lng': longitude,
    'category': ?_categoryValue(category),
    'page': page,
    'page_size': pageSize,
  }, merchantPageFromJson);

  /// `GET /merchants/{id_or_slug}`; [latitude]/[longitude] fill `distance_m`.
  Future<MerchantDetail> merchant(
    String idOrSlug, {
    double? latitude,
    double? longitude,
  }) => _getJson('merchants/${Uri.encodeComponent(idOrSlug)}', {
    if (latitude != null && longitude != null) ...{
      'lat': latitude,
      'lng': longitude,
    },
  }, MerchantDetail.fromJson);

  /// `GET /merchants/{id_or_slug}/products`: one page of a section.
  Future<ProductPage> products(
    String idOrSlug, {
    required String sectionId,
    String? cursor,
  }) => _getJson('merchants/${Uri.encodeComponent(idOrSlug)}/products', {
    'section_id': sectionId,
    'cursor': ?cursor,
  }, ProductPage.fromJson);

  /// `GET /search`. [query] must have at least 2 characters (the API's rule).
  /// Cancel an outdated search with [cancelToken].
  Future<SearchResult> search(
    String query, {
    required double latitude,
    required double longitude,
    CancelToken? cancelToken,
  }) => _getJson(
    'search',
    {'q': query, 'lat': latitude, 'lng': longitude},
    SearchResult.fromJson,
    cancelToken: cancelToken,
  );

  /// `GET /merchant-categories`: the merchant types an admin has not
  /// switched off, in display order. Values this app does not know are left
  /// out.
  Future<List<MerchantCategory>> activeCategories() => _getJson(
    'merchant-categories',
    const {},
    (json) => [
      for (final value in (json['categories']! as List).cast<String>())
        ...MerchantCategory.values.where((c) => _categoryValue(c) == value),
    ],
  );

  static String? _categoryValue(MerchantCategory? category) =>
      switch (category) {
        null || MerchantCategory.unknown => null,
        MerchantCategory.food => 'food',
        MerchantCategory.groceryShop => 'grocery_shop',
        MerchantCategory.pharmacy => 'pharmacy',
      };

  Future<T> _getJson<T>(
    String path,
    Map<String, Object?> query,
    T Function(Map<String, Object?>) parse, {
    CancelToken? cancelToken,
  }) => callApi(
    () => _dio.get<Map<String, Object?>>(
      path,
      queryParameters: query,
      cancelToken: cancelToken,
    ),
    parse,
  );
}

/// `/me/addresses` (customer).
class AddressApi {
  AddressApi(this._dio);

  final Dio _dio;

  /// `GET /me/addresses`: saved addresses, default first.
  Future<List<Address>> list() => callApi(
    () => _dio.get<Map<String, Object?>>('me/addresses'),
    addressListFromJson,
  );

  /// `POST /me/addresses`. 409 `ADDRESS_LIMIT_REACHED` at 10 addresses.
  Future<Address> create({
    required AddressLabel label,
    required double latitude,
    required double longitude,
    required String addressText,
    String? landmark,
    String? instructions,
    bool isDefault = false,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'me/addresses',
      data: {
        'label': _addressLabelValue(label),
        'latitude': latitude,
        'longitude': longitude,
        'address_text': addressText,
        'landmark': ?landmark,
        'instructions': ?instructions,
        'is_default': isDefault,
      },
    ),
    Address.fromJson,
  );

  /// `DELETE /me/addresses/{id}`.
  Future<void> delete(String addressId) => callApiNoContent(
    () =>
        _dio.delete<Object?>('me/addresses/${Uri.encodeComponent(addressId)}'),
  );

  static String _addressLabelValue(AddressLabel label) => switch (label) {
    AddressLabel.home => 'home',
    AddressLabel.work => 'work',
    AddressLabel.other || AddressLabel.unknown => 'other',
  };
}

/// `/cart` (customer).
class CartApi {
  CartApi(this._dio);

  final Dio _dio;

  /// `GET /cart`: lines grouped by merchant, priced now, each with its
  /// problems (`PRICE_CHANGED`, `OUT_OF_STOCK`…).
  Future<Cart> get() =>
      callApi(() => _dio.get<Map<String, Object?>>('cart'), Cart.fromJson);

  /// `PATCH /cart/items/{id}`. Saving a line again stores it at the current
  /// price, which clears `PRICE_CHANGED`.
  Future<Cart> updateItem(String itemId, {required int quantity}) => callApi(
    () => _dio.patch<Map<String, Object?>>(
      'cart/items/${Uri.encodeComponent(itemId)}',
      data: {'quantity': quantity},
    ),
    Cart.fromJson,
  );

  /// `DELETE /cart/items/{id}`.
  Future<void> deleteItem(String itemId) => callApiNoContent(
    () => _dio.delete<Object?>('cart/items/${Uri.encodeComponent(itemId)}'),
  );

  /// `POST /cart/items`; returns the whole cart. Send a new [idempotencyKey]
  /// per tap and the same one when repeating that tap, so a request that
  /// reached the server before a timeout does not add twice.
  Future<Cart> addItem({
    required String productId,
    required int quantity,
    required List<String> optionIds,
    required String idempotencyKey,
    String? note,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'cart/items',
      data: {
        'product_id': productId,
        'quantity': quantity,
        'option_ids': optionIds,
        'note': ?note,
      },
      options: Options(headers: {'Idempotency-Key': idempotencyKey}),
    ),
    Cart.fromJson,
  );
}
