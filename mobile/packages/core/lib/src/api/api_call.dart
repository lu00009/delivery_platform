import 'package:dio/dio.dart';

import '../errors/app_failure.dart';

/// Sends a request and parses its JSON object body; any error becomes an
/// [AppFailure].
Future<T> callApi<T>(
  Future<Response<Map<String, Object?>>> Function() send,
  T Function(Map<String, Object?>) parse,
) async {
  try {
    final response = await send();
    return parse(response.data!);
  } on Object catch (e) {
    throw AppFailure.from(e);
  }
}

/// Sends a request whose answer has no body (204); any error becomes an
/// [AppFailure].
Future<void> callApiNoContent(Future<Response<Object?>> Function() send) async {
  try {
    await send();
  } on Object catch (e) {
    throw AppFailure.from(e);
  }
}
