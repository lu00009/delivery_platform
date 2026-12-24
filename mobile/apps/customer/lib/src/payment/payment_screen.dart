import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:uuid/uuid.dart';

import '../cart/cart_providers.dart';
import '../parcels/parcel_paths.dart';
import '../providers.dart';
import 'pending_payment.dart';

String paymentPath(String paymentId) =>
    '/payments/${Uri.encodeComponent(paymentId)}';

/// The status of one payment. With a fresh [session] it first opens the
/// provider's checkout page. Success is shown only when
/// `GET /payments/{id}/status` says so: coming back from the page proves
/// nothing. It polls every [pollEvery] for [pollFor], and again for
/// [pollFor] each time the app comes back to the foreground (the customer
/// returning from the payment page); after that "Check again" polls once
/// more.
class PaymentScreen extends ConsumerStatefulWidget {
  const PaymentScreen({super.key, required this.paymentId, this.session});

  static const pollEvery = Duration(seconds: 3);
  static const pollFor = Duration(minutes: 2);

  final String paymentId;

  /// Set right after `POST /payments/initiate`; null when the status is shown
  /// again (e.g. after a restart).
  final PaymentSession? session;

  @override
  ConsumerState<PaymentScreen> createState() => _PaymentScreenState();
}

enum _Phase { checking, waiting, timedOut, succeeded, failed, refunded }

class _PaymentScreenState extends ConsumerState<PaymentScreen> {
  late final AppLifecycleListener _lifecycle;

  /// The attempt shown; "Pay again" switches to the new one.
  late String _paymentId = widget.paymentId;
  late PaymentSession? _session = widget.session;
  PaymentState? _status;
  _Phase _phase = _Phase.checking;

  /// The last poll's or "Pay again"'s failure.
  AppFailure? _failure;
  bool _openFailed = false;
  bool _paying = false;

  /// One Idempotency-Key per "Pay again" attempt, reused when it is retried.
  String? _retryKey;

  /// The running poll loop; a new loop makes older ones stop.
  int _run = 0;
  Timer? _wait;

