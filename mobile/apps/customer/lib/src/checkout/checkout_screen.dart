import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../cart/cart_screen.dart' show AmountLine;
import '../payment/payment_screen.dart';
import 'checkout_controller.dart';

/// Checkout: delivery address, the quote per merchant (subtotal, delivery
/// fee, service fee, discount, total), promo code, payment method, and the
/// grand total right above Pay (SRS rule 9).
class CheckoutScreen extends ConsumerStatefulWidget {
  const CheckoutScreen({super.key});

  @override
  ConsumerState<CheckoutScreen> createState() => _CheckoutScreenState();
}

class _CheckoutScreenState extends ConsumerState<CheckoutScreen> {
  final _promo = TextEditingController();

  CheckoutController get _controller => ref.read(checkoutProvider.notifier);

  @override
  void dispose() {
    _promo.dispose();
    super.dispose();
  }

  Future<void> _changeAddress() async {
    final current = ref.read(checkoutProvider).address;
    final address = await context.push<Address>(
      '/checkout/address',
      extra: current?.id,
    );
    if (address != null) {
      await _controller.setAddress(address);
    }
  }

  Future<void> _applyPromo() async {
    FocusScope.of(context).unfocus();
    await _controller.applyPromo(_promo.text);
    if (mounted && ref.read(checkoutProvider).promoFailure == null) {
      _promo.clear();
    }
  }

  Future<void> _pay() async {
    final session = await _controller.pay();
    if (session != null && mounted) {
      // The cart is gone: nothing to come back to.
      context.go(paymentPath(session.paymentId), extra: session);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final s = ref.watch(checkoutProvider);
    final addressFailure = s.addressFailure;
    Widget body;
    if (s.loadingAddress) {
      body = const _Skeleton();
    } else if (addressFailure != null) {
      body = AgErrorState(
        failure: addressFailure,
        onRetry: () => unawaited(_controller.retry()),
      );
    } else {
      body = ListView(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        children: [
          _AddressCard(
            address: s.address,
            onChange: s.placed || s.paying ? null : _changeAddress,
          ),
          const SizedBox(height: AdamaGoSpace.s16),
          if (s.pricesUpdated) ...[
            AgBanner(tone: StatusTone.warning, message: l.errorPricesUpdated),
            const SizedBox(height: AdamaGoSpace.s16),
          ],
          if (s.quoteFailure case final f?) ...[
            _QuoteFailure(
              failure: f,
              onRetry: () => unawaited(_controller.retry()),
            ),
            const SizedBox(height: AdamaGoSpace.s16),
          ],
          if (s.quote case final q?) ...[
            for (final g in q.groups) ...[
              _GroupCard(group: g),
              const SizedBox(height: AdamaGoSpace.s12),
            ],
            const SizedBox(height: AdamaGoSpace.s4),
            AgCard(
              child: _PromoField(
                controller: _promo,
                applied: q.promoCode,
                failure: s.promoFailure,
                busy: s.quoting || s.placed || s.paying,
                onApply: () => unawaited(_applyPromo()),
                onRemove: () => unawaited(_controller.removePromo()),
              ),
            ),
            const SizedBox(height: AdamaGoSpace.s16),
            AgCard(
              child: _MethodPicker(
                value: s.method,
                onChanged: s.placed || s.paying ? null : _controller.setMethod,
              ),
            ),
            const SizedBox(height: AdamaGoSpace.s16),
            _Totals(quote: q),
          ] else if (s.quoting) ...[
            const AgSkeleton(height: 160),
            const SizedBox(height: AdamaGoSpace.s12),
            const AgSkeleton(height: 120),
          ],
        ],
      );
    }
    final quote = s.quote;
    final payFailure = s.payFailure;
    return Scaffold(
      appBar: AppBar(centerTitle: true, title: Text(l.checkoutTitle)),
      body: ConnectivityBanner(child: body),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (payFailure != null) ...[
                _QuoteFailure(failure: payFailure),
                const SizedBox(height: AdamaGoSpace.s12),
              ],
              if (quote != null) ...[
                _AmountRow(
                  label: l.checkoutTotal,
                  amount: quote.total,
                  strong: true,
                ),
                const SizedBox(height: AdamaGoSpace.s12),
              ],
              AgButton(
                label: quote == null
                    ? l.checkoutTitle
                    : l.checkoutPay(formatMoney(context, quote.total)),
                icon: AgIcons.creditCard,
                size: AgButtonSize.pay,
                pill: true,
                expand: true,
                loading: s.paying,
                onPressed: s.canPay ? () => unawaited(_pay()) : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _AddressCard extends StatelessWidget {
  const _AddressCard({required this.address, required this.onChange});

  final Address? address;
  final VoidCallback? onChange;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final a = address;
    if (a == null) {
      return AgButton(
        label: l.checkoutChooseAddress,
        icon: AgIcons.mapPin,
        variant: AgButtonVariant.secondary,
        expand: true,
        onPressed: onChange,
      );
    }
    final secondary = text.bodySmall!.copyWith(color: c.textSecondary);
    return AgCard(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(AgIcons.mapPin, color: c.brand),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l.checkoutDeliverTo, style: secondary),
                Text(addressLabel(l, a.label), style: text.titleMedium),
                if (a.landmark case final landmark?)
                  Text(landmark, style: text.bodyMedium),
                Text(a.addressText, style: secondary),
                if (a.instructions case final instructions?)
                  Text(instructions, style: secondary),
                TextButton(
                  onPressed: onChange,
                  style: TextButton.styleFrom(
                    padding: EdgeInsets.zero,
                    minimumSize: const Size(48, 40),
                    alignment: Alignment.centerLeft,
                  ),
                  child: Text(l.checkoutChange),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// A quote or pay failure, with the way out it needs.
class _QuoteFailure extends StatelessWidget {
  const _QuoteFailure({required this.failure, this.onRetry});

  final AppFailure failure;
  final VoidCallback? onRetry;

  static const _cartCodes = {
    'CART_EMPTY',
    'CART_HAS_PROBLEMS',
    'MERCHANT_CLOSED',
    'BELOW_MIN_ORDER',
  };

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final f = failure;
    final toCart = f is ServerFailure && _cartCodes.contains(f.code);
    return AgBanner(
      tone: StatusTone.error,
      message: f.message(l),
      actionLabel: toCart
          ? l.checkoutBackToCart
          : (onRetry == null ? null : l.commonRetry),
      onAction: toCart ? () => context.pop() : onRetry,
    );
  }
}

class _GroupCard extends StatelessWidget {
  const _GroupCard({required this.group});

  final QuoteGroup group;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    return AgCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(AgIcons.storefront),
              const SizedBox(width: AdamaGoSpace.s8),
              Expanded(
                child: Text(group.merchantName, style: text.titleMedium),
              ),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          _AmountRow(label: l.cartSubtotal, amount: group.subtotal),
          _AmountRow(label: l.checkoutDeliveryFee, amount: group.deliveryFee),
          _AmountRow(label: l.checkoutServiceFee, amount: group.serviceFee),
          if (!group.discount.isZero)
            _AmountRow(label: l.checkoutDiscount, amount: -group.discount),
          const Divider(),
          _AmountRow(label: l.checkoutTotal, amount: group.total, strong: true),
        ],
      ),
    );
  }
}

class _Totals extends StatelessWidget {
  const _Totals({required this.quote});

  final Quote quote;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AgCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _AmountRow(label: l.cartSubtotal, amount: quote.subtotal),
          _AmountRow(label: l.checkoutDeliveryFee, amount: quote.deliveryFee),
          _AmountRow(label: l.checkoutServiceFee, amount: quote.serviceFee),
          if (!quote.discount.isZero)
            _AmountRow(label: l.checkoutDiscount, amount: -quote.discount),
        ],
      ),
    );
  }
}

