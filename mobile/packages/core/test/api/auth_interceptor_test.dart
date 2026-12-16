import 'dart:async';

import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/fake_adapter.dart';

void main() {
  late InMemoryTokenStore store;
  late FakeAdapter adapter;
  late Dio dio;
  late int expiredCalls;

  /// Completes the in-flight refresh; tests control when.
  late Completer<ResponseBody> refreshAnswer;

  setUp(() {
    store = InMemoryTokenStore(
      const AuthTokens(accessToken: 'old', refreshToken: 'r1'),
    );
    expiredCalls = 0;
    refreshAnswer = Completer();
    adapter = FakeAdapter((o) async {
      if (o.path == 'auth/refresh') {
        return refreshAnswer.future;
      }
      final auth = o.headers['Authorization'];
      return auth == 'Bearer new'
          ? jsonBody(200, {'path': o.path})
          : envelope(401, 'UNAUTHORIZED');
    });
    dio = createApiClient(
      baseUrl: 'https://api.test/api/v1',
      tokenStore: store,
      languageCode: () => 'am',
      onSessionExpired: () => expiredCalls++,
      adapter: adapter,
      retrySleep: (_) async {},
    );
  });

  test('concurrent 401s trigger one refresh and are all replayed', () async {
    final calls = [for (var i = 0; i < 5; i++) dio.get<Object?>('orders/$i')];
    // Let every request fail with 401 and wait on the refresh.
    await pumpEventQueue();
    expect(adapter.to('auth/refresh'), hasLength(1));

    refreshAnswer.complete(jsonBody(200, tokenPair('new', 'r2')));
    final responses = await Future.wait(calls);

    expect(responses.map((r) => r.statusCode), everyElement(200));
    expect(adapter.to('auth/refresh'), hasLength(1));
    expect(
      await store.read(),
      const AuthTokens(accessToken: 'new', refreshToken: 'r2'),
    );
    // Each request went out twice: once with the old token, once replayed.
    for (var i = 0; i < 5; i++) {
      final sent = adapter.to('orders/$i');
      expect(sent.map((r) => r.headers['Authorization']), [
        'Bearer old',
        'Bearer new',
      ]);
    }
    expect(expiredCalls, 0);
  });

  test(
    'a request started during the refresh waits and uses the new token',
    () async {
      final first = dio.get<Object?>('me');
      await pumpEventQueue();
      expect(adapter.to('auth/refresh'), hasLength(1));

      final second = dio.get<Object?>('cart'); // queued behind the refresh
      await pumpEventQueue();
      expect(adapter.to('cart'), isEmpty);

      refreshAnswer.complete(jsonBody(200, tokenPair('new', 'r2')));
      await Future.wait([first, second]);

      expect(adapter.to('cart').map((r) => r.headers['Authorization']), [
        'Bearer new',
      ]);
      expect(adapter.to('auth/refresh'), hasLength(1));
    },
  );

  test(
    'refresh rejected: session cleared once, every waiter fails as expired',
    () async {
      final calls = [
        for (var i = 0; i < 3; i++)
          dio
              .get<Object?>('orders/$i')
              .then<Object?>((r) => r, onError: (Object e) => e),
      ];
      await pumpEventQueue();
      refreshAnswer.complete(envelope(401, 'REFRESH_TOKEN_REUSED'));
      final results = await Future.wait(calls);

      for (final r in results) {
        expect(AppFailure.from(r!), isA<SessionExpiredFailure>());
      }
      expect(expiredCalls, 1);
      expect(await store.read(), isNull);
      expect(adapter.to('auth/refresh'), hasLength(1));
    },
  );

  test(
    'refresh offline: session kept, requests fail as no connection',
    () async {
      final call = dio
          .get<Object?>('me')
          .then<Object?>((r) => r, onError: (Object e) => e);
      await pumpEventQueue();
      refreshAnswer.completeError(
        DioException.connectionError(
          requestOptions: RequestOptions(path: 'auth/refresh'),
          reason: 'offline',
        ),
      );
      final result = await call;

      expect(AppFailure.from(result!), isA<NoConnectionFailure>());
      expect(expiredCalls, 0);
      expect(await store.read(), isNotNull);
    },
  );

  test('anonymous calls carry no token and are not refreshed', () async {
    adapter.handler = (o) async => envelope(401, 'OTP_INVALID');
    final result = await dio
        .post<Object?>(
          'auth/otp/verify',
          options: Options(extra: {AuthExtra.authenticate: false}),
        )
        .then<Object?>((r) => r, onError: (Object e) => e);

    expect(
      adapter.requests.single.headers.containsKey('Authorization'),
      isFalse,
    );
    expect(adapter.to('auth/refresh'), isEmpty);
    final failure = AppFailure.from(result!);
    expect(failure, isA<ServerFailure>());
    expect((failure as ServerFailure).code, 'OTP_INVALID');
  });

  test('sends X-Request-ID and Accept-Language', () async {
    adapter.handler = (o) async => jsonBody(200, {});
    await dio.get<Object?>('me');
    final headers = adapter.requests.single.headers;
    expect(headers['Accept-Language'], 'am');
    expect(headers['X-Request-ID'], matches(RegExp(r'^[0-9a-f-]{36}$')));
  });
}
