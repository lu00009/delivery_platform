import 'package:core/core.dart';
import 'package:courier/src/delivery/delivery_models.dart';
import 'package:courier/src/delivery/navigation.dart';
import 'package:courier/src/earnings/earnings_providers.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/part2_fakes.dart';

void main() {
  group('Offer JSON', () {
    test('reads the server offer with its drop-off point', () {
      final offer = Offer.fromJson({
        'id': 'o1',
        'order_id': 'ord1',
        'short_code': 'AD-7K3Q9',
        'status': 'offered',
        'expires_at': '2026-12-15T09:00:30Z',
        'seconds_left': 30,
        'merchant': {
          'id': 'm1',
          'name': 'Adama Burger House',
          'address_text': 'Posta Bet road',
          'latitude': 8.54,
          'longitude': 39.27,
        },
        'drop_off': {'latitude': 8.55, 'longitude': 39.28},
        'distance_to_merchant_m': 1200,
        'delivery_distance_m': 3430,
        'courier_earning_santim': 4500,
        'item_count': 3,
      });

      expect(offer.dropOff.latitude, 8.55);
      expect(offer.earning, const Money(4500));
      expect(offer.expiresAt, DateTime.utc(2026, 12, 15, 9, 0, 30));
    });
  });

  group('Delivery.step', () {
    test('uses the server current_step when sent', () {
      final json = deliveryOf().toJson()..['current_step'] = 'hand_over';
      expect(Delivery.fromJson(json).step, DeliveryStep.handOver);
    });

    test('derives the step from a step response like the server', () {
      final arrived = DateTime.utc(2026, 12, 15, 9, 5);
      expect(deliveryOf().step, DeliveryStep.goToMerchant);
      expect(
        deliveryOf(arrivedAtMerchant: arrived).step,
        DeliveryStep.waitForOrder,
      );
      expect(
        deliveryOf(
          status: OrderStatus.readyForPickup,
          arrivedAtMerchant: arrived,
        ).step,
        DeliveryStep.pickUp,
      );
      expect(
        deliveryOf(
          status: OrderStatus.onTheWay,
          arrivedAtMerchant: arrived,
        ).step,
        DeliveryStep.goToCustomer,
      );
      expect(
        deliveryOf(
          status: OrderStatus.onTheWay,
          arrivedAtMerchant: arrived,
          arrivedAtCustomer: arrived,
        ).step,
        DeliveryStep.handOver,
      );
      expect(
        deliveryOf(status: OrderStatus.onTheWay, attemptsLeft: 0).step,
        DeliveryStep.contactSupport,
      );
      expect(
        deliveryOf(status: OrderStatus.delivered).step,
        DeliveryStep.finished,
      );
    });
  });

  group('earnings periods', () {
    test('week starts on Monday and the request covers week and month', () {
      // Thursday 3 December 2026, 23:30 in Addis Ababa.
      final p = EarningsPeriods.at(DateTime.utc(2026, 12, 3, 20, 30));

      expect(p.today, DateTime.utc(2026, 12, 3));
      expect(p.weekStart, DateTime.utc(2026, 11, 30));
      expect(p.monthStart, DateTime.utc(2026, 12));
      expect(p.from, DateTime.utc(2026, 11, 30));
    });

    test('sums the days of each period', () {
      final range = EarningsRange(
        days: [
          EarningsDay(
            date: DateTime.utc(2026, 11, 30),
            orderCount: 1,
            netSantim: 1000,
          ),
          EarningsDay(
            date: DateTime.utc(2026, 12, 2),
            orderCount: 2,
            netSantim: 2000,
          ),
          EarningsDay(
            date: DateTime.utc(2026, 12, 3),
            orderCount: 3,
            netSantim: 4000,
          ),
        ],
        pendingPayoutSantim: 0,
      );

      expect(range.since(DateTime.utc(2026, 12, 3)).net, const Money(4000));
      expect(range.since(DateTime.utc(2026, 12)).orders, 5);
      expect(range.since(DateTime.utc(2026, 11, 30)).net, const Money(7000));
    });
  });

  group('directionLinks', () {
    test('Android tries Google navigation, then any map app, then the web', () {
      final links = directionLinks(
        latitude: 8.55,
        longitude: 39.28,
        label: 'Drop-off',
        platform: TargetPlatform.android,
      );

      expect(links.first.toString(), 'google.navigation:q=8.55,39.28');
      expect(links[1].scheme, 'geo');
      expect(links[1].queryParameters['q'], '8.55,39.28(Drop-off)');
      expect(links.last.host, 'www.google.com');
      expect(links.last.queryParameters['destination'], '8.55,39.28');
    });

    test('iOS tries Google Maps, then Apple Maps', () {
      final links = directionLinks(
        latitude: 8.55,
        longitude: 39.28,
        label: 'x',
        platform: TargetPlatform.iOS,
      );

      expect(links.first.scheme, 'comgooglemaps');
      expect(links[1].host, 'maps.apple.com');
    });
  });
}
