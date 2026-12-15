import 'dart:convert';
import 'dart:io';

import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, Object?> _arb(String lang) =>
    jsonDecode(File('lib/src/l10n/arb/app_$lang.arb').readAsStringSync())
        as Map<String, Object?>;

Set<String> _keys(Map<String, Object?> arb) =>
    arb.keys.where((k) => !k.startsWith('@')).toSet();

Set<String> _placeholders(String text) =>
    RegExp(r'\{(\w+)\}').allMatches(text).map((m) => m.group(1)!).toSet();

void main() {
  test(
    'am and om translate every English string, with the same placeholders',
    () {
      final en = _arb('en');
      for (final lang in ['am', 'om']) {
        final other = _arb(lang);
        expect(_keys(other), _keys(en), reason: lang);
        for (final key in _keys(en)) {
          expect(
            _placeholders(other[key]! as String),
            _placeholders(en[key]! as String),
            reason: '$lang $key',
          );
        }
      }
    },
  );

  group('sessionRedirect', () {
    const user = AuthUser(
      id: 'u',
      phone: '+251911223344',
      phoneVerified: true,
      role: UserRole.customer,
      status: UserStatus.active,
      fullName: null,
    );

    test('loading waits on the splash screen', () {
      expect(sessionRedirect(const SessionLoading(), '/'), '/splash');
      expect(sessionRedirect(const SessionLoading(), '/splash'), isNull);
    });

    test('signed out goes to sign-in, and may move within it', () {
      expect(sessionRedirect(const SignedOut(), '/'), '/sign-in');
      expect(sessionRedirect(const SignedOut(), '/gallery'), '/sign-in');
      expect(sessionRedirect(const SignedOut(), '/sign-in/code'), isNull);
    });

    test('signed in leaves sign-in; without a phone, to add-phone', () {
      expect(sessionRedirect(const SignedIn(user), '/sign-in/code'), '/');
      expect(sessionRedirect(const SignedIn(user), '/splash'), '/');
      expect(
        sessionRedirect(
          SignedIn(user.copyWith(phone: null, phoneVerified: false)),
          '/sign-in',
        ),
        '/add-phone',
      );
      expect(sessionRedirect(const SignedIn(user), '/gallery'), isNull);
    });
  });

  test('crash reports are scrubbed of phones, tokens and codes', () {
    const text =
        'POST /auth/otp/verify phone=+251911223344 alt 0711223344 '
        'or 09 11 22 33 44 code 481516 Authorization: Bearer abc.def.ghi '
        'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1In0.sig ws?token=xyz&a=1';
    final out = CrashReporting.scrub(text);
    for (final secret in [
      '911223344',
      '0711223344',
      '09 11 22 33 44',
      '481516',
      'abc.def.ghi',
      'eyJhbGci',
      'xyz',
    ]) {
      expect(out, isNot(contains(secret)), reason: secret);
    }
    expect(out, contains('[phone]'));
    expect(out, contains('token=[redacted]'));
  });
}
