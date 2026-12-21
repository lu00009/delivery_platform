import 'dart:convert';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

/// A payment the customer started and has not seen settle, saved on the
/// device before the payment page opens, so a restart after the app was
/// killed during payment can show its status again.
@immutable
class PendingPayment {
  const PendingPayment({
    required this.paymentId,
    required this.startedAt,
    this.checkoutGroupId,
    this.parcelId,
  });

  /// The server cancels unpaid orders after 30 minutes; past that there is
  /// nothing left to wait for.
  static const recentFor = Duration(minutes: 30);

  final String paymentId;

  /// One of [checkoutGroupId] (orders) and [parcelId] (a package) is set.
  final String? checkoutGroupId;
  final String? parcelId;
  final DateTime startedAt;

  bool isRecent(DateTime now) => now.difference(startedAt) < recentFor;

  Map<String, Object?> toJson() => {
    'payment_id': paymentId,
    'checkout_group_id': checkoutGroupId,
    'parcel_id': parcelId,
    'started_at': startedAt.toUtc().toIso8601String(),
  };

  static PendingPayment? tryParse(Object? json) {
    if (json is! Map<String, Object?>) {
      return null;
    }
    final id = json['payment_id'];
    final group = json['checkout_group_id'];
    final parcel = json['parcel_id'];
    final at = DateTime.tryParse('${json['started_at']}');
    if (id is! String ||
        (group is! String && parcel is! String) ||
        at == null) {
      return null;
    }
    return PendingPayment(
      paymentId: id,
      checkoutGroupId: group is String ? group : null,
      parcelId: parcel is String ? parcel : null,
      startedAt: at,
    );
  }
}

final pendingPaymentProvider =
    NotifierProvider<PendingPaymentController, PendingPayment?>(
      PendingPaymentController.new,
    );

class PendingPaymentController extends Notifier<PendingPayment?> {
  static const _key = 'customer.pending_payment';

  @override
  PendingPayment? build() {
    ref.listen(sessionProvider, (previous, next) {
      if (previous is SignedIn && next is SignedOut) {
        clear();
      }
    });
    final raw = ref.read(sharedPreferencesProvider).getString(_key);
    if (raw == null) {
      return null;
    }
    try {
      return PendingPayment.tryParse(jsonDecode(raw));
    } on FormatException {
      return null;
    }
  }

  /// Saved before the payment page opens (awaited, so a kill right after
  /// still finds it).
  Future<void> save(PaymentSession session, DateTime now) async {
    final pending = PendingPayment(
      paymentId: session.paymentId,
      checkoutGroupId: session.checkoutGroupId,
      parcelId: session.parcelId,
      startedAt: now,
    );
    state = pending;
    await ref
        .read(sharedPreferencesProvider)
        .setString(_key, jsonEncode(pending.toJson()));
  }

  /// Once the customer has seen a final status.
  void clear([String? paymentId]) {
    if (paymentId != null && state?.paymentId != paymentId) {
      return;
    }
    state = null;
    ref.read(sharedPreferencesProvider).remove(_key).ignore();
  }
}

/// Opens a provider's checkout page.
abstract interface class PaymentLauncher {
  /// False when no browser could open [url].
  Future<bool> open(Uri url, {required bool external});
}

/// In-app browser (Custom Tabs / SFSafariViewController), or the external
/// app or browser when the provider needs it (telebirr hands over to its
/// own app).
class UrlPaymentLauncher implements PaymentLauncher {
  const UrlPaymentLauncher();

  @override
  Future<bool> open(Uri url, {required bool external}) async {
    try {
      return await launchUrl(
        url,
        mode: external
            ? LaunchMode.externalApplication
            : LaunchMode.inAppBrowserView,
      );
    } on PlatformException {
      return false;
    }
  }
}

final paymentLauncherProvider = Provider<PaymentLauncher>(
  (ref) => const UrlPaymentLauncher(),
);

/// Whether the provider's page must open outside the app.
bool opensExternally(PaymentProviderName provider) =>
    provider == PaymentProviderName.telebirr;
