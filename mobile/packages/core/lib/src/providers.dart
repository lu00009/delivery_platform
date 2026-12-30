import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api/api_client.dart';
import 'api/catalog_api.dart';
import 'api/checkout_api.dart';
import 'api/courier_api.dart';
import 'api/geo_api.dart';
import 'api/merchant_api.dart';
import 'api/order_api.dart';
import 'api/parcel_api.dart';
import 'auth/auth_api.dart';
import 'auth/google_auth.dart';
import 'auth/session.dart';
import 'auth/token_store.dart';
import 'config/app_config.dart';
import 'l10n/locale_controller.dart';

/// Overridden in `bootstrap` with the app's [AppConfig].
final appConfigProvider = Provider<AppConfig>(
  (ref) => throw UnimplementedError('appConfigProvider must be overridden'),
);

/// Overridden in `bootstrap` (loaded before the first frame).
final sharedPreferencesProvider = Provider<SharedPreferences>(
  (ref) =>
      throw UnimplementedError('sharedPreferencesProvider must be overridden'),
);

final secureStorageProvider = Provider<FlutterSecureStorage>(
  (ref) => secureStorage,
);

final tokenStoreProvider = Provider<TokenStore>(
  (ref) => SecureTokenStore(ref.watch(secureStorageProvider)),
);

/// The app's API client (see [createApiClient]).
final dioProvider = Provider<Dio>((ref) {
  final config = ref.watch(appConfigProvider);
  return createApiClient(
    baseUrl: config.apiBaseUrl,
    tokenStore: ref.watch(tokenStoreProvider),
    languageCode: () => ref.read(effectiveLanguageProvider).name,
    onSessionExpired: () =>
        ref.read(sessionProvider.notifier).onSessionExpired(),
  );
});

final authApiProvider = Provider<AuthApi>(
  (ref) => AuthApi(ref.watch(dioProvider)),
);

final googleAuthProvider = Provider<GoogleAuth>((ref) {
  final config = ref.watch(appConfigProvider);
  return GoogleSignInAuth(
    serverClientId: config.googleServerClientId,
    iosClientId: config.googleIosClientId,
  );
});

final browseApiProvider = Provider<BrowseApi>(
  (ref) => BrowseApi(ref.watch(dioProvider)),
);

final addressApiProvider = Provider<AddressApi>(
  (ref) => AddressApi(ref.watch(dioProvider)),
);

final cartApiProvider = Provider<CartApi>(
  (ref) => CartApi(ref.watch(dioProvider)),
);

final checkoutApiProvider = Provider<CheckoutApi>(
  (ref) => CheckoutApi(ref.watch(dioProvider)),
);

final paymentApiProvider = Provider<PaymentApi>(
  (ref) => PaymentApi(ref.watch(dioProvider)),
);

final zoneApiProvider = Provider<ZoneApi>(
  (ref) => ZoneApi(ref.watch(dioProvider)),
);

final geoApiProvider = Provider<GeoApi>(
  (ref) => GeoApi(ref.watch(dioProvider)),
);

final orderApiProvider = Provider<OrderApi>(
  (ref) => OrderApi(ref.watch(dioProvider)),
);

final complaintApiProvider = Provider<ComplaintApi>(
  (ref) => ComplaintApi(ref.watch(dioProvider)),
);

final deviceApiProvider = Provider<DeviceApi>(
  (ref) => DeviceApi(ref.watch(dioProvider)),
);

final courierApiProvider = Provider<CourierApi>(
  (ref) => CourierApi(ref.watch(dioProvider)),
);

final parcelApiProvider = Provider<ParcelApi>(
  (ref) => ParcelApi(ref.watch(dioProvider)),
);

final uploadApiProvider = Provider<UploadApi>(
  (ref) => UploadApi(ref.watch(dioProvider)),
);

/// The merchant app's calls (store, orders, products, earnings).
final merchantApiProvider = Provider<MerchantApi>(
  (ref) => MerchantApi(ref.watch(dioProvider)),
);
