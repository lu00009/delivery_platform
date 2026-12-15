import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

/// "Now", replaceable in tests (opening hours, next opening time).
final clockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// No automatic provider retry: the API client already retries reads on
/// network errors, and screens show the error with a Retry button.
Duration? noRetry(int retryCount, Object error) => null;

/// The customer's saved addresses (`GET /me/addresses`), default first.
final savedAddressesProvider = FutureProvider.autoDispose<List<Address>>(
  (ref) => ref.watch(addressApiProvider).list(),
  retry: noRetry,
);

/// Opens the phone app at [number] (a `tel:` link). False if it could not.
typedef PhoneDialer = Future<bool> Function(String number);

final phoneDialerProvider = Provider<PhoneDialer>(
  (ref) => (number) async {
    try {
      return await launchUrl(Uri(scheme: 'tel', path: number));
    } on Object {
      return false;
    }
  },
);
