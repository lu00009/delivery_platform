import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:go_router/go_router.dart';

import '../auth/session.dart';
import '../auth/ui/otp_code_screen.dart';
import '../auth/ui/phone_entry_screen.dart';
import '../demo/component_gallery.dart';
import '../l10n/locale_controller.dart';
import '../l10n/localization.dart';
import '../providers.dart';
import '../realtime/realtime_providers.dart';
import '../theme/theme_controller.dart';
import '../ui/states.dart';
import 'deep_link.dart';

/// The app shell shared by customer, courier and merchant: theme (follows the
/// system unless overridden), language, the sign-in flow and the routes.
///
/// [home] is the app's own first screen (`/`). The sign-in screens are at
/// `/sign-in`, adding a phone at `/add-phone`, the component gallery at
/// `/gallery`.
///
/// [redirect] replaces the default guard ([sessionRedirect]); an app that adds
/// its own steps (e.g. onboarding) calls [sessionRedirect] from it. The router
/// re-runs the guard when the session or any provider in [refreshOn] changes.
///
/// [services] are providers kept alive while the app runs (e.g. push
/// notifications). A location set in [deepLinkProvider] is pushed once the
/// user is signed in and on a screen where [canOpenDeepLink] is true.
class AdamaGoApp extends ConsumerStatefulWidget {
  const AdamaGoApp({
    super.key,
    required this.home,
    this.extraRoutes = const [],
    this.redirect,
    this.refreshOn = const [],
    this.services = const [],
    this.canOpenDeepLink = defaultCanOpenDeepLink,
  });

  final WidgetBuilder home;
  final List<RouteBase> extraRoutes;
  final AppRedirect? redirect;
  final List<ProviderListenable<Object?>> refreshOn;
  final List<ProviderListenable<Object?>> services;
  final bool Function(String location) canOpenDeepLink;

  @override
  ConsumerState<AdamaGoApp> createState() => _AdamaGoAppState();
}

class _AdamaGoAppState extends ConsumerState<AdamaGoApp> {
  final _sessionChanges = ValueNotifier<int>(0);
  late final GoRouter _router = GoRouter(
    initialLocation: '/splash',
    refreshListenable: _sessionChanges,
    redirect: (context, state) {
      final location = state.matchedLocation;
      final custom = widget.redirect;
      return custom != null
          ? custom(ref, location)
          : sessionRedirect(ref.read(sessionProvider), location);
    },
    routes: [
      GoRoute(
        path: '/splash',
        builder: (_, _) => const Scaffold(body: AgLoadingState()),
      ),
      GoRoute(
        path: '/sign-in',
        builder: (_, _) => const PhoneEntryScreen(flow: PhoneFlow.signIn),
        routes: [
          GoRoute(
            path: 'code',
            builder: (_, state) => OtpCodeScreen(args: state.extra! as OtpArgs),
          ),
        ],
      ),
      GoRoute(
        path: '/add-phone',
        builder: (_, _) => const PhoneEntryScreen(flow: PhoneFlow.addPhone),
        routes: [
          GoRoute(
            path: 'code',
            builder: (_, state) => OtpCodeScreen(args: state.extra! as OtpArgs),
          ),
        ],
      ),
      GoRoute(path: '/', builder: (context, _) => widget.home(context)),
      GoRoute(
        path: '/gallery',
        builder: (_, _) => const ComponentGalleryScreen(),
      ),
      ...widget.extraRoutes,
    ],
  );

  @override
  void initState() {
    super.initState();
    _router.routerDelegate.addListener(_openDeepLinkSoon);
  }

  @override
  void dispose() {
    _router.routerDelegate.removeListener(_openDeepLinkSoon);
    _router.dispose();
    _sessionChanges.dispose();
    super.dispose();
  }

  /// After the current navigation (or provider change) has finished.
  void _openDeepLinkSoon() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || ref.read(deepLinkProvider) == null) {
        return;
      }
      if (ref.read(sessionProvider) is! SignedIn) {
        return;
      }
      final here = _router.routerDelegate.currentConfiguration.uri.path;
      if (!widget.canOpenDeepLink(here)) {
        return;
      }
      final link = ref.read(deepLinkProvider.notifier).take();
      if (link != null && link != here) {
        unawaited(_router.push<void>(link));
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(sessionProvider, (_, _) => _sessionChanges.value++);
    ref.listen(deepLinkProvider, (_, _) => _openDeepLinkSoon());
    for (final service in widget.services) {
      ref.watch(service);
    }
    for (final provider in widget.refreshOn) {
      ref.listen(provider, (_, _) => _sessionChanges.value++);
    }
    // Keep the realtime connection alive while signed in.
    ref.watch(realtimeClientProvider);
    final config = ref.watch(appConfigProvider);
    final language = ref.watch(effectiveLanguageProvider);
    final themes = adamaGoThemes(language);
    return MaterialApp.router(
      title: config.appName,
      debugShowCheckedModeBanner: false,
      theme: themes.light,
      darkTheme: themes.dark,
      themeMode: ref.watch(themeModeProvider),
      locale: localeOf(language),
      supportedLocales: supportedLocales,
      localizationsDelegates: localizationsDelegates,
      routerConfig: _router,
      scaffoldMessengerKey: rootScaffoldMessengerKey,
    );
  }
}

/// An app's route guard: the location to go to instead of [location], or null
/// to stay. Read providers with `ref.read`.
typedef AppRedirect = String? Function(WidgetRef ref, String location);

/// Route guard: loading → `/splash`; signed out → `/sign-in`; signed in on
/// a sign-in page → `/add-phone` if the account has no phone, else `/`.
String? sessionRedirect(SessionState session, String location) {
  final inSignIn = location.startsWith('/sign-in');
  return switch (session) {
    SessionLoading() => location == '/splash' ? null : '/splash',
    SignedOut() => inSignIn ? null : '/sign-in',
    SignedIn(:final needsPhone) when inSignIn || location == '/splash' =>
      needsPhone ? '/add-phone' : '/',
    SignedIn() => null,
  };
}

/// Opens the add-phone step, e.g. after a `PHONE_REQUIRED` error.
void openAddPhone(BuildContext context) => context.push('/add-phone');
