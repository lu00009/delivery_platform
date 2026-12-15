import 'dart:async';
import 'dart:ui';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../orders/order_providers.dart';

/// Rings for new orders: a loud sound and vibration that repeat until
/// [stop], over the lock screen. A fake in tests.
abstract interface class OrderAlarmPlayer {
  /// Starts ringing, or updates the ringing alert. [shortCode] is set when
  /// exactly one order waits. The alarm stops by itself at [until] (the
  /// latest auto-reject time), in case the app never gets to stop it.
  Future<void> ring({required int count, String? shortCode, DateTime? until});

  /// Stops ringing and removes the alert.
  Future<void> stop();

  /// Whether the system lets the app show notifications at all.
  Future<bool> notificationsEnabled();

  /// Asks for the notification permission (Android 13+).
  Future<bool> requestNotifications();

  /// Asks to show alerts over the lock screen (Android 14+ opens the system
  /// setting when it is off; returns at once when it is on).
  Future<bool> requestFullScreen();
}

/// The Android alarm: a notification on the `new_orders` channel with the
/// insistent flag (the sound and vibration loop until it is cancelled), the
/// alarm audio stream (loud even when the ringer is silent), and a
/// full-screen intent that turns the screen on and opens the app over the
/// lock screen.
///
/// Used from the app and from the push background isolate (see
/// `push_service.dart`): both show the same notification id, so either can
/// stop what the other started.
class LocalNotificationsAlarm implements OrderAlarmPlayer {
  LocalNotificationsAlarm(this._plugin, this._strings);

  final FlutterLocalNotificationsPlugin _plugin;

  /// Strings in the app's current language.
  final CoreLocalizations Function() _strings;

  static const notificationId = 4101;

  /// Sound, vibration and importance are fixed when a channel is created:
  /// change the id to change them.
  static const channelId = 'new_orders_v1';

  /// `android/app/src/main/res/raw/new_order_alarm.wav`.
  static const _sound = RawResourceAndroidNotificationSound('new_order_alarm');
  static final _vibration = Int64List.fromList([0, 900, 500, 900, 500, 900]);

  /// `Notification.FLAG_INSISTENT`: repeat the sound until cancelled.
  static const _flagInsistent = 4;

  /// Some time past the deadline: the server rejects the order then.
  static const _grace = Duration(seconds: 30);

  /// Initializes the plugin and creates the channel. Call once per isolate.
  /// [onTap] runs when the alert is tapped or its full-screen intent opens
  /// the app.
  static Future<LocalNotificationsAlarm> create(
    CoreLocalizations Function() strings, {
    void Function()? onTap,
  }) async {
    final plugin = FlutterLocalNotificationsPlugin();
    await plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('ic_stat_new_order'),
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestBadgePermission: false,
          requestSoundPermission: false,
        ),
      ),
      onDidReceiveNotificationResponse: onTap == null ? null : (_) => onTap(),
    );
    final l = strings();
    await plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >()
        ?.createNotificationChannel(
          AndroidNotificationChannel(
            channelId,
            l.storeAlarmChannelName,
            description: l.storeAlarmChannelDescription,
            importance: Importance.max,
            sound: _sound,
            enableVibration: true,
            vibrationPattern: _vibration,
            audioAttributesUsage: AudioAttributesUsage.alarm,
          ),
        );
    return LocalNotificationsAlarm(plugin, strings);
  }

  AndroidFlutterLocalNotificationsPlugin? get _android => _plugin
      .resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin
      >();

  @override
  Future<void> ring({
    required int count,
    String? shortCode,
    DateTime? until,
  }) async {
    final l = _strings();
    final timeout = until
        ?.add(_grace)
        .difference(DateTime.now())
        .inMilliseconds;
    if (timeout != null && timeout <= 0) {
      return;
    }
    await _plugin.show(
      id: notificationId,
      title: l.storeAlarmTitle(count),
      body: shortCode == null
          ? l.storeAlarmBody
          : l.storeAlarmBodyCode(shortCode),
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(
          channelId,
          l.storeAlarmChannelName,
          channelDescription: l.storeAlarmChannelDescription,
          importance: Importance.max,
          priority: Priority.max,
          category: AndroidNotificationCategory.alarm,
          fullScreenIntent: true,
          sound: _sound,
          enableVibration: true,
          vibrationPattern: _vibration,
          audioAttributesUsage: AudioAttributesUsage.alarm,
          additionalFlags: Int32List.fromList([_flagInsistent]),
          ongoing: true,
          autoCancel: false,
          visibility: NotificationVisibility.public,
          timeoutAfter: timeout,
        ),
        iOS: const DarwinNotificationDetails(
          presentAlert: true,
          presentSound: true,
          interruptionLevel: InterruptionLevel.timeSensitive,
        ),
      ),
    );
  }

  @override
  Future<void> stop() => _plugin.cancel(id: notificationId);

  @override
  Future<bool> notificationsEnabled() async =>
      await _android?.areNotificationsEnabled() ?? true;

  @override
  Future<bool> requestNotifications() async =>
      await _android?.requestNotificationsPermission() ?? true;

  @override
  Future<bool> requestFullScreen() async =>
      await _android?.requestFullScreenIntentPermission() ?? true;
}

/// Strings in the language the app shows: the user's choice, else the
/// device's. Works without a widget tree (push background isolate).
CoreLocalizations stringsFor(SharedPreferences prefs) {
  final chosen = AppLanguage.tryParse(prefs.getString('settings.language'));
  final language =
      chosen ?? deviceLanguage(PlatformDispatcher.instance.locales);
  return lookupCoreLocalizations(Locale(language.name));
}

