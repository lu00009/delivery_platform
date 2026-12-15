import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

// Shapes copied from the API's OpenAPI schemas (OrderDetailOut, CartOut, …).
const _ts = '2026-12-14T06:30:00Z';

void main() {
  test('OrderDetail', () {
    final o = OrderDetail.fromJson({
      'id': 'o1',
      'short_code': 'AG7K2Q',
      'merchant_id': 'm1',
      'merchant_name': 'Kategna',
      'status': 'on_the_way',
      'delivery_address': {
        'latitude': 8.54,
        'longitude': 39.27,
        'address_text': 'Adama',
        'landmark': 'near Adama University main gate',
        'instructions': null,
        'contact_phone': '+251911223344',
      },
      'distance_m': 1800,
      'subtotal_santim': 90000,
      'delivery_fee_santim': 4000,
      'service_fee_santim': 1500,
      'discount_santim': 3000,
      'total_santim': 92500,
      'items': [
        {
          'id': 'i1',
          'product_id': null,
          'product_name': 'Shiro',
          'options': [
            {
              'option_id': 'op1',
              'group_name': 'Size',
              'name': 'Large',
              'price_delta_santim': 3000,
            },
          ],
          'unit_price_santim': 30000,
          'quantity': 3,
          'line_total_santim': 90000,
          'note': null,
        },
      ],
      'created_at': _ts,
      'dispatch_status': 'assigned',
      'delivery_otp': '4821',
      'cancel_reason': null,
      'updated_at': _ts,
      'history': [
        {
          'from_status': null,
          'to_status': 'pending_payment',
          'actor_role': 'customer',
          'reason': null,
          'created_at': _ts,
        },
      ],
    });
    expect(o.status, OrderStatus.onTheWay);
    expect(o.total.format(), 'ETB 925.00');
    expect(o.discount, const Money(3000));
    expect(o.history.single.fromStatus, isNull);
    expect(o.items.single.options.single.priceDeltaSantim, 3000);
    expect(o.createdAt.isUtc, isTrue);
  });

  test('unknown enum values from a newer API do not crash', () {
    final s = OrderSummary.fromJson({
      'id': 'o1',
      'short_code': 'X',
      'merchant_id': 'm',
      'merchant_name': 'M',
      'status': 'teleported',
      'item_count': 1,
      'total_santim': 100,
      'created_at': _ts,
      'updated_at': _ts,
    });
    expect(s.status, OrderStatus.unknown);
  });

  test('Cart with problems', () {
    final cart = Cart.fromJson({
      'merchants': [
        {
          'merchant_id': 'm1',
          'name': 'Kategna',
          'slug': null,
          'logo_url': null,
          'is_open_now': true,
          'subtotal_santim': 24000,
          'items': [
            {
              'id': 'c1',
              'product_id': 'p1',
              'product_name': 'Tibs',
              'image_url': null,
              'quantity': 1,
              'note': null,
              'options': <Object?>[],
              'unit_price_santim': 24000,
              'unit_price_snapshot_santim': 22000,
              'line_total_santim': 24000,
              'problems': [
                {
                  'code': 'PRICE_CHANGED',
                  'old_unit_price_santim': 22000,
                  'new_unit_price_santim': 24000,
                },
              ],
              'created_at': _ts,
              'updated_at': _ts,
            },
          ],
        },
      ],
      'max_merchants': 3,
      'item_count': 1,
      'subtotal_santim': 24000,
      'has_problems': true,
    });
    expect(
      cart.merchants.single.items.single.problems.single.code,
      CartProblemCode.priceChanged,
    );
    expect(cart.subtotal, const Money(24000));
  });

  test('sign-in result, profile, address list, order history page', () {
    final r = SignInResult.fromJson({
      'token_type': 'bearer',
      'access_token': 'a',
      'access_token_expires_in': 900,
      'refresh_token': 'r',
      'refresh_token_expires_in': 100,
      'user': {
        'id': 'u',
        'phone': null,
        'phone_verified': false,
        'role': 'merchant_owner',
        'status': 'active',
        'full_name': null,
      },
      'is_new_user': true,
    });
    expect(r.user.role, UserRole.merchantOwner);
    expect(r.user.phoneVerified, isFalse);

    final p = UserProfile.fromJson({
      'id': 'u',
      'phone': '+251911223344',
      'phone_verified': true,
      'role': 'courier',
      'status': 'active',
      'full_name': 'Abebe',
      'email': null,
      'preferred_language': 'om',
      'created_at': _ts,
      'updated_at': _ts,
    });
    expect(p.preferredLanguage, AppLanguage.om);

    final addresses = addressListFromJson({
      'items': [
        {
          'id': 'a1',
          'label': 'home',
          'latitude': 8.5,
          'longitude': 39.2,
          'address_text': 'Adama',
          'landmark': null,
          'instructions': null,
          'is_default': true,
          'created_at': _ts,
          'updated_at': _ts,
        },
      ],
    });
    expect(addresses.single.label, AddressLabel.home);

    final page = orderHistoryFromJson({
      'items': <Object?>[],
      'page': 1,
      'page_size': 20,
      'has_next': false,
    });
    expect(page.items, isEmpty);
    expect(page.hasNext, isFalse);
  });
}
