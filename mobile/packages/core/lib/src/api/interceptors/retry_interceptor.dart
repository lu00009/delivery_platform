import 'dart:async';
import 'dart:io';
import 'dart:math';

import 'package:dio/dio.dart';

/// Waits [delay]. Replaced in tests.
typedef Sleep = Future<void> Function(Duration delay);

Future<void> _sleep(Duration d) => Future<void>.delayed(d);

/// Retries requests that are safe to repeat, on transient failures only.
///
/// - Safe: `GET`, and `POST` that carries an `Idempotency-Key` header.
/// - Transient: no connection, connect/send/receive timeout, or HTTP 502, 503, 504.
/// - At most [maxAttempts] tries in total, waiting [baseDelay] × 2^(n-1) with
///   ±20 % jitter between them.
class RetryInterceptor extends Interceptor {
  RetryInterceptor({
    required this._dio,
    this.maxAttempts = 3,
    this.baseDelay = const Duration(milliseconds: 500),
    Sleep sleep = _sleep,
    Random? random,
  }) : _sleepFn = sleep,
       _random = random ?? Random();

  final Dio _dio;
  final int maxAttempts;
  final Duration baseDelay;
  final Sleep _sleepFn;
  final Random _random;

  static const String attemptKey = 'retry.attempt';

  @override
  Future<void> onError(
    DioException err,
    ErrorInterceptorHandler handler,
  ) async {
    final options = err.requestOptions;
    final attempt = (options.extra[attemptKey] as int?) ?? 1;
    if (attempt >= maxAttempts ||
        !isRetryableRequest(options) ||
        !isTransient(err)) {
      return handler.next(err);
    }
    await _sleepFn(delayFor(attempt));
    try {
      final response = await _dio.fetch<Object?>(
        options.copyWith(extra: {...options.extra, attemptKey: attempt + 1}),
      );
      handler.resolve(response);
    } on DioException catch (e) {
      handler.next(e);
    }
  }

  /// Backoff before try number `attempt + 1`.
  Duration delayFor(int attempt) {
    final base = baseDelay.inMilliseconds * pow(2, attempt - 1);
    final jitter = 0.8 + _random.nextDouble() * 0.4;
    return Duration(milliseconds: (base * jitter).round());
  }

  static bool isRetryableRequest(RequestOptions o) {
    final method = o.method.toUpperCase();
    if (method == 'GET') {
      return true;
    }
    return method == 'POST' &&
        o.headers.keys.any((k) => k.toLowerCase() == 'idempotency-key');
  }

  static bool isTransient(DioException e) {
    switch (e.type) {
      case DioExceptionType.connectionError:
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return true;
      case DioExceptionType.badResponse:
        final status = e.response?.statusCode;
        return status == 502 || status == 503 || status == 504;
      case DioExceptionType.unknown:
        // Adapters other than the default one surface socket errors this way.
        return e.error is SocketException || e.error is HttpException;
      case DioExceptionType.cancel:
      case DioExceptionType.badCertificate:
      // The body arrived; decoding it was slow. Sending again won't help.
      case DioExceptionType.transformTimeout:
        return false;
    }
  }
}
