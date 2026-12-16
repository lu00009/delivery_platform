import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:uuid/uuid.dart';

import 'auth_tokens.dart';

/// Where the session tokens live.
abstract interface class TokenStore {
  Future<AuthTokens?> read();
  Future<void> write(AuthTokens tokens);
  Future<void> clear();
}

/// Tokens in the platform keystore (Android Keystore, iOS Keychain).
///
/// Reads are cached in memory, so the auth interceptor does not hit the
/// keystore on every request.
class SecureTokenStore implements TokenStore {
  SecureTokenStore([FlutterSecureStorage? storage])
    : _storage = storage ?? secureStorage;

  static const _access = 'auth.access_token';
  static const _refresh = 'auth.refresh_token';

  final FlutterSecureStorage _storage;
  AuthTokens? _cache;
  bool _loaded = false;

  @override
  Future<AuthTokens?> read() async {
    if (_loaded) {
      return _cache;
    }
    final access = await _storage.read(key: _access);
    final refresh = await _storage.read(key: _refresh);
    _cache = (access == null || refresh == null)
        ? null
        : AuthTokens(accessToken: access, refreshToken: refresh);
    _loaded = true;
    return _cache;
  }

  @override
  Future<void> write(AuthTokens tokens) async {
    _cache = tokens;
    _loaded = true;
    await _storage.write(key: _access, value: tokens.accessToken);
    await _storage.write(key: _refresh, value: tokens.refreshToken);
  }

  @override
  Future<void> clear() async {
    _cache = null;
    _loaded = true;
    await _storage.delete(key: _access);
    await _storage.delete(key: _refresh);
  }
}

/// For tests and the widget gallery.
class InMemoryTokenStore implements TokenStore {
  InMemoryTokenStore([this._tokens]);

  AuthTokens? _tokens;

  @override
  Future<AuthTokens?> read() async => _tokens;

  @override
  Future<void> write(AuthTokens tokens) async => _tokens = tokens;

  @override
  Future<void> clear() async => _tokens = null;
}

/// Shared keystore instance. On Android, data is encrypted with a key in the
/// Android Keystore (the plugin default since v10).
const FlutterSecureStorage secureStorage = FlutterSecureStorage(
  iOptions: IOSOptions(accessibility: KeychainAccessibility.first_unlock),
);

/// A random ID for this installation, sent as `device_id` at sign-in so the
/// server can list and revoke sessions per device. Not a hardware ID.
Future<String> installationId([FlutterSecureStorage? storage]) async {
  final s = storage ?? secureStorage;
  const key = 'device.installation_id';
  final existing = await s.read(key: key);
  if (existing != null) {
    return existing;
  }
  final id = const Uuid().v4();
  await s.write(key: key, value: id);
  return id;
}
