import 'dart:async';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

/// Every failure the UI can see. Widgets show [AppFailure.message] (see
/// `failure_messages.dart`), never the raw exception.
@immutable
sealed class AppFailure implements Exception {
  const AppFailure();

  /// Maps any error (Dio, socket, timeout, anything else) to an [AppFailure].
  factory AppFailure.from(Object error) => mapToFailure(error);
}

/// The device is offline or the server could not be reached.
final class NoConnectionFailure extends AppFailure {
  const NoConnectionFailure();

  @override
  String toString() => 'NoConnectionFailure';
}

/// The server did not answer in time.
final class TimeoutFailure extends AppFailure {
  const TimeoutFailure();

  @override
  String toString() => 'TimeoutFailure';
}

/// The API answered with an error. [code] is the envelope's `error.code`
/// (e.g. `OTP_INVALID`), or `HTTP_<status>` when the body was not an envelope
/// (a proxy error page, for example).
final class ServerFailure extends AppFailure {
  const ServerFailure({
    required this.statusCode,
    required this.code,
    this.details = const {},
    this.requestId,
  });

  final int statusCode;
  final String code;
  final Map<String, Object?> details;

  /// `error.request_id`: shown to the user on support screens and sent to
  /// crash reports, so support can find the server log line.
  final String? requestId;

  /// `details.retry_after` (seconds) on `RATE_LIMITED`, if present.
  int? get retryAfterSeconds => switch (details['retry_after']) {
    final int s => s,
    final num s => s.ceil(),
    _ => null,
  };

  /// `details.attempts_remaining` on `OTP_INVALID`, if present.
  int? get attemptsRemaining => switch (details['attempts_remaining']) {
    final int n => n,
    _ => null,
  };

  /// `details.errors` on `VALIDATION_ERROR`: the field and the kind of mistake.
  Iterable<({String field, String type})> get _fieldErrors sync* {
    if (details['errors'] case final List<Object?> errors) {
      for (final error in errors) {
        if (error
            case {'loc': final List<Object?> loc, 'type': final String type}
            when loc.isNotEmpty) {
          yield (field: '${loc.last}', type: type);
        }
      }
    }
  }

  /// The request fields the server refused (`plate_number`, …), so a form can
  /// mark them.
  Set<String> get invalidFields => {for (final e in _fieldErrors) e.field};

  /// The server does not know a field or an option this app sent: the app is
  /// older than the server, and correcting the form does not help.
  bool get isAppOutdated =>
      _fieldErrors.any((e) => e.type == 'extra_forbidden' || e.type == 'enum');

  @override
  String toString() =>
      'ServerFailure($statusCode $code${requestId == null ? '' : ', request_id=$requestId'})';
}

/// The session ended (refresh failed): the user must sign in again.
final class SessionExpiredFailure extends AppFailure {
  const SessionExpiredFailure();

  @override
  String toString() => 'SessionExpiredFailure';
}

/// The user cancelled (request cancelled, Google dialog closed). Not an error:
/// callers ignore it and show nothing.
final class CancelledFailure extends AppFailure {
  const CancelledFailure();

  @override
  String toString() => 'CancelledFailure';
}

/// Google sign-in did not work on this device: a wrong set-up, no Google
/// account, or Google refused. The user can try again or use the phone number.
/// [reason] is for logs only, never for the UI.
final class GoogleSignInFailure extends AppFailure {
  const GoogleSignInFailure(this.reason);

  final String reason;

  @override
  String toString() => 'GoogleSignInFailure($reason)';
}

/// Anything else. [cause] is for crash reports only, never for the UI.
final class UnknownFailure extends AppFailure {
  const UnknownFailure([this.cause]);

  final Object? cause;

  @override
  String toString() => 'UnknownFailure(${cause.runtimeType})';
}

/// Implementation of [AppFailure.from].
AppFailure mapToFailure(Object error) {
  return switch (error) {
    AppFailure() => error,
    DioException() => _fromDio(error),
    SocketException() => const NoConnectionFailure(),
    HttpException() => const NoConnectionFailure(),
    TimeoutException() => const TimeoutFailure(),
    _ => UnknownFailure(error),
  };
}

AppFailure _fromDio(DioException e) {
  // An interceptor may have rejected with an AppFailure already.
  final inner = e.error;
  if (inner is AppFailure) {
    return inner;
  }
  switch (e.type) {
    case DioExceptionType.connectionTimeout:
    case DioExceptionType.sendTimeout:
    case DioExceptionType.receiveTimeout:
    case DioExceptionType.transformTimeout:
      return const TimeoutFailure();
    case DioExceptionType.connectionError:
      return const NoConnectionFailure();
    case DioExceptionType.cancel:
      return const CancelledFailure();
    case DioExceptionType.badCertificate:
      return UnknownFailure(e.type);
    case DioExceptionType.badResponse:
      return _fromResponse(e.response);
    case DioExceptionType.unknown:
      if (inner is SocketException || inner is HttpException) {
        return const NoConnectionFailure();
      }
      if (inner is TimeoutException) {
        return const TimeoutFailure();
      }
      return UnknownFailure(inner ?? e.type);
  }
}

AppFailure _fromResponse(Response<Object?>? response) {
  if (response == null) {
    return const UnknownFailure('no response');
  }
  final status = response.statusCode ?? 0;
  final body = response.data;
  if (body is Map && body['error'] is Map) {
    final error = (body['error'] as Map).cast<String, Object?>();
    final code = error['code'];
    if (code is String && code.isNotEmpty) {
      final details = error['details'];
      final requestId = error['request_id'];
      return ServerFailure(
        statusCode: status,
        code: code,
        details: details is Map
            ? details.cast<String, Object?>()
            : const <String, Object?>{},
        requestId: requestId is String
            ? requestId
            : response.headers.value('x-request-id'),
      );
    }
  }
  return ServerFailure(
    statusCode: status,
    code: 'HTTP_$status',
    requestId: response.headers.value('x-request-id'),
  );
}
