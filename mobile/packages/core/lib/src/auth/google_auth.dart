import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:google_sign_in/google_sign_in.dart';

import '../errors/app_failure.dart';

/// Google sign-in: shows the Google account picker and returns an ID token
/// for `POST /auth/google`.
abstract interface class GoogleAuth {
  bool get isAvailable;

  /// The ID token, or null if the user closed the dialog (not an error).
  /// Throws [AppFailure] for real failures.
  Future<String?> signIn();

  Future<void> signOut();
}

/// [GoogleAuth] with the google_sign_in plugin (Credential Manager on
/// Android, Google Sign-In SDK on iOS).
///
/// [serverClientId] is the OAuth *web* client ID: the ID token's audience,
/// which the API verifies (`GOOGLE_CLIENT_IDS`). Each app and flavor also
/// needs an OAuth *Android* client with its package name and signing
/// SHA-1, and an iOS client (see docs/GOOGLE_SIGNIN.md).
class GoogleSignInAuth implements GoogleAuth {
  GoogleSignInAuth({
    required this.serverClientId,
    this.iosClientId = '',
    @visibleForTesting Future<String?> Function()? requestIdToken,
  }) : _requestIdTokenOverride = requestIdToken;

  final String serverClientId;
  final String iosClientId;
  final Future<String?> Function()? _requestIdTokenOverride;
  Future<void>? _initialized;

  @override
  bool get isAvailable => serverClientId.isNotEmpty;

  Future<void> _init() => _initialized ??= GoogleSignIn.instance.initialize(
    clientId:
        defaultTargetPlatform == TargetPlatform.iOS && iosClientId.isNotEmpty
        ? iosClientId
        : null,
    serverClientId: serverClientId,
  );

  Future<String?> _requestIdToken() async {
    await _init();
    final account = await GoogleSignIn.instance.authenticate(
      scopeHint: const ['email'],
    );
    return account.authentication.idToken;
  }

  @override
  Future<String?> signIn() async {
    if (!isAvailable) {
      throw const GoogleSignInFailure('not configured');
    }
    try {
      final idToken = await (_requestIdTokenOverride ?? _requestIdToken)();
      if (idToken == null) {
        throw const GoogleSignInFailure('no id token');
      }
      return idToken;
    } on GoogleSignInException catch (e) {
      final failure = googleSignInFailure(e);
      if (failure is! NoConnectionFailure) {
        _debugLog(e);
      }
      if (failure is CancelledFailure) {
        return null;
      }
      throw failure;
    } on PlatformException catch (e) {
      // iOS reports what it has no code for (such as no connection) this way.
      if (_isNetworkError('${e.code} ${e.message} ${e.details}')) {
        throw const NoConnectionFailure();
      }
      throw GoogleSignInFailure('platform error ${e.code}');
    }
  }

  @override
  Future<void> signOut() async {
    if (!isAvailable || _initialized == null) {
      return;
    }
    try {
      await GoogleSignIn.instance.signOut();
    } on Object {
      // Not signed in with Google: nothing to do.
    }
  }
}

/// What the user should be told about [e]. [CancelledFailure]: nothing.
@visibleForTesting
AppFailure googleSignInFailure(GoogleSignInException e) {
  if (_isNetworkError('${e.description} ${e.details}')) {
    return const NoConnectionFailure();
  }
  if (e.code == GoogleSignInExceptionCode.canceled) {
    return const CancelledFailure();
  }
  return GoogleSignInFailure(e.code.name);
}

// The plugin has no code for a network problem, only the SDK's own text:
// "NETWORK_ERROR" and "7: " (Google Play services), NSURLErrorDomain (iOS).
final _networkError = RegExp(
  r'network|NSURLErrorDomain|(^|\D)7: |timed? ?out|offline|internet connection',
  caseSensitive: false,
);

bool _isNetworkError(String text) => _networkError.hasMatch(text);

/// Debug builds only: says what to check. A wrong SHA-1, package name or
/// client ID (Google's DEVELOPER_ERROR) is often reported on Android as
/// `canceled`, which looks the same as a closed dialog, so the hint is
/// printed for that too.
void _debugLog(GoogleSignInException e) {
  if (!kDebugMode) {
    return;
  }
  debugPrint(
    'Google sign-in: ${e.code.name}: ${e.description}. If you did not close '
    'the dialog, check SHA-1 fingerprints (docs/GOOGLE_SIGNIN.md).',
  );
}
