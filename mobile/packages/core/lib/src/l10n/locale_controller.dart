import 'dart:async';
import 'dart:ui';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/session.dart';
import '../errors/app_failure.dart';
import '../models/enums.dart';
import '../providers.dart';

/// The language the user picked, or null to follow the device.
///
/// The choice is saved on the device and, when signed in, sent to
/// `PATCH /me` so SMS and push messages use it too. If that call fails
/// (offline), it is retried on the next start or sign-in.
final localeControllerProvider =
    NotifierProvider<LocaleController, AppLanguage?>(LocaleController.new);

/// The language in use: the user's choice, else the device language if
/// supported, else English. Drives `Accept-Language` and the UI locale.
final effectiveLanguageProvider = Provider<AppLanguage>((ref) {
  final chosen = ref.watch(localeControllerProvider);
  return chosen ?? deviceLanguage(PlatformDispatcher.instance.locales);
});

AppLanguage deviceLanguage(List<Locale> deviceLocales) {
  for (final locale in deviceLocales) {
    final match = AppLanguage.tryParse(locale.languageCode);
    if (match != null) {
      return match;
    }
  }
  return AppLanguage.en;
}

class LocaleController extends Notifier<AppLanguage?> {
  static const _key = 'settings.language';
  static const _pendingKey = 'settings.language_sync_pending';

  @override
  AppLanguage? build() {
    // Push a choice that could not be sent earlier, once signed in.
    ref.listen(sessionProvider, (previous, next) {
      if (next is SignedIn && previous is! SignedIn) {
        unawaited(_syncIfPending());
      }
    });
    final prefs = ref.watch(sharedPreferencesProvider);
    return AppLanguage.tryParse(prefs.getString(_key));
  }

  /// Saves [language] (null = follow the device) and tells the server.
  Future<void> set(AppLanguage? language) async {
    final prefs = ref.read(sharedPreferencesProvider);
    state = language;
    if (language == null) {
      await prefs.remove(_key);
      await prefs.remove(_pendingKey);
      return;
    }
    await prefs.setString(_key, language.name);
    await prefs.setBool(_pendingKey, true);
    await _syncIfPending();
  }

  Future<void> _syncIfPending() async {
    final prefs = ref.read(sharedPreferencesProvider);
    final language = state;
    if (language == null ||
        prefs.getBool(_pendingKey) != true ||
        ref.read(sessionProvider) is! SignedIn) {
      return;
    }
    try {
      await ref.read(authApiProvider).setPreferredLanguage(language);
      await prefs.remove(_pendingKey);
    } on AppFailure {
      // Stays pending; retried at the next sign-in or start.
    }
  }
}
