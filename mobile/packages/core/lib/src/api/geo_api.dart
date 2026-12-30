import 'package:dio/dio.dart';

import '../location/location_service.dart';
import '../models/place.dart';
import 'api_call.dart';

/// `/geo`: place search and pin names, in the app's language.
class GeoApi {
  GeoApi(this._dio);

  final Dio _dio;

  /// `GET /geo/search`: places matching [text] (2 to 100 characters), those
  /// near [near] first. 30 searches a minute.
  Future<PlaceSearchResult> search(
    String text, {
    required GeoPoint near,
    CancelToken? cancelToken,
  }) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'geo/search',
      queryParameters: {'q': text, 'lat': near.latitude, 'lng': near.longitude},
      cancelToken: cancelToken,
    ),
    PlaceSearchResult.fromJson,
  );

  /// `GET /geo/reverse`: a name for a pin at [point].
  Future<PinName> reverse(GeoPoint point) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'geo/reverse',
      queryParameters: {'lat': point.latitude, 'lng': point.longitude},
    ),
    PinName.fromJson,
  );
}
