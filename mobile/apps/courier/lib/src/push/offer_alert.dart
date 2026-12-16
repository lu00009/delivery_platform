import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/part2_common.dart';

/// Rings for a new offer and stops when it is answered, gone or expired.
/// Behind an interface so tests use a fake.
abstract interface class OfferAlert {
  /// Sound and vibration until [stop] or until [until] (device clock).
  Future<void> ring({
    required String shortCode,
    required DateTime until,
    required CourierLocalizations strings,
  });

  Future<void> stop();
}

/// The offer as a high-priority notification on its own channel:
///
/// - Android: alarm-like category `call` with a full-screen intent (wakes
///   the screen and opens the app over the lock screen, given
///   `USE_FULL_SCREEN_INTENT` and `showWhenLocked` on the activity), sound
///   and vibration repeated until cancelled (`FLAG_INSISTENT`), a countdown
///   chronometer to the expiry, and a timeout at the expiry;
/// - iOS: a time-sensitive notification with sound.
///
/// The same notification is used in the foreground (the offer screen is
/// already open; the notification brings the sound and vibration) and from
/// the background message handler (it opens the app, which then loads the
/// offer from the server).
class NotificationOfferAlert implements OfferAlert {
  NotificationOfferAlert(this._plugin);

  final FlutterLocalNotificationsPlugin _plugin;

  static const channelId = 'delivery_offers';

  /// One offer at a time: a new one replaces the last.
  static const notificationId = 7001;

  /// FLAG_INSISTENT: the sound repeats until the notification is cancelled.
  static const _flagInsistent = 4;
  static final _vibration = Int64List.fromList([0, 700, 300, 700, 300, 700]);

  /// Creates the channel (Android). Call once per isolate before [ring].
  static Future<void> initialize(
    FlutterLocalNotificationsPlugin plugin,
    CourierLocalizations strings, {
    DidReceiveNotificationResponseCallback? onTap,
  }) async {
    await plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('@mipmap/ic_launcher'),
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestBadgePermission: false,
          requestSoundPermission: false,
        ),
      ),
      onDidReceiveNotificationResponse: onTap,
    );
    await plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >()
        ?.createNotificationChannel(
          AndroidNotificationChannel(
            channelId,
            strings.offerChannelName,
            description: strings.offerChannelDescription,
            importance: Importance.max,
            vibrationPattern: _vibration,
            audioAttributesUsage: AudioAttributesUsage.notificationRingtone,
          ),
        );
  }

  @override
  Future<void> ring({
    required String shortCode,
    required DateTime until,
    required CourierLocalizations strings,
  }) async {
    final left = until.difference(DateTime.now());
    if (left <= Duration.zero) {
      return;
    }
    try {
      await _plugin.show(
        id: notificationId,
        title: strings.offerTitle,
        body: strings.offerNotificationBody(shortCode),
        notificationDetails: NotificationDetails(
          android: AndroidNotificationDetails(
            channelId,
            strings.offerChannelName,
            channelDescription: strings.offerChannelDescription,
            importance: Importance.max,
            priority: Priority.max,
            category: AndroidNotificationCategory.call,
            fullScreenIntent: true,
            vibrationPattern: _vibration,
            additionalFlags: Int32List.fromList([_flagInsistent]),
            audioAttributesUsage: AudioAttributesUsage.notificationRingtone,
            when: until.millisecondsSinceEpoch,
            usesChronometer: true,
            chronometerCountDown: true,
            timeoutAfter: left.inMilliseconds,
            visibility: NotificationVisibility.public,
          ),
          iOS: const DarwinNotificationDetails(
            presentAlert: true,
            presentSound: true,
            interruptionLevel: InterruptionLevel.timeSensitive,
          ),
        ),
      );
    } on Object catch (e) {
      // No permission or no notification support: the screen still shows.
      if (kDebugMode) {
        debugPrint('Offer alert failed: $e');
      }
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _plugin.cancel(id: notificationId);
    } on Object {
      // Nothing to stop.
    }
  }
}

/// The app's notifications plugin (one per isolate).
final offerNotificationsPlugin = FlutterLocalNotificationsPlugin();

/// The alert [OfferController] rings; a fake in tests.
final offerAlertProvider = Provider<OfferAlert>(
  (ref) => NotificationOfferAlert(offerNotificationsPlugin),
);
