import 'dart:convert';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../support/fake_adapter.dart';

const _webClientId = 'web.apps.googleusercontent.com';

class _NoGoogle implements GoogleAuth {
  @override
  bool get isAvailable => false;

  @override
  Future<String?> signIn() async => null;

  @override
  Future<void> signOut() async {}
}

void main() {
  late FakeAdapter adapter;
  // `test_code` in the OTP request response (a testing server), or null.
  String? testCode;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    testCode = null;
    adapter = FakeAdapter((o) async {
      switch (o.path) {
        case 'auth/otp/request':
          return jsonBody(200, {
            'expires_in': 300,
            'resend_after': 60,
            'test_code': testCode,
          });
        case 'auth/otp/verify':
          final body = o.data as Map<String, Object?>;
          return body['code'] == '123456'
              ? jsonBody(200, {...tokenPair('a', 'r'), 'is_new_user': true})
              : envelope(
                  401,
                  'OTP_INVALID',
                  details: {'attempts_remaining': 4},
                );
        case 'auth/google':
          final body = o.data as Map<String, Object?>;
          return body['id_token'] == 'good-token'
              ? jsonBody(200, {...tokenPair('a', 'r'), 'is_new_user': true})
              : envelope(401, 'GOOGLE_TOKEN_INVALID');
        case 'me':
          return envelope(503, 'HTTP_503');
      }
      return envelope(404, 'NOT_FOUND');
    });
  });

  // `google`: what the Google plugin answers; null hides the Google button.
  Future<ProviderContainer> pumpApp(
    WidgetTester tester, {
    Future<String?> Function()? google,
  }) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final config = AppConfig(
      flavor: Flavor.dev,
      appName: 'Test',
      roleHint: RoleHint.courier,
      apiBaseUrl: 'https://api.test/api/v1',
      wsUrl: 'wss://api.test/ws',
      googleServerClientId: google == null ? '' : _webClientId,
    );
    final store = InMemoryTokenStore();
    tester.view
      ..physicalSize = const Size(360, 800)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          appConfigProvider.overrideWithValue(config),
          sharedPreferencesProvider.overrideWithValue(prefs),
          tokenStoreProvider.overrideWithValue(store),
          googleAuthProvider.overrideWithValue(
            google == null
                ? _NoGoogle()
                : GoogleSignInAuth(
                    serverClientId: _webClientId,
                    requestIdToken: google,
                  ),
          ),
          realtimeClientProvider.overrideWithValue(null),
          dioProvider.overrideWith(
            (ref) => createApiClient(
              baseUrl: config.apiBaseUrl,
              tokenStore: store,
              languageCode: () => 'en',
              onSessionExpired: () {},
              adapter: adapter,
              retrySleep: (_) async {},
            ),
          ),
        ],
        child: AdamaGoApp(home: (_) => const Text('HOME')),
      ),
    );
    await tester.pumpAndSettle();
    return ProviderScope.containerOf(tester.element(find.byType(AdamaGoApp)));
  }

  testWidgets('phone → code → signed in, with validation and errors', (
    tester,
  ) async {
    final container = await pumpApp(tester);
    final l = await CoreLocalizations.delegate.load(const Locale('en'));

    // Which app this is: its name (the courier and merchant apps look the same
    // below it).
    expect(find.text('Test'), findsOneWidget);
    expect(find.byIcon(AgIcons.motorcycle), findsOneWidget);

    // Signed out: the sign-in screen, without Google (not configured).
    expect(find.text(l.authSignInTitle), findsOneWidget);
    expect(find.text(l.authContinueWithGoogle), findsNothing);

    // Empty and invalid numbers are caught before any request.
    await tester.tap(find.text(l.authSendCode));
    await tester.pumpAndSettle();
    expect(find.text(l.authPhoneRequired), findsOneWidget);
    await tester.enterText(find.byType(TextField), '0811223344');
    await tester.tap(find.text(l.authSendCode));
    await tester.pumpAndSettle();
    expect(find.text(l.errorInvalidPhone), findsOneWidget);
    expect(adapter.requests, isEmpty);

    // Valid number: the code is requested in E.164.
    await tester.enterText(find.byType(TextField), '0911223344');
    await tester.tap(find.text(l.authSendCode));
    await tester.pumpAndSettle();
    final request = adapter.to('auth/otp/request').single;
    expect(request.data, {'phone': '+251911223344', 'purpose': 'login'});
    expect(find.text(l.authCodeSentTo('09 11 22 33 44')), findsOneWidget);
    expect(find.text(l.authResendIn(60)), findsOneWidget);
    // A real server sends no test code, so none is shown.
    expect(find.text(l.authUseTestCode), findsNothing);

    // Countdown.
    await tester.pump(const Duration(seconds: 3));
    expect(find.text(l.authResendIn(57)), findsOneWidget);

    // Wrong code: localized message with attempts left, not the server text.
    await tester.enterText(find.byType(TextField), '000000');
    await tester.pumpAndSettle();
    expect(find.text(l.errorOtpInvalidAttempts(4)), findsOneWidget);
    expect(find.textContaining('server text'), findsNothing);

    // Right code: signed in as a courier, tokens stored, home shown.
    await tester.enterText(find.byType(TextField), '123456');
    await tester.pumpAndSettle();
    final verify =
        adapter.to('auth/otp/verify').last.data as Map<String, Object?>;
    expect(verify['role_hint'], 'courier');
    expect(verify['device_id'], isA<String>());
    expect(container.read(sessionProvider), isA<SignedIn>());
    expect(await container.read(tokenStoreProvider).read(), isNotNull);
    expect(find.text('HOME'), findsOneWidget);
    // The user is kept for the next start.
    final stored = await const FlutterSecureStorage().read(key: 'auth.user');
    expect((jsonDecode(stored!) as Map)['phone'], '+251911223344');

    // Let the countdown timer of the popped screen end.
    await tester.pump(const Duration(seconds: 60));
  });

  testWidgets('a testing server\'s code is shown and can be used', (
    tester,
  ) async {
    testCode = '123456';
    final container = await pumpApp(tester);
    final l = await CoreLocalizations.delegate.load(const Locale('en'));

    await tester.enterText(find.byType(TextField), '0911223344');
    await tester.tap(find.text(l.authSendCode));
    await tester.pumpAndSettle();
    expect(find.text(l.authTestCode('123456')), findsOneWidget);

    await tester.tap(find.text(l.authUseTestCode));
    await tester.pumpAndSettle();
    final verify =
        adapter.to('auth/otp/verify').single.data as Map<String, Object?>;
    expect(verify['code'], '123456');
    expect(container.read(sessionProvider), isA<SignedIn>());

    await tester.pump(const Duration(seconds: 60));
  });

  group('Google', () {
    Future<CoreLocalizations> tapGoogle(
      WidgetTester tester,
      Future<String?> Function() google,
    ) async {
      await pumpApp(tester, google: google);
      final l = await CoreLocalizations.delegate.load(const Locale('en'));
      await tester.tap(find.text(l.authContinueWithGoogle));
      await tester.pumpAndSettle();
      return l;
    }

    testWidgets('signs in with the ID token', (tester) async {
      await tapGoogle(tester, () async => 'good-token');

      final body =
          adapter.to('auth/google').single.data as Map<String, Object?>;
      expect(body['id_token'], 'good-token');
      expect(body['role_hint'], 'courier');
      expect(find.text('HOME'), findsOneWidget);
    });

    testWidgets('a closed dialog shows nothing and can be opened again', (
      tester,
    ) async {
      var opened = 0;
      final l = await tapGoogle(tester, () {
        opened++;
        throw const GoogleSignInException(
          code: GoogleSignInExceptionCode.canceled,
        );
      });

      expect(find.byType(AgBanner), findsNothing);
      expect(find.text(l.authSignInTitle), findsOneWidget);
      expect(adapter.requests, isEmpty);

      await tester.tap(find.text(l.authContinueWithGoogle));
      await tester.pumpAndSettle();
      expect(opened, 2);
    });

    testWidgets('no connection says so', (tester) async {
      final l = await tapGoogle(
        tester,
        () => throw const GoogleSignInException(
          code: GoogleSignInExceptionCode.unknownError,
          description: '7: NETWORK_ERROR',
        ),
      );
      expect(find.text(l.errorNoConnection), findsOneWidget);
    });

    testWidgets('no connection reported as a platform error (iOS)', (
      tester,
    ) async {
      final l = await tapGoogle(
        tester,
        () => throw PlatformException(code: 'NSURLErrorDomain: -1009'),
      );
      expect(find.text(l.errorNoConnection), findsOneWidget);
    });

    testWidgets('a wrong set-up shows a friendly message, the hint is logged', (
      tester,
    ) async {
      final log = <String>[];
      final original = debugPrint;
      debugPrint = (message, {wrapWidth}) => log.add(message ?? '');
      final CoreLocalizations l;
      try {
        l = await tapGoogle(
          tester,
          () => throw const GoogleSignInException(
            code: GoogleSignInExceptionCode.unknownError,
            description: '10: DEVELOPER_ERROR',
          ),
        );
      } finally {
        debugPrint = original; // before the test ends: the binding checks it
      }

      expect(find.text(l.errorGoogleSignInFailed), findsOneWidget);
      expect(find.textContaining('DEVELOPER_ERROR'), findsNothing);
      expect(log.join(), contains('check SHA-1 fingerprints'));
    });

    testWidgets('a token the API refuses is not called an expired session', (
      tester,
    ) async {
      final l = await tapGoogle(tester, () async => 'bad-token');
      expect(find.text(l.errorGoogleSignInFailed), findsOneWidget);
      expect(find.text(l.errorSessionExpired), findsNothing);
    });
  });
}