  bool get _settled =>
      _phase == _Phase.succeeded ||
      _phase == _Phase.failed ||
      _phase == _Phase.refunded;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onResume: _onResume);
    if (_session != null) {
      unawaited(_openPage());
    }
    unawaited(_poll());
  }

  @override
  void dispose() {
    _wait?.cancel();
    _lifecycle.dispose();
    super.dispose();
  }

  /// Back from the payment page (or any return to the app): a new window.
  void _onResume() {
    if (!_settled) {
      unawaited(_poll());
    }
  }

  Future<void> _openPage() async {
    final session = _session;
    if (session == null) {
      return;
    }
    final opened = await ref
        .read(paymentLauncherProvider)
        .open(
          Uri.parse(session.checkoutUrl),
          external: opensExternally(session.provider),
        );
    if (mounted) {
      setState(() => _openFailed = !opened);
    }
  }

  Future<void> _sleep(Duration d) {
    final done = Completer<void>();
    _wait = Timer(d, done.complete);
    return done.future;
  }

  Future<void> _poll() async {
    final run = ++_run;
    _wait?.cancel();
    setState(() {
      if (!_settled) {
        _phase = _status == null ? _Phase.checking : _Phase.waiting;
      }
    });
    final tries =
        PaymentScreen.pollFor.inMilliseconds ~/
        PaymentScreen.pollEvery.inMilliseconds;
    for (var i = 0; i <= tries; i++) {
      if (i > 0) {
        await _sleep(PaymentScreen.pollEvery);
      }
      if (!mounted || run != _run) {
        return;
      }
      try {
        final status = await ref.read(paymentApiProvider).status(_paymentId);
        if (!mounted || run != _run) {
          return;
        }
        final outcome = _outcomeOf(status);
        setState(() {
          _status = status;
          _failure = null;
          _phase = outcome ?? _Phase.waiting;
        });
        if (outcome != null) {
          _onSettled(outcome);
          return;
        }
      } on AppFailure catch (f) {
        if (!mounted || run != _run) {
          return;
        }
        setState(() => _failure = f);
        if (f is ServerFailure && f.statusCode == 404) {
          // Not this customer's payment (or gone): nothing to wait for.
          ref.read(pendingPaymentProvider.notifier).clear(_paymentId);
          setState(() => _phase = _Phase.timedOut);
          return;
        }
      }
    }
    if (mounted && run == _run) {
      setState(() => _phase = _Phase.timedOut);
    }
  }

  static _Phase? _outcomeOf(PaymentState s) => switch (s.status) {
    PaymentStatus.succeeded => _Phase.succeeded,
    PaymentStatus.failed || PaymentStatus.cancelled => _Phase.failed,
    PaymentStatus.refunded ||
    PaymentStatus.partiallyRefunded => _Phase.refunded,
    PaymentStatus.initiated || PaymentStatus.pending => null,
    PaymentStatus.unknown => s.isFinal ? _Phase.failed : null,
  };

  void _onSettled(_Phase outcome) {
    ref.read(pendingPaymentProvider.notifier).clear(_paymentId);
    if (outcome == _Phase.succeeded && _status?.parcelId == null) {
      ref.invalidate(cartProvider);
    }
  }

  /// A new attempt for the same checkout (or package) after a failed
  /// payment.
  Future<void> _payAgain() async {
    final group = _status?.checkoutGroupId;
    final parcel = _status?.parcelId;
    if ((group == null && parcel == null) || _paying) {
      return;
    }
    final key = _retryKey ??= const Uuid().v4();
    setState(() {
      _paying = true;
      _failure = null;
    });
    try {
      final payments = ref.read(paymentApiProvider);
      final session = group != null
          ? await payments.initiate(checkoutGroupId: group, idempotencyKey: key)
          : await payments.initiateParcel(
              parcelId: parcel!,
              idempotencyKey: key,
            );
      await ref
          .read(pendingPaymentProvider.notifier)
          .save(session, ref.read(clockProvider)());
      if (!mounted) {
        return;
      }
      // Follow the new attempt here (the server may also answer with this
      // one, e.g. when it succeeded late).
      _wait?.cancel();
      setState(() {
        _paymentId = session.paymentId;
        _session = session;
        _status = null;
        _openFailed = false;
        _retryKey = null;
      });
      unawaited(_openPage());
      unawaited(_poll());
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        setState(() => _failure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _paying = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final status = _status;
    final failure = _failure;
    final canOpen = _session != null && !_settled;
    final (icon, color, title, body) = switch (_phase) {
      _Phase.checking || _Phase.waiting => (
        AgIcons.hourglass,
        c.primary,
        l.paymentWaitingTitle,
        l.paymentWaitingBody,
      ),
      _Phase.timedOut => (
        AgIcons.hourglass,
        c.warning,
        l.paymentStillPendingTitle,
        l.paymentStillPendingBody,
      ),
      _Phase.succeeded => (
        AgIconsFill.checkCircle,
        c.success,
        l.paymentSucceededTitle,
        l.paymentSucceededBody,
      ),
      _Phase.failed => (
        AgIcons.xCircle,
        c.error,
        l.paymentFailedTitle,
        l.paymentFailedBody,
      ),
      _Phase.refunded => (
        AgIcons.info,
        c.info,
        l.paymentRefundedTitle,
        l.paymentRefundedBody,
      ),
    };
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        centerTitle: true,
        title: Text(l.paymentTitle),
        automaticallyImplyLeading: false,
      ),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s24),
          children: [
            const SizedBox(height: AdamaGoSpace.s24),
            Center(
              child: Container(
                width: 120,
                height: 120,
                decoration: BoxDecoration(
                  color: c.surface,
                  shape: BoxShape.circle,
                  border: Border.all(color: c.border),
                ),
                child: Icon(icon, size: 56, color: color),
              ),
            ),
            const SizedBox(height: AdamaGoSpace.s24),
            Text(
              title,
              style: text.headlineMedium,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: AdamaGoSpace.s8),
            Text(
              body,
              style: text.bodyMedium!.copyWith(color: c.textSecondary),
              textAlign: TextAlign.center,
            ),
            if (status != null) ...[
              const SizedBox(height: AdamaGoSpace.s24),
              AgCard(
                child: Center(
                  child: MoneyText(status.amount, style: text.titleLarge),
                ),
              ),
            ],
            if (_phase == _Phase.checking || _phase == _Phase.waiting) ...[
              const SizedBox(height: AdamaGoSpace.s24),
              const Center(child: CircularProgressIndicator()),
            ],
            if (_openFailed && !_settled) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              AgBanner(tone: StatusTone.error, message: l.paymentOpenFailed),
            ],
            if (failure != null) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              AgBanner(tone: StatusTone.error, message: failure.message(l)),
            ],
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (_phase == _Phase.timedOut) ...[
                AgButton(
                  label: l.paymentCheckAgain,
                  icon: AgIcons.arrowClockwise,
                  expand: true,
                  onPressed: () => unawaited(_poll()),
                ),
                const SizedBox(height: AdamaGoSpace.s8),
              ],
              if (_phase == _Phase.failed && status != null) ...[
                AgButton(
                  label: l.paymentPayAgain,
                  icon: AgIcons.creditCard,
                  size: AgButtonSize.pay,
                  expand: true,
                  loading: _paying,
                  onPressed: () => unawaited(_payAgain()),
                ),
                const SizedBox(height: AdamaGoSpace.s8),
              ],
              if (canOpen) ...[
                AgButton(
                  label: l.paymentOpenPage,
                  variant: AgButtonVariant.secondary,
                  expand: true,
                  onPressed: () => unawaited(_openPage()),
                ),
                const SizedBox(height: AdamaGoSpace.s8),
              ],
              if (_phase == _Phase.succeeded) ...[
                AgButton(
                  label: l.orderTrack,
                  icon: AgIcons.receipt,
                  expand: true,
                  onPressed: () {
                    final parcel = status?.parcelId;
                    if (parcel == null) {
                      context.go('/orders');
                    } else {
                      // Home underneath, so Back leaves the tracking screen.
                      context
                        ..go('/')
                        ..push(parcelPath(parcel));
                    }
                  },
                ),
                const SizedBox(height: AdamaGoSpace.s8),
              ],
              AgButton(
                label: l.paymentBackHome,
                variant: AgButtonVariant.tertiary,
                expand: true,
                onPressed: _paying ? null : () => context.go('/'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
