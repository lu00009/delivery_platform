import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:sentry_flutter/sentry_flutter.dart';

import '../config/app_config.dart';

/// Crash reporting (Sentry). Disabled when `SENTRY_DSN` is empty.
///
/// No PII: no user, IP, request bodies, headers or screenshots are sent;
/// phone numbers, bearer tokens, JWTs and OTP-like codes are redacted from
/// messages, exception values and breadcrumbs ([scrub]).
abstract final class CrashReporting {
  static bool _enabled = false;

  static Future<void> init(AppConfig config) async {
    if (config.sentryDsn.isEmpty) {
      return;
    }
    await SentryFlutter.init((options) {
      options
        ..dsn = config.sentryDsn
        ..environment = config.flavor.name
        ..sendDefaultPii = false
        ..attachScreenshot = false
        ..attachViewHierarchy = false
        ..maxRequestBodySize = MaxRequestBodySize.never
        ..tracesSampleRate = config.flavor == Flavor.prod ? 0.1 : 1.0
        ..beforeSend = _beforeSend
        ..beforeBreadcrumb = _beforeBreadcrumb;
    });
    _enabled = true;
  }

  static Future<void> report(Object error, StackTrace? stack) async {
    if (!_enabled) {
      return;
    }
    await Sentry.captureException(error, stackTrace: stack);
  }

  static SentryEvent? _beforeSend(SentryEvent event, Hint hint) {
    event
      ..user = null
      ..request = null
      ..serverName = null;
    final message = event.message;
    if (message != null) {
      event.message = SentryMessage(scrub(message.formatted));
    }
    for (final e in event.exceptions ?? const <SentryException>[]) {
      final value = e.value;
      if (value != null) {
        e.value = scrub(value);
      }
    }
    for (final b in event.breadcrumbs ?? const <Breadcrumb>[]) {
      _scrubBreadcrumb(b);
    }
    return event;
  }

  static Breadcrumb? _beforeBreadcrumb(Breadcrumb? b, Hint hint) {
    if (b != null) {
      _scrubBreadcrumb(b);
    }
    return b;
  }

  static void _scrubBreadcrumb(Breadcrumb b) {
    final message = b.message;
    if (message != null) {
      b.message = scrub(message);
    }
    final data = b.data;
    if (data != null) {
      b.data = {
        for (final entry in data.entries)
          entry.key: entry.value is String
              ? scrub(entry.value as String)
              : entry.value,
      };
    }
  }

  static final List<(RegExp, String)> _patterns = [
    (RegExp(r'Bearer\s+[A-Za-z0-9._~+/=-]+'), 'Bearer [redacted]'),
    (RegExp(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*'), '[jwt]'),
    (RegExp(r'(token=)[^&\s]+'), r'$1[redacted]'),
    (RegExp(r'\+?251[79]\d{8}'), '[phone]'),
    (RegExp(r'\b0[79]\d{8}\b'), '[phone]'),
    (RegExp(r'\b0[79](?:[ -]?\d{2}){4}\b'), '[phone]'),
    (RegExp(r'\b\d{4,6}\b'), '[code]'),
  ];

  /// Redacts phone numbers, tokens and codes from [text].
  @visibleForTesting
  static String scrub(String text) {
    var out = text;
    for (final (pattern, replacement) in _patterns) {
      out = out.replaceAllMapped(pattern, (m) {
        if (replacement.contains(r'$1')) {
          return replacement.replaceFirst(r'$1', m.group(1)!);
        }
        return replacement;
      });
    }
    return out;
  }
}
