import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app/adamago_app.dart';
import 'app/deep_link.dart';
import 'config/app_config.dart';
import 'crash/crash_reporting.dart';
import 'providers.dart';

/// Entry point of every app:
///
/// ```dart
/// void main() => bootstrap(roleHint: RoleHint.customer, home: (_) => const HomeScreen());
/// ```
///
/// Reads the flavor config, starts crash reporting, then runs the app inside
/// [runZonedGuarded]. Uncaught errors (zone, [FlutterError.onError],
/// [PlatformDispatcher.onError]) go to the crash reporter. [beforeRun] runs
/// after that, before the first frame (e.g. to start Firebase). [extraRoutes],
/// [redirect], [refreshOn], [services] and [canOpenDeepLink] are passed to
/// [AdamaGoApp].
void bootstrap({
  required RoleHint roleHint,
  required WidgetBuilder home,
  List<RouteBase> extraRoutes = const [],
  AppRedirect? redirect,
  List<ProviderListenable<Object?>> refreshOn = const [],
  List<ProviderListenable<Object?>> services = const [],
  bool Function(String location) canOpenDeepLink = defaultCanOpenDeepLink,
  Future<void> Function(AppConfig config)? beforeRun,
}) {
  runZonedGuarded<Future<void>>(
    () async {
      // Inside the zone, so the binding and runApp share it.
      WidgetsFlutterBinding.ensureInitialized();
      final config = AppConfig.fromEnvironment(roleHint: roleHint);
      await CrashReporting.init(config);

      FlutterError.onError = (details) {
        FlutterError.presentError(details);
        unawaited(CrashReporting.report(details.exception, details.stack));
      };
      PlatformDispatcher.instance.onError = (error, stack) {
        unawaited(CrashReporting.report(error, stack));
        return true;
      };
      registerFontLicenses();
      await beforeRun?.call(config);

      final prefs = await SharedPreferences.getInstance();
      runApp(
        ProviderScope(
          overrides: [
            appConfigProvider.overrideWithValue(config),
            sharedPreferencesProvider.overrideWithValue(prefs),
          ],
          child: AdamaGoApp(
            home: home,
            extraRoutes: extraRoutes,
            redirect: redirect,
            refreshOn: refreshOn,
            services: services,
            canOpenDeepLink: canOpenDeepLink,
          ),
        ),
      );
    },
    (error, stack) {
      if (kDebugMode) {
        debugPrint('Uncaught: $error');
      }
      unawaited(CrashReporting.report(error, stack));
    },
  );
}

/// Shows the bundled fonts' licences and icons' licences (OFL; MIT for Phosphor and
/// Fluent Emoji) on the
/// licences page.
void registerFontLicenses() {
  const families = {
    'Plus Jakarta Sans': 'PlusJakartaSans',
    'Noto Sans': 'NotoSans',
    'Noto Sans Ethiopic': 'NotoSansEthiopic',
  };
  LicenseRegistry.addLicense(() async* {
    for (final MapEntry(key: name, value: dir) in families.entries) {
      final text = await rootBundle.loadString(
        'packages/core/lib/fonts/$dir/OFL.txt',
      );
      yield LicenseEntryWithLineBreaks([name], text);
    }
    yield LicenseEntryWithLineBreaks(
      ['Phosphor Icons'],
      await rootBundle.loadString(
        'packages/core/assets/icons/phosphor/LICENSE.txt',
      ),
    );
    yield LicenseEntryWithLineBreaks(
      ['Fluent Emoji'],
      await rootBundle.loadString(
        'packages/core/assets/item_icons/LICENSE.txt',
      ),
    );
  });
}
