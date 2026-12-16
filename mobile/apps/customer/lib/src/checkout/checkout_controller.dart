import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../cart/cart_providers.dart';
import '../location/delivery_location.dart';
import '../payment/pending_payment.dart';
import '../providers.dart';

/// What the checkout screen shows.
@immutable
class CheckoutState {
  const CheckoutState({
    this.loadingAddress = true,
    this.addressFailure,
    this.address,
    this.quote,
    this.quoting = false,
    this.quoteFailure,
    this.promoFailure,
    this.method = PaymentMethod.chapa,
    this.paying = false,
    this.payFailure,
    this.pricesUpdated = false,
    this.placed = false,
  });

  final bool loadingAddress;
  final AppFailure? addressFailure;

  /// Null when the customer has no saved address yet.
  final Address? address;

  /// The prices shown, and the only ones Pay can place. Null while there is
  /// no valid quote (Pay is off).
  final Quote? quote;
  final bool quoting;
  final AppFailure? quoteFailure;

  /// The promo code just tried was refused; [quote] is the last good one.
  final AppFailure? promoFailure;
  final PaymentMethod method;
  final bool paying;
  final AppFailure? payFailure;

  /// The quote was renewed with different numbers: the customer must look
  /// at the new total and tap Pay again.
  final bool pricesUpdated;

  /// The orders exist: address, promo and method can no longer change.
  final bool placed;

  bool get canPay => quote != null && !quoting && !paying;

  CheckoutState copyWith({
    bool? loadingAddress,
    ValueGetter<AppFailure?>? addressFailure,
    ValueGetter<Address?>? address,
    ValueGetter<Quote?>? quote,
    bool? quoting,
    ValueGetter<AppFailure?>? quoteFailure,
    ValueGetter<AppFailure?>? promoFailure,
    PaymentMethod? method,
    bool? paying,
    ValueGetter<AppFailure?>? payFailure,
    bool? pricesUpdated,
    bool? placed,
  }) => CheckoutState(
    loadingAddress: loadingAddress ?? this.loadingAddress,
    addressFailure: addressFailure == null
        ? this.addressFailure
        : addressFailure(),
    address: address == null ? this.address : address(),
    quote: quote == null ? this.quote : quote(),
    quoting: quoting ?? this.quoting,
    quoteFailure: quoteFailure == null ? this.quoteFailure : quoteFailure(),
    promoFailure: promoFailure == null ? this.promoFailure : promoFailure(),
    method: method ?? this.method,
    paying: paying ?? this.paying,
    payFailure: payFailure == null ? this.payFailure : payFailure(),
    pricesUpdated: pricesUpdated ?? this.pricesUpdated,
    placed: placed ?? this.placed,
  );
}

final checkoutProvider =
    NotifierProvider.autoDispose<CheckoutController, CheckoutState>(
      CheckoutController.new,
    );

/// Quote → place → initiate payment.
///
/// - The quote is renewed when it expires while the screen is open, and when
///   placing answers `QUOTE_EXPIRED`: if the numbers are the same, placing
///   continues with the new quote; otherwise the customer sees the new total
///   first (SRS rule 9). `QUOTE_CHANGED` always stops for review.
/// - `POST /checkout/place` gets one Idempotency-Key per attempt (quote and
///   method), reused when Pay is tapped again after a failure, so the orders
///   are placed once. Once placed, Pay only retries the payment start, with
///   its own key per checkout.
class CheckoutController extends Notifier<CheckoutState> {
  static const _uuid = Uuid();

  /// Renew a quote no sooner than this, even if the server's clock is ahead.
  static const _minRenewal = Duration(seconds: 30);

  Timer? _expiry;
  int _quoteRun = 0;
  String? _placeKey;
  Object? _placeKeyFor;
  PlacedCheckout? _placed;
  String? _payKey;
  String? _payKeyFor;

  @override
  CheckoutState build() {
    ref.onDispose(() => _expiry?.cancel());
    Future.microtask(_loadAddress);
    return const CheckoutState();
  }

  /// The delivery location's saved address, else the default, else the first.
  Future<void> _loadAddress() async {
    if (!ref.mounted) {
      return;
    }
    state = state.copyWith(loadingAddress: true, addressFailure: () => null);
    try {
      final list = await ref.read(addressApiProvider).list();
      if (!ref.mounted) {
        return;
      }
      final preferred = ref.read(deliveryLocationProvider)?.addressId;
      final address =
          list.where((a) => a.id == preferred).firstOrNull ??
          list.where((a) => a.isDefault).firstOrNull ??
          list.firstOrNull;
      state = state.copyWith(loadingAddress: false, address: () => address);
      if (address != null) {
        await _quote(promo: null);
      }
    } on Object catch (e) {
      if (ref.mounted) {
        state = state.copyWith(
          loadingAddress: false,
          addressFailure: () => AppFailure.from(e),
        );
      }
    }
  }

  /// Retry whatever failed to load.
  Future<void> retry() {
    if (state.address == null) {
      return _loadAddress();
    }
    return _quote(promo: state.quote?.promoCode);
  }

  Future<void> setAddress(Address address) async {
    if (state.placed) {
      return;
    }
    final promo = state.quote?.promoCode;
    state = state.copyWith(address: () => address, quote: () => null);
    await _quote(promo: promo);
  }

  void setMethod(PaymentMethod method) {
    if (!state.placed) {
      state = state.copyWith(method: method);
    }
  }

