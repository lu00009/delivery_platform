import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

/// "Now", replaceable in tests (countdowns, today's date).
final clockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// No automatic provider retry: the API client already retries reads on
/// network errors, and screens show the error with a Retry button.
Duration? noRetry(int retryCount, Object error) => null;

/// Today's date in Addis Ababa (UTC+3, no daylight saving), as the API counts
/// days, whatever the device's time zone.
DateTime addisToday(DateTime now) {
  final local = now.toUtc().add(const Duration(hours: 3));
  return DateTime.utc(local.year, local.month, local.day);
}

/// Opens [url] outside the app. False if it could not.
typedef UrlOpener = Future<bool> Function(Uri url);

final urlOpenerProvider = Provider<UrlOpener>(
  (ref) => (url) async {
    try {
      return await launchUrl(url, mode: LaunchMode.externalApplication);
    } on Object {
      return false;
    }
  },
);

/// Opens the merchant web portal, or says it could not. Nothing to do when
/// the flavor has no portal URL (the links are hidden then).
Future<void> openWebPortal(BuildContext context, WidgetRef ref) async {
  final url = ref.read(appConfigProvider).webPortalUrl;
  if (url.isEmpty) {
    return;
  }
  final failed = context.l10n.storePortalFailed;
  final opened = await ref.read(urlOpenerProvider)(Uri.parse(url));
  if (!opened) {
    rootScaffoldMessengerKey.currentState?.showSnackBar(
      SnackBar(content: Text(failed)),
    );
  }
}

/// Keeps the screen on (or lets it sleep); a fake in tests.
typedef ScreenWake = Future<void> Function({required bool on});

final screenWakeProvider = Provider<ScreenWake>(
  (ref) =>
      ({required on}) => WakelockPlus.toggle(enable: on),
);

/// "Keep the screen on" for counter tablets, kept on the device. While on,
/// the screen stays awake whenever the app is in the foreground (the system
/// drops the flag when the app leaves the screen).
final keepAwakeProvider = NotifierProvider<KeepAwake, bool>(KeepAwake.new);

class KeepAwake extends Notifier<bool> {
  static const _key = 'store.keep_awake';

  @override
  bool build() {
    final on = ref.watch(sharedPreferencesProvider).getBool(_key) ?? false;
    _apply(on);
    return on;
  }

  Future<void> set({required bool on}) async {
    state = on;
    _apply(on);
    await ref.read(sharedPreferencesProvider).setBool(_key, on);
  }

  /// Sets the flag again, e.g. when the app comes back to the foreground
  /// (Android drops it with the window).
  void reapply() => _apply(state);

  void _apply(bool on) {
    ref.read(screenWakeProvider)(on: on).ignore();
  }
}

/// Whether the app is in the foreground (resumed or briefly inactive, e.g.
/// under the notification shade). Polling stops while it is not.
final appForegroundProvider = NotifierProvider<AppForeground, bool>(
  AppForeground.new,
);

class AppForeground extends Notifier<bool> {
  @override
  bool build() {
    final listener = AppLifecycleListener(
      onStateChange: (s) => state = _isForeground(s),
    );
    ref.onDispose(listener.dispose);
    final current = WidgetsBinding.instance.lifecycleState;
    return current == null || _isForeground(current);
  }

  static bool _isForeground(AppLifecycleState s) =>
      s == AppLifecycleState.resumed || s == AppLifecycleState.inactive;
}
