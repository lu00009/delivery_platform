import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../errors/app_failure.dart';
import '../models/user.dart';
import '../providers.dart';
import 'auth_tokens.dart';
import 'token_store.dart';

/// Where the user is in the session lifecycle.
@immutable
sealed class SessionState {
  const SessionState();
}

/// Reading the stored session at start-up.
final class SessionLoading extends SessionState {
  const SessionLoading();
}

/// No session. [reason] is set when the session ended on its own
/// ([SessionExpiredFailure]), so the sign-in screen can say why.
final class SignedOut extends SessionState {
  const SignedOut({this.reason});
  final AppFailure? reason;
}

final class SignedIn extends SessionState {
  const SignedIn(this.user);
  final AuthUser user;

  /// Google sign-ups have no phone until they add one.
  bool get needsPhone => !user.phoneVerified;
}

final sessionProvider = NotifierProvider<SessionController, SessionState>(
  SessionController.new,
);

/// Owns the session: restores it at start-up, stores tokens and user after
/// sign-in, and clears everything on sign-out or when the refresh fails.
class SessionController extends Notifier<SessionState> {
  static const _userKey = 'auth.user';

  final List<Future<void> Function()> _beforeSignOut = [];

  TokenStore get _tokens => ref.read(tokenStoreProvider);
  FlutterSecureStorage get _storage => ref.read(secureStorageProvider);

  @override
  SessionState build() {
    unawaited(_restore());
    return const SessionLoading();
  }

  Future<void> _restore() async {
    try {
      final tokens = await _tokens.read();
      final raw = await _storage.read(key: _userKey);
      if (tokens == null || raw == null) {
        state = const SignedOut();
        return;
      }
      final user = AuthUser.fromJson(jsonDecode(raw) as Map<String, Object?>);
      state = SignedIn(user);
      unawaited(refreshUser());
    } on Object {
      // Unreadable keystore (e.g. restored backup on a new device): start over.
      await _clearLocal();
      state = const SignedOut();
    }
  }

  /// After `/auth/otp/verify` or `/auth/google`.
  Future<void> completeSignIn(SignInResult result) async {
    await _tokens.write(
      AuthTokens(
        accessToken: result.accessToken,
        refreshToken: result.refreshToken,
      ),
    );
    await _saveUser(result.user);
    state = SignedIn(result.user);
  }

  /// After `/me/phone/otp/verify`.
  Future<void> updateUser(AuthUser user) async {
    await _saveUser(user);
    state = SignedIn(user);
  }

  /// Reloads the user from `GET /me` (role, status, phone may change on the
  /// server). Errors are ignored: the stored user stays until the next try.
  Future<void> refreshUser() async {
    if (state is! SignedIn) {
      return;
    }
    try {
      final p = await ref.read(authApiProvider).me();
      await updateUser(
        AuthUser(
          id: p.id,
          phone: p.phone,
          phoneVerified: p.phoneVerified,
          role: p.role,
          status: p.status,
          fullName: p.fullName,
        ),
      );
    } on AppFailure {
      // Offline or the session ended (handled by onSessionExpired).
    }
  }

  /// Runs [hook] at the start of every [signOut], while the session is still
  /// valid (e.g. to unregister the push token). Errors in it are ignored.
  /// Returns a function that removes it.
  void Function() addBeforeSignOut(Future<void> Function() hook) {
    _beforeSignOut.add(hook);
    return () => _beforeSignOut.remove(hook);
  }

  /// Signs out on the server (best effort) and on the device.
  Future<void> signOut() async {
    for (final hook in List.of(_beforeSignOut)) {
      try {
        await hook();
      } on Object {
        // Best effort, like the logout call below.
      }
    }
    final tokens = await _tokens.read();
    if (tokens != null) {
      try {
        await ref.read(authApiProvider).logout(tokens.refreshToken);
      } on AppFailure {
        // Offline: the refresh token expires on its own; forget it locally.
      }
    }
    await ref.read(googleAuthProvider).signOut();
    await _clearLocal();
    state = const SignedOut();
  }

  /// Called by the API client when the refresh token is rejected.
  void onSessionExpired() {
    unawaited(_clearLocal());
    state = const SignedOut(reason: SessionExpiredFailure());
  }

  Future<void> _saveUser(AuthUser user) =>
      _storage.write(key: _userKey, value: jsonEncode(user.toJson()));

  Future<void> _clearLocal() async {
    await _tokens.clear();
    await _storage.delete(key: _userKey);
  }
}
