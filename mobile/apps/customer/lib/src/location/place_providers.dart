import 'dart:convert';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart' show IconData;
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

/// Search text after the debounce, with the point to search around.
typedef PlaceQuery = ({String text, GeoPoint near});

/// The API needs at least this many characters (`/geo/search?q=`).
const int minPlaceSearchLength = 2;

/// The API refuses longer ones.
const int maxPlaceSearchLength = 100;

/// A point as answered by the map picker, with the name of the place it was
/// searched by (null for a pin put by hand).
@immutable
class PickedPoint {
  const PickedPoint(this.point, {this.name});

  final GeoPoint point;
  final String? name;
}

/// `GET /geo/search`. Typing on disposes the provider of the previous text,
/// which cancels its request.
final placeSearchProvider = FutureProvider.autoDispose
    .family<PlaceSearchResult, PlaceQuery>((ref, query) {
      // The names are in the app's language.
      ref.watch(effectiveLanguageProvider);
      final cancel = CancelToken();
      ref.onDispose(cancel.cancel);
      return ref
          .watch(geoApiProvider)
          .search(query.text, near: query.near, cancelToken: cancel);
    }, retry: noRetry);

/// `GET /geo/reverse`: what to call a pin at the point.
final pinNameProvider = FutureProvider.autoDispose.family<PinName, GeoPoint>((
  ref,
  point,
) {
  ref.watch(effectiveLanguageProvider);
  return ref.watch(geoApiProvider).reverse(point);
}, retry: noRetry);

/// "Near Adama University", the area's name, or "Pinned location" while
/// nothing better is known (still loading, offline, no landmark near).
String pinLabel(CoreLocalizations l, AsyncValue<PinName> pin) {
  final name = pin.value?.name;
  if (name == null) {
    return l.locationPinned;
  }
  return pin.value?.source == PinNameSource.landmark ? l.placeNear(name) : name;
}

IconData placeIcon(Place place) => switch (place.source) {
  PlaceSource.savedAddress => AgIcons.house,
  PlaceSource.recent => AgIcons.clockCounterClockwise,
  _ => switch (place.category) {
    LandmarkCategory.university => AgIcons.graduationCap,
    LandmarkCategory.school => AgIcons.student,
    LandmarkCategory.hospital => AgIcons.hospital,
    LandmarkCategory.busStation => AgIcons.bus,
    LandmarkCategory.trainStation => AgIcons.train,
    LandmarkCategory.hotel => AgIcons.bed,
    LandmarkCategory.market => AgIcons.storefront,
    LandmarkCategory.governmentOffice => AgIcons.buildings,
    LandmarkCategory.bank => AgIcons.bank,
    LandmarkCategory.placeOfWorship => AgIcons.church,
    LandmarkCategory.area => AgIcons.mapPinArea,
    LandmarkCategory.other || null => AgIcons.mapPin,
  },
};

/// The places the signed-in customer chose last on this device, newest first.
/// Stored per account, so another account on the same phone never sees them;
/// empty while signed out.
final recentPlacesProvider = NotifierProvider<RecentPlaces, List<Place>>(
  RecentPlaces.new,
);

class RecentPlaces extends Notifier<List<Place>> {
  static const max = 5;

  String? _key;

  @override
  List<Place> build() {
    final userId = ref.watch(
      sessionProvider.select((s) => s is SignedIn ? s.user.id : null),
    );
    final key = _key = userId == null ? null : 'customer.recent_places.$userId';
    if (key == null) {
      return const [];
    }
    final stored = ref.read(sharedPreferencesProvider).getStringList(key);
    return [for (final raw in stored ?? const <String>[]) ?_parse(raw)];
  }

  /// Null when [raw] is not a stored place (e.g. an older format).
  static Place? _parse(String raw) {
    try {
      return Place.fromJson(jsonDecode(raw) as Map<String, Object?>);
    } on Object {
      return null;
    }
  }

  /// Moves [place] to the top (the same point is kept once).
  void add(Place place) {
    final key = _key;
    if (key == null) {
      return;
    }
    state = [
      place,
      ...state.where((p) => p.lat != place.lat || p.lng != place.lng),
    ].take(max).toList();
    ref.read(sharedPreferencesProvider).setStringList(key, [
      for (final p in state) jsonEncode(p.toJson()),
    ]).ignore();
  }
}
