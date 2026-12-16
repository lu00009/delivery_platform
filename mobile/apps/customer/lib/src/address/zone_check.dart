import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

/// `GET /zones/check`: true when the platform delivers to the point.
final zoneCheckProvider = FutureProvider.autoDispose.family<bool, GeoPoint>(
  (ref, p) => ref
      .watch(zoneApiProvider)
      .isServed(latitude: p.latitude, longitude: p.longitude),
  retry: noRetry,
);
