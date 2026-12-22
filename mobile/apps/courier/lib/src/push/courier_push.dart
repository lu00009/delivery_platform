import 'dart:async';

import 'package:core/core.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../delivery/part2_common.dart';
import '../offers/offer_controller.dart';
import 'offer_alert.dart';

/// `type` of the FCM data message for a new offer (`NotificationKind.NEW_OFFER`).
const newOfferPushType = 'new_offer';

/// `type` of the FCM data message for a new parcel offer
/// (`NotificationKind.PARCEL_NEW_OFFER`).
const newParcelOfferPushType = 'parcel_new_offer';

bool _isOfferPush(Map<String, Object?> data) =>
    data['type'] == newOfferPushType || data['type'] == newParcelOfferPushType;

/// The parts of FCM the courier app uses (a fake in tests).
abstract interface class CourierPushMessaging {
  Future<void> requestPermission();
  Future<String?> getToken();
  Stream<String> get onTokenRefresh;
  Future<void> deleteToken();

  /// Data payloads received while the app is in the foreground.
  Stream<Map<String, Object?>> get onForegroundMessage;

  /// A notification tapped while the app was in the background.
  Stream<Map<String, Object?>> get onOpenedApp;
}

/// Uses the FCM token API, like the customer app (see its push service for
/// why it stays on the deprecated token calls).
class FirebaseCourierPushMessaging implements CourierPushMessaging {
  FirebaseCourierPushMessaging(this._fcm);

  final FirebaseMessaging _fcm;

  @override
  Future<void> requestPermission() async {
    await _fcm.requestPermission();
  }

  @override
  // ignore: deprecated_member_use, see the class comment.
  Future<String?> getToken() => _fcm.getToken();

  @override
  // ignore: deprecated_member_use, see the class comment.
  Stream<String> get onTokenRefresh => _fcm.onTokenRefresh;

  @override
  // ignore: deprecated_member_use, see the class comment.
  Future<void> deleteToken() => _fcm.deleteToken();

  @override
  Stream<Map<String, Object?>> get onForegroundMessage =>
      FirebaseMessaging.onMessage.map((m) => m.data);

  @override
  Stream<Map<String, Object?>> get onOpenedApp =>
      FirebaseMessaging.onMessageOpenedApp.map((m) => m.data);
}

FirebaseOptions? _firebaseOptions(AppConfig config) {
  final settings = config.firebase;
  if (settings == null || kIsWeb) {
    return null;
  }
  final appId = defaultTargetPlatform == TargetPlatform.iOS
      ? settings.iosAppId
      : settings.androidAppId;
  if (appId.isEmpty) {
    return null;
  }
  return FirebaseOptions(
    apiKey: settings.apiKey,
    appId: appId,
    messagingSenderId: settings.messagingSenderId,
    projectId: settings.projectId,
  );
}

/// `beforeRun` of the courier app: starts Firebase (when the flavor
/// configures it), registers [courierBackgroundMessage], and sets up the
/// offer notification channel. A failure is reported and push stays off:
/// the WebSocket and the 10 s poll still bring offers while the app is open.
Future<void> initCourierPush(AppConfig config) async {
  try {
    await OfferAlertSetup.init(offerNotificationsPlugin);
  } on Object catch (e, st) {
    await CrashReporting.report(e, st);
  }
  final options = _firebaseOptions(config);
  if (options == null) {
    return;
  }
  try {
    await Firebase.initializeApp(options: options);
    FirebaseMessaging.onBackgroundMessage(courierBackgroundMessage);
  } on Object catch (e, st) {
    await CrashReporting.report(e, st);
  }
}

/// Channel set-up, in the app's saved language.
abstract final class OfferAlertSetup {
  /// The language saved by core's locale controller (`settings.language`),
  /// readable without providers (the background isolate has none).
  static Future<CourierLocalizations> strings() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = AppLanguage.tryParse(prefs.getString('settings.language'));
    final device = AppLanguage.tryParse(
      WidgetsBinding.instance.platformDispatcher.locale.languageCode,
    );
    return lookupCourierLocalizations(
      localeOf(saved ?? device ?? AppLanguage.en),
    );
  }

  static Future<void> init(FlutterLocalNotificationsPlugin plugin) async =>
      NotificationOfferAlert.initialize(plugin, await strings());
}

