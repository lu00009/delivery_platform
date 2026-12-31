import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('payments started in the app lead back to it', () async {
    final sent = <Object?>[];
    final dio = Dio(BaseOptions(baseUrl: 'https://api.example/api/v1/'))
      ..interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            sent.add(options.data);
            handler.resolve(
              Response(
                requestOptions: options,
                statusCode: 200,
                data: <String, Object?>{
                  'payment_id': 'p1',
                  'checkout_group_id': null,
                  'parcel_id': null,
                  'provider': 'chapa',
                  'status': 'initiated',
                  'amount_santim': 38000,
                  'checkout_url': 'https://checkout.example/p1',
                },
              ),
            );
          },
        ),
      );
    final api = PaymentApi(dio);

    await api.initiate(checkoutGroupId: 'g1', idempotencyKey: 'k1');
    await api.initiateParcel(parcelId: 'x1', idempotencyKey: 'k2');

    expect(sent, [
      {'checkout_group_id': 'g1', 'return_to': 'app'},
      {'parcel_id': 'x1', 'return_to': 'app'},
    ]);
  });
}
