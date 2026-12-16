import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/fake_adapter.dart';

void main() {
  late FakeAdapter adapter;
  late Dio dio;
  late List<Duration> sleeps;

  setUp(() {
    sleeps = [];
    adapter = FakeAdapter((o) async => envelope(503, 'HTTP_503'));
    dio = createApiClient(
      baseUrl: 'https://api.test/api/v1',
      tokenStore: InMemoryTokenStore(),
      languageCode: () => 'en',
      onSessionExpired: () {},
      adapter: adapter,
      retrySleep: (d) async => sleeps.add(d),
    );
  });

  Future<Object?> settle(Future<Response<Object?>> f) =>
      f.then<Object?>((r) => r, onError: (Object e) => e);

  test(
    'GET is retried on 503, at most 3 tries, with growing backoff',
    () async {
      final result = await settle(dio.get<Object?>('merchants'));

      expect(adapter.requests, hasLength(3));
      expect(AppFailure.from(result!), isA<ServerFailure>());
      expect(sleeps, hasLength(2));
      expect(sleeps[1], greaterThan(sleeps[0]));
      // Every try keeps the same request ID.
      expect(
        adapter.requests.map((r) => r.headers['X-Request-ID']).toSet(),
        hasLength(1),
      );
    },
  );

  test('GET succeeds on the second try after a network error', () async {
    var calls = 0;
    adapter.handler = (o) async {
      if (calls++ == 0) {
        throw DioException.connectionError(requestOptions: o, reason: 'reset');
      }
      return jsonBody(200, {'ok': true});
    };
    final response = await dio.get<Object?>('merchants');
    expect(response.statusCode, 200);
    expect(adapter.requests, hasLength(2));
  });

  test('POST without Idempotency-Key is never retried', () async {
    await settle(dio.post<Object?>('cart/items', data: {}));
    expect(adapter.requests, hasLength(1));
  });

  test('POST with Idempotency-Key is retried', () async {
    await settle(
      dio.post<Object?>(
        'checkout',
        data: {},
        options: Options(headers: {'Idempotency-Key': 'k-1'}),
      ),
    );
    expect(adapter.requests, hasLength(3));
    expect(adapter.requests.map((r) => r.headers['Idempotency-Key']).toSet(), {
      'k-1',
    });
  });

  test('only network errors and 502/503/504 are retried', () async {
    for (final status in [400, 404, 409, 422, 429, 500]) {
      adapter
        ..requests.clear()
        ..handler = (o) async => envelope(status, 'X');
      await settle(dio.get<Object?>('merchants'));
      expect(adapter.requests, hasLength(1), reason: 'status $status');
    }
    for (final status in [502, 504]) {
      adapter
        ..requests.clear()
        ..handler = (o) async => envelope(status, 'X');
      await settle(dio.get<Object?>('merchants'));
      expect(adapter.requests, hasLength(3), reason: 'status $status');
    }
  });

  test('PATCH and DELETE are not retried', () async {
    await settle(dio.patch<Object?>('me', data: {}));
    await settle(dio.delete<Object?>('cart'));
    expect(adapter.requests, hasLength(2));
  });
}