class _AmountRow extends StatelessWidget {
  const _AmountRow({
    required this.label,
    required this.amount,
    this.strong = false,
  });

  final String label;
  final Money amount;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final style = strong ? text.titleMedium : text.bodyMedium;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
      child: AmountLine(
        label: Text(label, style: style),
        amount: MoneyText(amount, style: style),
      ),
    );
  }
}

class _PromoField extends StatelessWidget {
  const _PromoField({
    required this.controller,
    required this.applied,
    required this.failure,
    required this.busy,
    required this.onApply,
    required this.onRemove,
  });

  final TextEditingController controller;
  final String? applied;
  final AppFailure? failure;
  final bool busy;
  final VoidCallback onApply;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final code = applied;
    if (code != null) {
      return Row(
        children: [
          Icon(AgIcons.checkCircle, color: c.success),
          const SizedBox(width: AdamaGoSpace.s8),
          Expanded(child: Text(l.checkoutPromoApplied(code))),
          TextButton(
            onPressed: busy ? null : onRemove,
            child: Text(l.cartRemove),
          ),
        ],
      );
    }
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: AgTextField(
            label: l.checkoutPromoLabel,
            controller: controller,
            error: failure?.message(l),
            enabled: !busy,
            textInputAction: TextInputAction.done,
            onSubmitted: (_) => onApply(),
            inputFormatters: [LengthLimitingTextInputFormatter(32)],
          ),
        ),
        const SizedBox(width: AdamaGoSpace.s8),
        Padding(
          padding: const EdgeInsets.only(top: AdamaGoSpace.s24),
          child: AgButton(
            label: l.checkoutPromoApply,
            variant: AgButtonVariant.secondary,
            onPressed: busy ? null : onApply,
          ),
        ),
      ],
    );
  }
}

class _MethodPicker extends StatelessWidget {
  const _MethodPicker({required this.value, required this.onChanged});

  final PaymentMethod value;
  final ValueChanged<PaymentMethod>? onChanged;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final change = onChanged;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          l.checkoutPaymentMethod,
          style: Theme.of(context).textTheme.titleSmall,
        ),
        RadioGroup<PaymentMethod>(
          groupValue: value,
          onChanged: (m) {
            if (m != null && change != null) {
              change(m);
            }
          },
          child: Column(
            children: [
              for (final (method, label) in [
                (PaymentMethod.chapa, l.paymentMethodChapa),
                (PaymentMethod.telebirr, l.paymentMethodTelebirr),
                (PaymentMethod.cbeBirr, l.paymentMethodCbeBirr),
              ])
                RadioListTile<PaymentMethod>(
                  value: method,
                  enabled: change != null,
                  contentPadding: EdgeInsets.zero,
                  title: Text(label),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _Skeleton extends StatelessWidget {
  const _Skeleton();

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(AdamaGoSpace.s16),
    children: const [
      AgSkeleton(height: 88),
      SizedBox(height: AdamaGoSpace.s16),
      AgSkeleton(height: 160),
    ],
  );
}