/// FCM data message while the app is in the background or killed: rings the
/// offer notification, whose full-screen intent opens the app. The app then
/// loads the offer from `GET /courier/offers/current` (the payload is only
/// a signal), so a stale or replayed message shows nothing.
@pragma('vm:entry-point')
Future<void> courierBackgroundMessage(RemoteMessage message) async {
  final data = message.data;
  if (!_isOfferPush(data)) {
    return;
  }
  final expiresAt = DateTime.tryParse('${data['expires_at']}');
  if (expiresAt == null || !expiresAt.isAfter(DateTime.now())) {
    return;
  }
  WidgetsFlutterBinding.ensureInitialized();
  final strings = await OfferAlertSetup.strings();
  await NotificationOfferAlert.initialize(offerNotificationsPlugin, strings);
  await NotificationOfferAlert(offerNotificationsPlugin).ring(
    shortCode: '${data['short_code'] ?? ''}',
    until: expiresAt,
    strings: strings,
  );
}

/// FCM when Firebase was started by [initCourierPush], else null.
final courierPushMessagingProvider = Provider<CourierPushMessaging?>(
  (ref) => Firebase.apps.isEmpty
      ? null
      : FirebaseCourierPushMessaging(FirebaseMessaging.instance),
);

final devicePlatformProvider = Provider<DevicePlatform>(
  (ref) => defaultTargetPlatform == TargetPlatform.iOS
      ? DevicePlatform.ios
      : DevicePlatform.android,
);

/// Keeps push working while the app runs (a `services` entry):
///
/// - registers the FCM token (`POST /devices`, app `courier`) on sign-in
///   and on rotation, and removes it before sign-out;
/// - a `new_offer` received in the foreground, a tapped notification, and
///   the app being opened by the offer's full-screen notification all make
///   [OfferController] reload the current offer.
final courierPushServiceProvider = Provider<CourierPushService?>((ref) {
  final messaging = ref.watch(courierPushMessagingProvider);
  if (messaging == null) {
    return null;
  }
  final service = CourierPushService(ref, messaging)..start();
  ref.onDispose(service.dispose);
  return service;
});

class CourierPushService {
  CourierPushService(this._ref, this._messaging);

  final Ref _ref;
  final CourierPushMessaging _messaging;
  final List<StreamSubscription<Object?>> _subscriptions = [];
  void Function()? _removeHook;
  String? _token;

  void start() {
    _removeHook = _ref
        .read(sessionProvider.notifier)
        .addBeforeSignOut(_unregister);
    _ref.listen<SessionState>(sessionProvider, (previous, next) {
      if (next is SignedIn && previous is! SignedIn) {
        unawaited(_register());
      } else if (next is SignedOut && previous is SignedIn) {
        unawaited(_forget());
      }
    }, fireImmediately: true);
    _subscriptions
      ..add(
        _messaging.onTokenRefresh.listen((token) {
          if (_ref.read(sessionProvider) is SignedIn) {
            unawaited(_send(token));
          }
        }),
      )
      ..add(_messaging.onForegroundMessage.listen(_onMessage))
      ..add(_messaging.onOpenedApp.listen(_onMessage));
  }

  void dispose() {
    _removeHook?.call();
    for (final s in _subscriptions) {
      unawaited(s.cancel());
    }
  }

  void _onMessage(Map<String, Object?> data) {
    if (_isOfferPush(data)) {
      unawaited(_ref.read(offerControllerProvider.notifier).refresh());
    }
  }

  Future<void> _register() async {
    try {
      await _messaging.requestPermission();
      final token = await _messaging.getToken();
      if (token != null && _ref.read(sessionProvider) is SignedIn) {
        await _send(token);
      }
    } on Object catch (e, st) {
      await CrashReporting.report(e, st);
    }
  }

  Future<void> _send(String token) async {
    try {
      await _ref
          .read(deviceApiProvider)
          .register(
            fcmToken: token,
            platform: _ref.read(devicePlatformProvider),
            app: DeviceApp.courier,
          );
      _token = token;
    } on AppFailure {
      // Retried at the next start-up or token refresh.
    }
  }

  Future<void> _unregister() async {
    final token = _token;
    if (token != null) {
      try {
        await _ref.read(deviceApiProvider).unregister(token);
      } on AppFailure {
        // Deleting the token below still stops its pushes.
      }
    }
    await _forget();
  }

  Future<void> _forget() async {
    _token = null;
    try {
      await _messaging.deleteToken();
    } on Object {
      // Best effort.
    }
  }
}
