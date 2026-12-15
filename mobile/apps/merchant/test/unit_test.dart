import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:merchant/src/orders/order_sheets.dart';
import 'package:merchant/src/orders/order_widgets.dart';
import 'package:merchant/src/providers.dart';
import 'package:merchant/src/push/push_service.dart';

void main() {
  test('the prep time picker starts closest to the store default', () {
    expect(defaultPrepChoice(20), 20);
    expect(defaultPrepChoice(25), 20); // tie: the shorter one
    expect(defaultPrepChoice(40), 45);
    expect(defaultPrepChoice(5), 10);
    expect(defaultPrepChoice(90), 45);
  });

  test('countdowns never go negative', () {
    expect(countdownText(const Duration(minutes: 4, seconds: 5)), '4:05');
    expect(countdownText(const Duration(hours: 1, seconds: 9)), '1:00:09');
    expect(countdownText(const Duration(seconds: -3)), '0:00');
  });

  test("today is Addis Ababa's day", () {
    // 22:30 UTC is 01:30 the next day in Addis Ababa.
    expect(
      addisToday(DateTime.utc(2026, 12, 14, 22, 30)),
      DateTime.utc(2026, 12, 15),
    );
    expect(
      addisToday(DateTime.utc(2026, 12, 14, 20)),
      DateTime.utc(2026, 12, 14),
    );
  });

  test('reject codes read as words; free text stays', () {
    final l = lookupCoreLocalizations(localeOf(AppLanguage.en));
    expect(rejectCodeLabel(l, 'TOO_BUSY'), 'Too busy');
    expect(rejectCodeLabel(l, 'MERCHANT_TIMEOUT'), 'Not answered in time');
    expect(
      rejectCodeLabel(l, 'Customer changed mind'),
      'Customer changed mind',
    );
  });

  test('new-order push data', () {
    const push = StorePush({
      'type': 'new_order',
      'order_id': 'o1',
      'short_code': 'AD-1',
      'accept_deadline_at': '2026-12-15T09:05:00+00:00',
    });
    expect(push.isNewOrder, isTrue);
    expect(push.acceptDeadlineAt, DateTime.utc(2026, 12, 15, 9, 5));
    expect(const StorePush({'type': 'x', 'order_id': ''}).orderId, isNull);
  });

  test('the merchant API names statuses and reasons as the server does', () {
    expect(
      MerchantApi.orderStatusValue(OrderStatus.readyForPickup),
      'ready_for_pickup',
    );
    expect(MerchantApi.rejectReasonValue(RejectReason.tooBusy), 'TOO_BUSY');
    expect(MerchantApi.isoDate(DateTime.utc(2026, 3, 7)), '2026-03-07');
  });
}
