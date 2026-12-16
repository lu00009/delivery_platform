import 'package:flutter/foundation.dart';

/// The three build flavors. Chosen with `--dart-define-from-file=config/<flavor>.json`.
enum Flavor { dev, staging, prod }

/// Which map the customer app draws (`MAP_PROVIDER`): `osm` is
/// `flutter_map` with the [AppConfig.mapTileUrl] tiles, `google` is Google
/// Maps (needs `GOOGLE_MAPS_API_KEY` in the native build).
enum MapProvider { osm, google }

/// Role given to a new user who signs up in this app (`role_hint` on the API).
enum RoleHint {
  customer('customer'),
  courier('courier'),
  merchantOwner('merchant_owner');

  const RoleHint(this.apiValue);
  final String apiValue;
}

/// Build-time configuration of one app and flavor.
///
/// Every value comes from the `--dart-define-from-file` JSON of the app
/// (`apps/<app>/config/<flavor>.json`). [AppConfig.fromEnvironment] throws if
/// a required value is missing, so a misconfigured build fails at start-up.
@immutable
class AppConfig {
  const AppConfig({
    required this.flavor,
    required this.appName,
    required this.roleHint,
    required this.apiBaseUrl,
    required this.wsUrl,
    this.sentryDsn = '',
    this.googleServerClientId = '',
    this.googleIosClientId = '',
    this.mapTileUrl = defaultMapTileUrl,
    this.mapAttribution = defaultMapAttribution,
    this.mapProvider = MapProvider.osm,
    this.firebase,
    this.webPortalUrl = '',
  });

  /// OpenStreetMap's public tiles. Their usage policy allows light use only:
  /// set `MAP_TILE_URL` to a commercial or self-hosted tile server before a
  /// public release.
  static const defaultMapTileUrl =
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  static const defaultMapAttribution = '© OpenStreetMap contributors';

  /// Reads the dart-defines. [roleHint] is fixed per app, not per flavor.
  factory AppConfig.fromEnvironment({required RoleHint roleHint}) {
    const flavor = String.fromEnvironment('FLAVOR');
    const appName = String.fromEnvironment('APP_NAME');
    const apiBaseUrl = String.fromEnvironment('API_BASE_URL');
    const wsUrl = String.fromEnvironment('WS_URL');
    final missing = <String>[
      if (flavor.isEmpty) 'FLAVOR',
      if (appName.isEmpty) 'APP_NAME',
      if (apiBaseUrl.isEmpty) 'API_BASE_URL',
      if (wsUrl.isEmpty) 'WS_URL',
    ];
    if (missing.isNotEmpty) {
      throw StateError(
        'Missing dart-defines: ${missing.join(', ')}. '
        'Run with --dart-define-from-file=config/<flavor>.json.',
      );
    }
    return AppConfig(
      flavor: Flavor.values.byName(flavor),
      appName: appName,
      roleHint: roleHint,
      apiBaseUrl: apiBaseUrl,
      wsUrl: wsUrl,
      sentryDsn: const String.fromEnvironment('SENTRY_DSN'),
      googleServerClientId: const String.fromEnvironment(
        'GOOGLE_SERVER_CLIENT_ID',
      ),
      googleIosClientId: const String.fromEnvironment('GOOGLE_IOS_CLIENT_ID'),
      mapTileUrl: _orDefault(
        const String.fromEnvironment('MAP_TILE_URL'),
        defaultMapTileUrl,
      ),
      mapAttribution: _orDefault(
        const String.fromEnvironment('MAP_ATTRIBUTION'),
        defaultMapAttribution,
      ),
      mapProvider: _mapProvider(const String.fromEnvironment('MAP_PROVIDER')),
      firebase: FirebaseSettings.fromValues(
        projectId: const String.fromEnvironment('FIREBASE_PROJECT_ID'),
        messagingSenderId: const String.fromEnvironment(
          'FIREBASE_MESSAGING_SENDER_ID',
        ),
        apiKey: const String.fromEnvironment('FIREBASE_API_KEY'),
        androidAppId: const String.fromEnvironment('FIREBASE_ANDROID_APP_ID'),
        iosAppId: const String.fromEnvironment('FIREBASE_IOS_APP_ID'),
      ),
      webPortalUrl: const String.fromEnvironment('WEB_PORTAL_URL'),
    );
  }

