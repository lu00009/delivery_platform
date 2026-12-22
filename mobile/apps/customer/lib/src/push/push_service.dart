import 'dart:async';

import 'package:core/core.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../orders/order_providers.dart';
import '../parcels/parcel_paths.dart';
import '../parcels/parcel_providers.dart';

/// A push notification as the app sees it.
@immutable
class PushNotification {
  const PushNotification({this.title, this.body, this.data = const {}});

  final String? title;
  final String? body;

  /// The API's data payload: `type`, `event_id`, `order_id` or
  /// `parcel_id`, `short_code`.
  final Map<String, Object?> data;

  /// The package it is about, if any.
  String? get parcelId {
    final id = data['parcel_id'];
    return id is String && id.isNotEmpty ? id : null;
  }

  /// Where tapping it leads: the order or package it is about, if any.
  String? get location {
    final orderId = data['order_id'];
    if (orderId is String && orderId.isNotEmpty) {
      return orderPath(orderId);
    }
    final parcel = parcelId;
    return parcel == null ? null : parcelPath(parcel);
  }
}

/// The parts of Firebase Cloud Messaging the app uses (a fake in tests).
abstract interface class PushMessaging {
  /// Asks for permission to show notifications: the system prompt on
  /// Android 13+ and iOS, nothing on older Android. Returns whether
  /// notifications may be shown.
  Future<bool> requestPermission();

  Future<String?> getToken();
  Stream<String> get onTokenRefresh;

  /// Invalidates this install's token (pushes to it stop).
  Future<void> deleteToken();

  /// Received while the app is in the foreground (the system shows nothing).
  Stream<PushNotification> get onForegroundMessage;

  /// Tapped while the app was in the background.
  Stream<PushNotification> get onOpenedApp;

  /// Tapped while the app was not running (it started the app).
  Future<PushNotification?> initialMessage();
}

/// Uses the FCM *token* API, deprecated in firebase_messaging 17 in favour
/// of Firebase Installation ID registration (`register()`). The API stores
/// and sends to FCM registration tokens (`POST /devices {fcm_token}`, the
/// `token` target of `messages:send`), and enabling FID registration turns
/// the token API off, so moving needs a matching server change first.
class FirebasePushMessaging implements PushMessaging {
  FirebasePushMessaging(this._fcm);

  final FirebaseMessaging _fcm;

  static PushNotification _convert(RemoteMessage m) => PushNotification(
    title: m.notification?.title,
    body: m.notification?.body,
    data: m.data,
  );

  @override
  Future<bool> requestPermission() async {
    final settings = await _fcm.requestPermission();
    return settings.authorizationStatus == AuthorizationStatus.authorized ||
        settings.authorizationStatus == AuthorizationStatus.provisional;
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
  Stream<PushNotification> get onForegroundMessage =>
      FirebaseMessaging.onMessage.map(_convert);

  @override
  Stream<PushNotification> get onOpenedApp =>
      FirebaseMessaging.onMessageOpenedApp.map(_convert);

  @override
  Future<PushNotification?> initialMessage() async {
    final m = await _fcm.getInitialMessage();
    return m == null ? null : _convert(m);
  }
}

/// Starts Firebase before the first frame when the flavor configures push
/// (`FIREBASE_*`). A failure is reported and push stays off: the app works
/// without it (realtime and polling keep orders fresh).
Future<void> initPush(AppConfig config) async {
  final settings = config.firebase;
  if (settings == null || kIsWeb) {
    return;
  }
  final appId = defaultTargetPlatform == TargetPlatform.iOS
      ? settings.iosAppId
      : settings.androidAppId;
  if (appId.isEmpty) {
    return;
  }
  try {
    await Firebase.initializeApp(
      options: FirebaseOptions(
        apiKey: settings.apiKey,
        appId: appId,
        messagingSenderId: settings.messagingSenderId,
        projectId: settings.projectId,
      ),
    );
  } on Object catch (e, st) {
    await CrashReporting.report(e, st);
  }
}

/// FCM when Firebase was started by [initPush], else null (push off).
final pushMessagingProvider = Provider<PushMessaging?>(
  (ref) => Firebase.apps.isEmpty
      ? null
      : FirebasePushMessaging(FirebaseMessaging.instance),
);

/// This platform, as `POST /devices` names it.
final devicePlatformProvider = Provider<DevicePlatform>(
  (ref) => defaultTargetPlatform == TargetPlatform.iOS
      ? DevicePlatform.ios
      : DevicePlatform.android,
);

/// Keeps push working while the app runs (a `services` entry of the app):
///
/// - on sign-in (and at start-up when already signed in) asks for the
///   notification permission, then registers the token with
///   `POST /devices`, and again whenever FCM rotates it;
/// - on sign-out, while the session is still valid, removes it with
///   `DELETE /devices` and deletes it on the device; when the session ends
///   on its own (refresh rejected) the call cannot be made, so the token is
///   only deleted on the device, which also stops its pushes;
/// - a notification received in the foreground shows a snack bar with
///   "View"; one tapped in the background, or that started the app, opens
///   its order through [deepLinkProvider].
final pushServiceProvider = Provider<PushService?>((ref) {
  final messaging = ref.watch(pushMessagingProvider);
  if (messaging == null) {
    return null;
  }
  final service = PushService(ref, messaging)..start();
  ref.onDispose(service.dispose);
  return service;
});

class PushService {
  PushService(this._ref, this._messaging);