/// The alarm `main` created before the first frame (`bootstrap` takes no
/// provider overrides); null where the platform has none.
abstract final class OrderAlarmHolder {
  static OrderAlarmPlayer? player;
}

/// The alarm; overridden with a fake in tests.
final orderAlarmPlayerProvider = Provider<OrderAlarmPlayer?>(
  (ref) => OrderAlarmHolder.player,
);

/// What rings now.
@immutable
class AlarmState {
  const AlarmState({this.ringing = const []});

  /// The new orders nobody has acknowledged yet, oldest first.
  final List<MerchantOrderSummary> ringing;

  bool get isRinging => ringing.isNotEmpty;
}

/// Rings while a new (`payment_confirmed`) order has not been acknowledged.
///
/// [sync] gets the current new orders (from the order list, the source of
/// truth): an order nobody acknowledged starts the alarm, and the alarm
/// stops once every new order is acknowledged, accepted, rejected or timed
/// out. [acknowledge] (someone looked at the screen) silences the orders
/// waiting now; a later order rings again. Acknowledged ids are kept on the
/// device, so a restart does not ring for them again.
final newOrderAlarmProvider = NotifierProvider<NewOrderAlarm, AlarmState>(
  NewOrderAlarm.new,
);

class NewOrderAlarm extends Notifier<AlarmState> {
  static const _ackedKey = 'store.acknowledged_orders';

  Set<String> _acked = {};

  /// Orders open on screen now: acknowledged as soon as they show up.
  final Set<String> _seen = {};

  /// Ringing for a push whose order the list may not show yet.
  bool _ringingForPush = false;

  OrderAlarmPlayer? get _player => ref.read(orderAlarmPlayerProvider);

  SharedPreferences get _prefs => ref.read(sharedPreferencesProvider);

  @override
  AlarmState build() {
    _acked = (_prefs.getStringList(_ackedKey) ?? const []).toSet();
    ref
      ..listen(sessionProvider, (_, next) {
        if (next is! SignedIn) {
          unawaited(_silence());
        }
      })
      // The order list is the source of truth for what waits.
      ..listen(activeOrdersProvider, (_, next) {
        if (next case AsyncData(:final value) when value.isKnown) {
          unawaited(sync(value.newOrders));
        }
      });
    return const AlarmState();
  }

  /// The new orders as the order list shows them now.
  Future<void> sync(List<MerchantOrderSummary> newOrders) async {
    final waiting = {for (final o in newOrders) o.id};
    // Forget acknowledgements of orders that are no longer new.
    if (_acked.any((id) => !waiting.contains(id))) {
      _acked = _acked.where(waiting.contains).toSet();
      await _saveAcked();
    }
    _acked = {..._acked, ..._seen.where(waiting.contains)};
    final ringing = newOrders.where((o) => !_acked.contains(o.id)).toList()
      ..sort((a, b) => a.createdAt.compareTo(b.createdAt));
    final before = {for (final o in state.ringing) o.id};
    final wasRinging = before.isNotEmpty || _ringingForPush;
    _ringingForPush = false;
    state = AlarmState(ringing: ringing);
    if (ringing.isEmpty) {
      if (wasRinging) {
        await _player?.stop();
      }
      return;
    }
    if (ringing.any((o) => !before.contains(o.id))) {
      await _player?.ring(
        count: ringing.length,
        shortCode: ringing.length == 1 ? ringing.single.shortCode : null,
        until: _latestDeadline(ringing),
      );
    }
  }

  /// A new-order push arrived while the app runs: ring at once, before the
  /// order list (reloaded by the caller) shows the order; [sync] then takes
  /// over.
  Future<void> ringForPush({String? shortCode, DateTime? until}) async {
    if (state.isRinging || _ringingForPush) {
      return;
    }
    _ringingForPush = true;
    await _player?.ring(count: 1, shortCode: shortCode, until: until);
  }

  /// Someone is at the screen: silence what waits now.
  Future<void> acknowledge() async {
    if (!state.isRinging && !_ringingForPush) {
      return;
    }
    _ringingForPush = false;
    _acked = {..._acked, for (final o in state.ringing) o.id};
    await _saveAcked();
    state = const AlarmState();
    await _player?.stop();
  }

  /// The order [id] is open on screen: it does not ring, now or when the
  /// list shows it later. Other orders still ring.
  Future<void> viewing(String id) async {
    _seen.add(id);
    _acked = {..._acked, id};
    await _saveAcked();
    final rest = state.ringing.where((o) => o.id != id).toList();
    if (rest.length == state.ringing.length) {
      return;
    }
    state = AlarmState(ringing: rest);
    if (rest.isEmpty) {
      _ringingForPush = false;
      await _player?.stop();
    }
  }

  /// The order [id] is no longer on screen.
  void leftView(String id) => _seen.remove(id);

  Future<void> _silence() async {
    _ringingForPush = false;
    state = const AlarmState();
    await _player?.stop();
  }

  Future<void> _saveAcked() => _prefs.setStringList(_ackedKey, [..._acked]);

  static DateTime? _latestDeadline(List<MerchantOrderSummary> orders) {
    DateTime? latest;
    for (final o in orders) {
      final d = o.acceptDeadlineAt;
      if (d == null) {
        return null;
      }
      if (latest == null || d.isAfter(latest)) {
        latest = d;
      }
    }
    return latest;
  }
}