  /// Quotes again with [code]; a refused code keeps the last quote.
  Future<void> applyPromo(String code) async {
    final trimmed = code.trim();
    if (trimmed.isEmpty || state.placed) {
      return;
    }
    await _quote(promo: trimmed);
  }

  Future<void> removePromo() async {
    if (!state.placed) {
      await _quote(promo: null);
    }
  }

  /// `POST /checkout/quote`. Returns the new quote, or null when it failed
  /// (or a newer quote request replaced this one).
  Future<Quote?> _quote({required String? promo}) async {
    final address = state.address;
    if (address == null) {
      return null;
    }
    final run = ++_quoteRun;
    _expiry?.cancel();
    state = state.copyWith(
      quoting: true,
      quoteFailure: () => null,
      promoFailure: () => null,
    );
    try {
      final quote = await ref
          .read(checkoutApiProvider)
          .quote(addressId: address.id, promoCode: promo);
      if (!ref.mounted || run != _quoteRun) {
        return null;
      }
      state = state.copyWith(quoting: false, quote: () => quote);
      _scheduleRenewal(quote);
      return quote;
    } on AppFailure catch (f) {
      if (!ref.mounted || run != _quoteRun) {
        return null;
      }
      final promoRefused =
          promo != null &&
          promo != state.quote?.promoCode &&
          f is ServerFailure &&
          f.code.startsWith('PROMO_');
      state = promoRefused
          ? state.copyWith(quoting: false, promoFailure: () => f)
          : state.copyWith(
              quoting: false,
              quote: () => null,
              quoteFailure: () => f,
            );
      if (promoRefused && state.quote != null) {
        _scheduleRenewal(state.quote!);
      }
      return null;
    }
  }

  void _scheduleRenewal(Quote quote) {
    _expiry?.cancel();
    final left = quote.expiresAt.difference(ref.read(clockProvider)());
    _expiry = Timer(left < _minRenewal ? _minRenewal : left, () async {
      if (state.paying || state.placed) {
        return;
      }
      final fresh = await _quote(promo: quote.promoCode);
      if (fresh != null && !_sameAmounts(fresh, quote) && ref.mounted) {
        state = state.copyWith(pricesUpdated: true);
      }
    });
  }

  /// Same numbers for the customer (only the id and expiry differ).
  static bool _sameAmounts(Quote a, Quote b) {
    final epoch = DateTime.utc(1970);
    return a.copyWith(quoteId: '', expiresAt: epoch) ==
        b.copyWith(quoteId: '', expiresAt: epoch);
  }

  /// Places the orders (once) and starts the payment. Returns the payment to
  /// open, or null when the customer must look at the screen again.
  Future<PaymentSession?> pay() async {
    final quote = state.quote;
    if (quote == null || state.paying || state.quoting) {
      return null;
    }
    state = state.copyWith(
      paying: true,
      payFailure: () => null,
      pricesUpdated: false,
    );
    try {
      final placed = _placed ?? await _place(quote, renewOnExpiry: true);
      if (placed == null) {
        return null;
      }
      final session = await _initiate(placed);
      return session;
    } on AppFailure catch (f) {
      if (ref.mounted && f is! CancelledFailure) {
        state = state.copyWith(payFailure: () => f);
        if (f is ServerFailure && _needsCart(f.code)) {
          ref.invalidate(cartProvider);
        }
      }
      return null;
    } finally {
      if (ref.mounted) {
        state = state.copyWith(paying: false);
      }
    }
  }

  static bool _needsCart(String code) => const {
    'CART_HAS_PROBLEMS',
    'CART_EMPTY',
    'MERCHANT_CLOSED',
  }.contains(code);

  Future<PlacedCheckout?> _place(
    Quote quote, {
    required bool renewOnExpiry,
  }) async {
    final attempt = (quote.quoteId, state.method);
    if (attempt != _placeKeyFor) {
      _placeKey = _uuid.v4();
      _placeKeyFor = attempt;
    }
    try {
      final placed = await ref
          .read(checkoutApiProvider)
          .place(
            quoteId: quote.quoteId,
            method: state.method,
            idempotencyKey: _placeKey!,
          );
      _placed = placed;
      _expiry?.cancel();
      if (ref.mounted) {
        state = state.copyWith(placed: true);
      }
      // The server emptied the cart.
      ref.invalidate(cartProvider);
      return placed;
    } on ServerFailure catch (f) {
      if (f.code != 'QUOTE_EXPIRED' && f.code != 'QUOTE_CHANGED') {
        rethrow;
      }
      final fresh = await _quote(promo: quote.promoCode);
      if (fresh == null || !ref.mounted) {
        return null; // The quote failure is shown.
      }
      if (f.code == 'QUOTE_EXPIRED' &&
          renewOnExpiry &&
          _sameAmounts(fresh, quote)) {
        return _place(fresh, renewOnExpiry: false);
      }
      state = state.copyWith(pricesUpdated: true);
      return null;
    }
  }

  Future<PaymentSession> _initiate(PlacedCheckout placed) async {
    if (_payKeyFor != placed.checkoutGroupId) {
      _payKey = _uuid.v4();
      _payKeyFor = placed.checkoutGroupId;
    }
    final session = await ref
        .read(paymentApiProvider)
        .initiate(
          checkoutGroupId: placed.checkoutGroupId,
          idempotencyKey: _payKey!,
        );
    await ref
        .read(pendingPaymentProvider.notifier)
        .save(session, ref.read(clockProvider)());
    return session;
  }
}