  final Ref _ref;
  final PushMessaging _messaging;
  final List<StreamSubscription<Object?>> _subscriptions = [];
  void Function()? _removeHook;

  /// The token registered for the signed-in user, if any.
  String? _token;

  void start() {
    _removeHook = _ref
        .read(sessionProvider.notifier)
        .addBeforeSignOut(_unregister);
    _ref.listen<SessionState>(sessionProvider, (previous, next) {
      if (next is SignedIn && previous is! SignedIn) {
        unawaited(_register());
      } else if (next is SignedOut && previous is SignedIn && _token != null) {
        // The session ended on its own (a sign-out already removed it).
        unawaited(_forgetToken());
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
      ..add(_messaging.onForegroundMessage.listen(_onForeground))
      ..add(_messaging.onOpenedApp.listen(_open));
    unawaited(_openInitial());
  }

  /// A package's push is also the cue to reload it (parcels have no
  /// realtime events).
  void _onForeground(PushNotification n) {
    final parcel = n.parcelId;
    if (parcel != null) {
      _ref.read(parcelPushProvider.notifier).received(parcel);
    }
    _showInApp(n);
  }

  void dispose() {
    _removeHook?.call();
    for (final s in _subscriptions) {
      unawaited(s.cancel());
    }
  }

  Future<void> _register() async {
    try {
      // Without permission FCM still delivers to the app in the foreground,
      // so the token is registered either way.
      await _messaging.requestPermission();
      final token = await _messaging.getToken();
      if (token != null && _ref.read(sessionProvider) is SignedIn) {
        await _send(token);
      }
    } on Object catch (e, st) {
      // No Play services, offline, …: push is a convenience.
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
            app: DeviceApp.customer,
          );
      _token = token;
    } on AppFailure {
      // Retried at the next start-up or token refresh.
    }
  }

  /// Before `/auth/logout`, while the access token is still valid.
  Future<void> _unregister() async {
    final token = _token;
    if (token != null) {
      try {
        await _ref.read(deviceApiProvider).unregister(token);
      } on AppFailure {
        // Offline: deleting the token below still stops its pushes.
      }
    }
    await _forgetToken();
  }

  Future<void> _forgetToken() async {
    _token = null;
    try {
      await _messaging.deleteToken();
    } on Object {
      // Best effort.
    }
  }

  void _open(PushNotification n) {
    final location = n.location;
    if (location != null) {
      _ref.read(deepLinkProvider.notifier).open(location);
    }
  }

  Future<void> _openInitial() async {
    try {
      final n = await _messaging.initialMessage();
      if (n != null) {
        _open(n);
      }
    } on Object {
      // Nothing to open.
    }
  }

  void _showInApp(PushNotification n) {
    final messenger = rootScaffoldMessengerKey.currentState;
    final context = rootScaffoldMessengerKey.currentContext;
    if (messenger == null || context == null) {
      return;
    }
    final l = context.l10n;
    final location = n.location;
    final text = [n.title, n.body].whereType<String>().join('\n');
    messenger.showSnackBar(
      SnackBar(
        content: Text(text.isEmpty ? l.pushOrderUpdated : text),
        action: location == null
            ? null
            : SnackBarAction(
                label: l.pushView,
                onPressed: () =>
                    _ref.read(deepLinkProvider.notifier).open(location),
              ),
      ),
    );
  }
}
