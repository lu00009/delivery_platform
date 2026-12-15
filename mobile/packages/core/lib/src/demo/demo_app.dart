import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../bootstrap.dart';
import '../config/app_config.dart';
import '../l10n/locale_controller.dart';
import '../l10n/localization.dart';
import '../providers.dart';
import '../theme/adamago_tokens.dart';
import '../theme/theme_controller.dart';
import '../ui/buttons.dart';
import '../ui/icons.dart';
import 'component_gallery.dart';
import 'settings_controls.dart';

/// Runs the component demo (packages/core/example): no backend, no sign-in.
/// Pick the language and theme, then open the gallery (light and dark tabs).
Future<void> runComponentDemo() async {
  WidgetsFlutterBinding.ensureInitialized();
  registerFontLicenses();
  final prefs = await SharedPreferences.getInstance();
  runApp(
    ProviderScope(
      overrides: [
        appConfigProvider.overrideWithValue(
          const AppConfig(
            flavor: Flavor.dev,
            appName: 'AdamaGo components',
            roleHint: RoleHint.customer,
            apiBaseUrl: 'http://10.0.2.2:8000/api/v1',
            wsUrl: 'ws://10.0.2.2:8000/ws',
          ),
        ),
        sharedPreferencesProvider.overrideWithValue(prefs),
      ],
      child: const _DemoApp(),
    ),
  );
}

class _DemoApp extends ConsumerStatefulWidget {
  const _DemoApp();

  @override
  ConsumerState<_DemoApp> createState() => _DemoAppState();
}

class _DemoAppState extends ConsumerState<_DemoApp> {
  final _router = GoRouter(
    routes: [
      GoRoute(path: '/', builder: (_, _) => const _DemoHome()),
      GoRoute(
        path: '/gallery',
        builder: (_, _) => const ComponentGalleryScreen(),
      ),
    ],
  );

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final language = ref.watch(effectiveLanguageProvider);
    final themes = adamaGoThemes(language);
    return MaterialApp.router(
      title: ref.watch(appConfigProvider).appName,
      debugShowCheckedModeBanner: false,
      theme: themes.light,
      darkTheme: themes.dark,
      themeMode: ref.watch(themeModeProvider),
      locale: localeOf(language),
      supportedLocales: supportedLocales,
      localizationsDelegates: localizationsDelegates,
      routerConfig: _router,
    );
  }
}

class _DemoHome extends StatelessWidget {
  const _DemoHome();

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: Text(l.demoComponentGallery)),
      body: ListView(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        children: [
          Text(l.settingsLanguage, style: text.titleMedium),
          const LanguageSwitcher(),
          const SizedBox(height: AdamaGoSpace.s24),
          Text(l.settingsTheme, style: text.titleMedium),
          const SizedBox(height: AdamaGoSpace.s8),
          const ThemeModeSwitcher(),
          const SizedBox(height: AdamaGoSpace.s32),
          AgButton(
            label: l.demoComponentGallery,
            icon: AgIcons.squaresFour,
            onPressed: () => context.push('/gallery'),
            expand: true,
          ),
        ],
      ),
    );
  }
}