  final Flavor flavor;
  final String appName;
  final RoleHint roleHint;

  /// REST base URL including the version prefix, e.g. `https://api.example/api/v1`.
  final String apiBaseUrl;

  /// WebSocket URL of `/ws`, e.g. `wss://api.example/ws`.
  final String wsUrl;

  /// Empty disables crash reporting.
  final String sentryDsn;

  /// OAuth *web* client ID: the audience of the Google ID token the API checks.
  /// Empty hides the "Continue with Google" button.
  final String googleServerClientId;

  /// OAuth iOS client ID (iOS only).
  final String googleIosClientId;

  /// Map tile URL template (`{z}/{x}/{y}`), for the customer's map picker.
  final String mapTileUrl;

  /// Credit the tile provider requires on the map.
  final String mapAttribution;

  /// The map of the address picker.
  final MapProvider mapProvider;

  /// Push notifications (Firebase Cloud Messaging); null disables them.
  final FirebaseSettings? firebase;

  /// The merchant web portal (`WEB_PORTAL_URL`), where registration and the
  /// menu are managed; the merchant app links to it. Empty hides the links.
  final String webPortalUrl;

  bool get googleSignInEnabled => googleServerClientId.isNotEmpty;

  /// Empty means `osm`; an unknown value fails at start-up like a missing
  /// required value.
  static MapProvider _mapProvider(String value) {
    if (value.isEmpty) {
      return MapProvider.osm;
    }
    final provider = MapProvider.values.asNameMap()[value];
    if (provider == null) {
      throw StateError('MAP_PROVIDER must be osm or google, not "$value".');
    }
    return provider;
  }

  static String _orDefault(String value, String fallback) =>
      value.isEmpty ? fallback : value;
}

/// The Firebase project of the app's push notifications (`FIREBASE_*`).
/// None of these values is a secret: they ship inside the app.
@immutable
class FirebaseSettings {
  const FirebaseSettings({
    required this.projectId,
    required this.messagingSenderId,
    required this.apiKey,
    required this.androidAppId,
    required this.iosAppId,
  });

  /// Null when every value is empty (push disabled). Some but not all set is
  /// a misconfigured build: it fails at start-up.
  static FirebaseSettings? fromValues({
    required String projectId,
    required String messagingSenderId,
    required String apiKey,
    required String androidAppId,
    required String iosAppId,
  }) {
    final shared = {
      'FIREBASE_PROJECT_ID': projectId,
      'FIREBASE_MESSAGING_SENDER_ID': messagingSenderId,
      'FIREBASE_API_KEY': apiKey,
    };
    if (shared.values.every((v) => v.isEmpty) &&
        androidAppId.isEmpty &&
        iosAppId.isEmpty) {
      return null;
    }
    final missing = [
      for (final e in shared.entries)
        if (e.value.isEmpty) e.key,
      if (androidAppId.isEmpty && iosAppId.isEmpty)
        'FIREBASE_ANDROID_APP_ID or FIREBASE_IOS_APP_ID',
    ];
    if (missing.isNotEmpty) {
      throw StateError(
        'Push is half configured; missing ${missing.join(', ')}.',
      );
    }
    return FirebaseSettings(
      projectId: projectId,
      messagingSenderId: messagingSenderId,
      apiKey: apiKey,
      androidAppId: androidAppId,
      iosAppId: iosAppId,
    );
  }

  final String projectId;
  final String messagingSenderId;
  final String apiKey;

  /// The app ID of each platform's Firebase app (`1:…:android:…`); empty if
  /// push is not set up on that platform.
  final String androidAppId;
  final String iosAppId;
}
