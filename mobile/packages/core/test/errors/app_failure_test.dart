import 'dart:async';
import 'dart:io';
import 'dart:ui';

import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

DioException _response(
  int status,
  Object? body, {
  Map<String, List<String>>? headers,
}) {
  final options = RequestOptions(path: 'x');
  return DioException.badResponse(
    statusCode: status,
    requestOptions: options,
    response: Response<Object?>(
      requestOptions: options,
      statusCode: status,
      data: body,
      headers: Headers.fromMap(headers ?? {}),
    ),
  );
}

Map<String, Object?> _envelope(String code, [Map<String, Object?>? details]) =>
    {
      'error': {
        'code': code,
        'message': 'English server text',
        'details': details ?? <String, Object?>{},
        'request_id': 'req-9',
      },
    };

void main() {
  final options = RequestOptions(path: 'x');

  group('mapping', () {
    test('server envelope becomes ServerFailure with its fields', () {
      final f = AppFailure.from(
        _response(429, _envelope('RATE_LIMITED', {'retry_after': 42})),
      );
      expect(f, isA<ServerFailure>());
      f as ServerFailure;
      expect(f.statusCode, 429);
      expect(f.code, 'RATE_LIMITED');
      expect(f.retryAfterSeconds, 42);
      expect(f.requestId, 'req-9');
    });

    test('non-envelope body keeps the status and X-Request-ID header', () {
      final f = AppFailure.from(
        _response(
          502,
          '<html>Bad gateway</html>',
          headers: {
            'x-request-id': ['hdr-1'],
          },
        ),
      );
      expect(f, isA<ServerFailure>());
      expect((f as ServerFailure).code, 'HTTP_502');
      expect(f.requestId, 'hdr-1');
    });

    test('timeouts', () {
      for (final type in [
        DioExceptionType.connectionTimeout,
        DioExceptionType.sendTimeout,
        DioExceptionType.receiveTimeout,
      ]) {
        expect(
          AppFailure.from(DioException(requestOptions: options, type: type)),
          isA<TimeoutFailure>(),
        );
      }
      expect(AppFailure.from(TimeoutException('x')), isA<TimeoutFailure>());
    });

    test('no internet', () {
      expect(
        AppFailure.from(
          DioException.connectionError(requestOptions: options, reason: 'x'),
        ),
        isA<NoConnectionFailure>(),
      );
      expect(
        AppFailure.from(
          DioException(
            requestOptions: options,
            error: const SocketException('down'),
          ),
        ),
        isA<NoConnectionFailure>(),
      );
      expect(
        AppFailure.from(const SocketException('down')),
        isA<NoConnectionFailure>(),
      );
    });

    test('cancel', () {
      expect(
        AppFailure.from(
          DioException.requestCancelled(requestOptions: options, reason: null),
        ),
        isA<CancelledFailure>(),
      );
    });

    test('anything else is unknown, and AppFailures pass through', () {
      expect(AppFailure.from(StateError('bug')), isA<UnknownFailure>());
      expect(
        AppFailure.from(const FormatException('x')),
        isA<UnknownFailure>(),
      );
      const expired = SessionExpiredFailure();
      expect(AppFailure.from(expired), same(expired));
      expect(
        AppFailure.from(DioException(requestOptions: options, error: expired)),
        same(expired),
      );
    });
  });

  group('messages', () {
    late CoreLocalizations en;
    late CoreLocalizations am;
    late CoreLocalizations om;

    setUpAll(() async {
      en = await CoreLocalizations.delegate.load(const Locale('en'));
      am = await CoreLocalizations.delegate.load(const Locale('am'));
      om = await CoreLocalizations.delegate.load(const Locale('om'));
    });

    test('localized, never the server or exception text', () {
      final failures = <AppFailure>[
        const NoConnectionFailure(),
        const TimeoutFailure(),
        const SessionExpiredFailure(),
        UnknownFailure(StateError('Null check operator used on a null value')),
        AppFailure.from(_response(500, _envelope('INTERNAL_ERROR'))),
        AppFailure.from(
          _response(401, _envelope('OTP_INVALID', {'attempts_remaining': 2})),
        ),
        AppFailure.from(_response(403, _envelope('PHONE_REQUIRED'))),
        AppFailure.from(_response(418, _envelope('SOMETHING_NEW'))),
      ];
      for (final l in [en, am, om]) {
        for (final f in failures) {
          final m = f.message(l);
          expect(m, isNotEmpty);
          expect(m, isNot(contains('English server text')));
          expect(m, isNot(contains('Null check')));
          expect(m, isNot(contains('Exception')));
        }
      }
    });

    test('known codes get specific messages', () {
      ServerFailure s(int status, String code, [Map<String, Object?>? d]) =>
          AppFailure.from(_response(status, _envelope(code, d)))
              as ServerFailure;

      expect(
        s(401, 'OTP_INVALID', {'attempts_remaining': 2}).message(en),
        en.errorOtpInvalidAttempts(2),
      );
      expect(s(401, 'OTP_EXPIRED').message(en), en.errorOtpExpired);
      expect(
        s(429, 'RATE_LIMITED', {'retry_after': 30}).message(en),
        en.errorRateLimited(30),
      );
      expect(s(429, 'RATE_LIMITED').message(en), en.errorRateLimitedGeneric);
      expect(s(422, 'INVALID_PHONE').message(am), am.errorInvalidPhone);
      expect(s(403, 'PHONE_REQUIRED').message(om), om.errorPhoneRequired);
      expect(s(503, 'HTTP_503').message(en), en.errorServerUnavailable);
      expect(s(404, 'MERCHANT_NOT_FOUND').message(en), en.errorNotFound);
      expect(s(500, 'INTERNAL_ERROR').message(en), en.errorUnknown);
      expect(const CancelledFailure().message(en), isEmpty);
    });

    test('reference shows the request id only for server failures', () {
      final f = AppFailure.from(_response(500, _envelope('INTERNAL_ERROR')));
      expect(f.reference(en), en.errorReference('req-9'));
      expect(const TimeoutFailure().reference(en), isNull);
    });
  });
}
