import 'dart:async';

import 'package:core/core.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../alarm/order_alarm.dart';
import '../orders/order_providers.dart';

/// `type` of the API's new-order push (data only on Android).
const newOrderType = 'new_order';

/// A push as the app sees it: the API's data payload (`type`, `order_id`,
/// `short_code`, and for new orders `accept_deadline_at`).
@immutable
class StorePush {
  const StorePush(this.data);

  final Map<String, Object?> data;

  bool get isNewOrder => data['type'] == newOrderType;

  String? get orderId => switch (data['order_id']) {
    final String id when id.isNotEmpty => id,
    _ => null,
  };

  String? get shortCode => switch (data['short_code']) {
    final String code when code.isNotEmpty => code,
    _ => null,
  };

  DateTime? get acceptDeadlineAt => switch (data['accept_deadline_at']) {
    final String at => DateTime.tryParse(at),
    _ => null,
  };
}

/// The parts of Firebase Cloud Messaging the app uses (a fake in tests).
abstract interface class StoreMessaging {
  Future<bool> requestPermission();
  Future<String?> getToken();
  Stream<String> get onTokenRefresh;
  Future<void> deleteToken();

  /// Received while the app is in the foreground.
  Stream<StorePush> get onForegroundMessage;

  /// A system notification tapped (iOS alerts; Android shows none itself).
  Stream<StorePush> get onOpenedApp;
  Future<StorePush?> initialMessage();
}

/// Uses the FCM token API, like the customer app (see its push service for
/// why).
class FirebaseStoreMessaging implements StoreMessaging {
  FirebaseStoreMessaging(this._fcm);

  final FirebaseMessaging _fcm;

  @override
  Future<bool> requestPermission() async {
    final s = await _fcm.requestPermission();
    return s.authorizationStatus == AuthorizationStatus.authorized ||
        s.authorizationStatus == AuthorizationStatus.provisional;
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
  Stream<StorePush> get onForegroundMessage =>
      FirebaseMessaging.onMessage.map((m) => StorePush(m.data));

  @override
  Stream<StorePush> get onOpenedApp =>
      FirebaseMessaging.onMessageOpenedApp.map((m) => StorePush(m.data));

  @override
  Future<StorePush?> initialMessage() async {
    final m = await _fcm.getInitialMessage();
    return m == null ? null : StorePush(m.data);
  }
}

/// Runs in a background isolate when a push arrives while the app is in
/// the background or not running. A new order raises the alarm there and
/// then, so it rings even with the screen off; the app silences it later.
@pragma('vm:entry-point')
Future<void> onBackgroundPush(RemoteMessage message) async {
  final push = StorePush(message.data);
  if (!push.isNewOrder || defaultTargetPlatform != TargetPlatform.android) {
    return;
  }
  WidgetsFlutterBinding.ensureInitialized();
  final prefs = await SharedPreferences.getInstance();
  final alarm = await LocalNotificationsAlarm.create(() => stringsFor(prefs));
  await alarm.ring(
    count: 1,
    shortCode: push.shortCode,
    until: push.acceptDeadlineAt,
  );
}

/// Starts Firebase (when the flavor configures it) and the alarm before the
/// first frame. Returns the alarm, or null where there is none. A failure
/// is reported and that part stays off: realtime and polling still show
/// new orders, and the app rings for them while it is open.
Future<OrderAlarmPlayer?> initPushAndAlarm(AppConfig config) async {
  if (kIsWeb) {
    return null;
  }
  OrderAlarmPlayer? alarm;
  try {
    final prefs = await SharedPreferences.getInstance();
    alarm = await LocalNotificationsAlarm.create(() => stringsFor(prefs));
  } on Object catch (e, st) {
    await CrashReporting.report(e, st);
  }
  final settings = config.firebase;
  final appId = defaultTargetPlatform == TargetPlatform.iOS
      ? settings?.iosAppId
      : settings?.androidAppId;
  if (settings != null && appId != null && appId.isNotEmpty) {
    try {
      await Firebase.initializeApp(
        options: FirebaseOptions(
          apiKey: settings.apiKey,
          appId: appId,
          messagingSenderId: settings.messagingSenderId,
          projectId: settings.projectId,
        ),
      );
      FirebaseMessaging.onBackgroundMessage(onBackgroundPush);
    } on Object catch (e, st) {
      await CrashReporting.report(e, st);
    }
  }
  return alarm;
}

/// FCM when Firebase was started, else null (push off).
final storeMessagingProvider = Provider<StoreMessaging?>(
  (ref) => Firebase.apps.isEmpty
      ? null
      : FirebaseStoreMessaging(FirebaseMessaging.instance),
);

final devicePlatformProvider = Provider<DevicePlatform>(
  (ref) => defaultTargetPlatform == TargetPlatform.iOS
      ? DevicePlatform.ios
      : DevicePlatform.android,
);

/// Keeps push working while the app runs (a `services` entry):
///
/// - on sign-in registers the token (`POST /devices`, app `merchant`), and
///   again when FCM rotates it; on sign-out removes it while the session is
///   still valid, then deletes it on the device;
/// - a new-order push in the foreground rings at once and reloads the
///   orders (the list then keeps or stops the alarm);
/// - a tapped notification opens its order.
final storePushServiceProvider = Provider<StorePushService?>((ref) {
  final messaging = ref.watch(storeMessagingProvider);
  if (messaging == null) {
    return null;
  }
  final service = StorePushService(ref, messaging)..start();
  ref.onDispose(service.dispose);
  return service;
});

class StorePushService {
  StorePushService(this._ref, this._messaging);

  final Ref _ref;
  final StoreMessaging _messaging;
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

  void dispose() {
    _removeHook?.call();
    for (final s in _subscriptions) {
      unawaited(s.cancel());
    }
  }

  void _onForeground(StorePush push) {
    if (!push.isNewOrder) {
      return;
    }
    unawaited(
      _ref
          .read(newOrderAlarmProvider.notifier)
          .ringForPush(shortCode: push.shortCode, until: push.acceptDeadlineAt),
    );
    _ref.invalidate(activeOrdersProvider);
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
            app: DeviceApp.merchant,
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

  void _open(StorePush push) {
    final id = push.orderId;
    if (id != null) {
      _ref.read(deepLinkProvider.notifier).open(orderPath(id));
    }
  }

  Future<void> _openInitial() async {
    try {
      final push = await _messaging.initialMessage();
      if (push != null) {
        _open(push);
      }
    } on Object {
      // Nothing to open.
    }
  }
}
