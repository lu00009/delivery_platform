import 'dart:async';

import 'package:flutter/foundation.dart';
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
/// SHA-1, and an iOS client (see mobile/README.md).
class GoogleSignInAuth implements GoogleAuth {
  GoogleSignInAuth({required this.serverClientId, this.iosClientId = ''});

  final String serverClientId;
  final String iosClientId;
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

  @override
  Future<String?> signIn() async {
    if (!isAvailable) {
      throw const UnknownFailure('google sign-in not configured');
    }
    try {
      await _init();
      final account = await GoogleSignIn.instance.authenticate(
        scopeHint: const ['email'],
      );
      final idToken = account.authentication.idToken;
      if (idToken == null) {
        throw const UnknownFailure('no id token');
      }
      return idToken;
    } on GoogleSignInException catch (e) {
      switch (e.code) {
        case GoogleSignInExceptionCode.canceled:
        case GoogleSignInExceptionCode.interrupted:
          return null;
        case GoogleSignInExceptionCode.uiUnavailable:
          throw const NoConnectionFailure();
        default:
          // Configuration errors (wrong SHA-1, client ID): report, never show.
          throw UnknownFailure('google sign-in failed: ${e.code.name}');
      }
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
