import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

/// Opens turn-by-turn directions to a point in another app. Behind an
/// interface so tests use a fake.
abstract interface class MapLauncher {
  /// False when no app could open it.
  Future<bool> directionsTo({
    required double latitude,
    required double longitude,
    required String label,
  });
}

/// The candidate links for a destination, best first:
///
/// - Android: Google Maps navigation (`google.navigation:`), then any map
///   app (`geo:` with a labelled pin);
/// - iOS: Google Maps (`comgooglemaps://`, if installed), then Apple Maps;
/// - everywhere: Google Maps directions on the web as the last resort.
List<Uri> directionLinks({
  required double latitude,
  required double longitude,
  required String label,
  required TargetPlatform platform,
}) {
  final at = '$latitude,$longitude';
  final web = Uri.https('www.google.com', '/maps/dir/', {
    'api': '1',
    'destination': at,
  });
  return switch (platform) {
    TargetPlatform.android => [
      Uri.parse('google.navigation:q=$at'),
      Uri(scheme: 'geo', path: at, queryParameters: {'q': '$at($label)'}),
      web,
    ],
    TargetPlatform.iOS => [
      Uri.parse('comgooglemaps://?daddr=$at&directionsmode=driving'),
      Uri.https('maps.apple.com', '/', {'daddr': at}),
      web,
    ],
    _ => [web],
  };
}

class UrlMapLauncher implements MapLauncher {
  const UrlMapLauncher();

  @override
  Future<bool> directionsTo({
    required double latitude,
    required double longitude,
    required String label,
  }) async {
    final links = directionLinks(
      latitude: latitude,
      longitude: longitude,
      label: label,
      platform: defaultTargetPlatform,
    );
    for (final link in links) {
      try {
        if (await launchUrl(link, mode: LaunchMode.externalApplication)) {
          return true;
        }
      } on Object {
        // No app for this scheme: try the next.
      }
    }
    return false;
  }
}

final mapLauncherProvider = Provider<MapLauncher>(
  (ref) => const UrlMapLauncher(),
);
