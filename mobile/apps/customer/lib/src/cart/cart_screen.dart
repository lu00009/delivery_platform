import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'cart_providers.dart';

/// The cart (`GET /cart`) grouped by merchant, each merchant a separate
/// delivery. Every problem the API reports is shown on its line with one fix
/// (remove, accept the new price, or lower the quantity); checkout stays off
/// until none is left.
class CartScreen extends ConsumerStatefulWidget {
  const CartScreen({super.key});

  @override
  ConsumerState<CartScreen> createState() => _CartScreenState();
}

class _CartScreenState extends ConsumerState<CartScreen> {
  /// Lines with a request in flight: their buttons are off.
  final Set<String> _busy = {};

  Future<void> _run(CartItem item, CartFix fix) async {
    setState(() => _busy.add(item.id));
    final cart = ref.read(cartProvider.notifier);
    try {
      await switch (fix) {
        RemoveItem() => cart.remove(item),
        AcceptPrice() => cart.setQuantity(item, item.quantity),
        ReduceQuantity(:final quantity) => cart.setQuantity(item, quantity),
      };
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(f.message(context.l10n))));
      }
      // The cart may have changed under us (e.g. the line is gone).
      ref.invalidate(cartProvider);
    } finally {
      if (mounted) {
        setState(() => _busy.remove(item.id));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final cart = ref.watch(cartProvider);
    final data = cart.value;
    return Scaffold(
      appBar: AppBar(title: Text(l.cartTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView(
          value: cart,
          onRetry: () => ref.invalidate(cartProvider),
          isEmpty: (c) => c.isEmpty,
          empty: AgEmptyState(
            icon: AgIcons.shoppingCart,
            title: l.cartEmptyTitle,
            message: l.cartEmptyBody,
            actionLabel: l.cartBrowse,
            onAction: () => context.go('/'),
          ),
          loading: const _CartSkeleton(),
          data: (c) => RefreshIndicator(
            onRefresh: () => ref.refresh(cartProvider.future),
            child: ListView(
              padding: const EdgeInsets.all(AdamaGoSpace.s16),
              children: [
                if (c.merchants.length > 1) ...[
                  Text(
                    l.cartSeparateDeliveries,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                ],
                for (final m in c.merchants) ...[
                  _MerchantGroup(
                    merchant: m,
                    busy: _busy,
                    onFix: (item, fix) => unawaited(_run(item, fix)),
                  ),
                  const SizedBox(height: AdamaGoSpace.s16),
                ],
              ],
            ),
          ),
        ),
      ),
      bottomNavigationBar: data == null || data.isEmpty
          ? null
          : _CheckoutBar(cart: data, busy: _busy.isNotEmpty),
    );
  }
}

class _MerchantGroup extends StatelessWidget {
  const _MerchantGroup({
    required this.merchant,
    required this.busy,
    required this.onFix,
  });

  final CartMerchant merchant;
  final Set<String> busy;
  final void Function(CartItem item, CartFix fix) onFix;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    return AgCard(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s12),
            child: Row(
              children: [
                AgImage(
                  url: merchant.logoUrl,
                  placeholderIcon: AgIcons.storefront,
                  size: 40,
                ),
                const SizedBox(width: AdamaGoSpace.s12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(merchant.name, style: text.titleMedium),
                      MoneyText(merchant.subtotal, style: text.titleSmall),
                    ],
                  ),
                ),
              ],
            ),
          ),
          if (!merchant.isOpenNow)
            Padding(
              padding: const EdgeInsets.fromLTRB(
                AdamaGoSpace.s12,
                0,
                AdamaGoSpace.s12,
                AdamaGoSpace.s12,
              ),
              child: AgBanner(
                tone: StatusTone.warning,
                message: l.cartMerchantClosed,
              ),
            ),
          const Divider(height: 1),
          for (final item in merchant.items)
            _ItemRow(
              key: ValueKey(item.id),
              item: item,
              busy: busy.contains(item.id),
              onFix: (fix) => onFix(item, fix),
            ),
        ],
      ),
    );
  }
}

class _ItemRow extends StatelessWidget {
  const _ItemRow({
    super.key,
    required this.item,
    required this.busy,
    required this.onFix,
  });

  final CartItem item;
  final bool busy;
  final ValueChanged<CartFix> onFix;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final secondary = text.bodySmall!.copyWith(color: c.textSecondary);
    final options = item.options.map((o) => o.name).join(', ');
    final note = item.note;
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AdamaGoSpace.s12,
        AdamaGoSpace.s12,
        AdamaGoSpace.s4,
        AdamaGoSpace.s12,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(item.productName, style: text.bodyLarge),
                    if (options.isNotEmpty) Text(options, style: secondary),
                    if (note != null) Text(note, style: secondary),
                    const SizedBox(height: AdamaGoSpace.s4),
                    AmountLine(
                      // − at 1 removes the line.
                      label: AgQuantityStepper(
                        key: ValueKey('qty-${item.id}'),
                        value: item.quantity,
                        min: 0,
                        onChanged: busy
                            ? null
                            : (q) => onFix(
                                q == 0 ? const RemoveItem() : ReduceQuantity(q),
                              ),
                      ),
                      amount: MoneyText(item.lineTotal, style: text.bodyLarge),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: l.cartRemoveItem(item.productName),
                onPressed: busy ? null : () => onFix(const RemoveItem()),
                icon: Icon(AgIcons.trash, color: c.textSecondary),
              ),
            ],
          ),
          for (final p in item.problems)
            Padding(
              padding: const EdgeInsets.only(
                top: AdamaGoSpace.s8,
                right: AdamaGoSpace.s8,
              ),
              child: _ProblemBox(
                problem: p,
                busy: busy,
                onFix: () => onFix(fixFor(p)),
              ),
            ),
        ],
      ),
    );
  }
}

/// One problem: what is wrong and the button that fixes it.
class _ProblemBox extends StatelessWidget {
  const _ProblemBox({
    required this.problem,
    required this.busy,
    required this.onFix,
  });

  final CartItemProblem problem;
  final bool busy;
  final VoidCallback onFix;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    String money(int? santim) => formatMoney(context, Money(santim ?? 0));
    final message = switch (problem.code) {
      CartProblemCode.priceChanged => l.cartProblemPriceChanged(
        money(problem.oldUnitPriceSantim),
        money(problem.newUnitPriceSantim),
      ),
      CartProblemCode.outOfStock => switch (problem.availableQty) {
        final int n when n > 0 => l.cartProblemOutOfStock(n),
        _ => l.cartProblemSoldOut,
      },
      CartProblemCode.productUnavailable => l.cartProblemUnavailable,
      CartProblemCode.merchantClosed => l.cartProblemMerchantClosed,
      CartProblemCode.optionInvalid => l.cartProblemOptionInvalid,
      CartProblemCode.unknown => l.cartProblemUnknown,
    };
    final action = switch (fixFor(problem)) {
      AcceptPrice() => l.cartAcceptPrice,
      ReduceQuantity(:final quantity) => l.cartReduceTo(quantity),
      RemoveItem() => l.cartRemove,
    };
    return AgBanner(
      tone: problem.code == CartProblemCode.priceChanged
          ? StatusTone.warning
          : StatusTone.error,
      message: message,
      actionLabel: action,
      onAction: busy ? null : onFix,
    );
  }
}

class _CheckoutBar extends StatelessWidget {
  const _CheckoutBar({required this.cart, required this.busy});

  final Cart cart;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (cart.hasProblems) ...[
              Text(
                l.cartFixProblems,
                textAlign: TextAlign.center,
                style: text.bodySmall!.copyWith(color: c.error),
              ),
              const SizedBox(height: AdamaGoSpace.s8),
            ],
            AmountLine(
              label: Text(l.cartSubtotal, style: text.titleMedium),
              amount: MoneyText(cart.subtotal, style: text.titleMedium),
            ),
            const SizedBox(height: AdamaGoSpace.s12),
            AgButton(
              label: l.cartCheckout,
              expand: true,
              onPressed: cart.hasProblems || busy
                  ? null
                  : () => context.push('/checkout'),
            ),
          ],
        ),
      ),
    );
  }
}

class _CartSkeleton extends StatelessWidget {
  const _CartSkeleton();

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(AdamaGoSpace.s16),
    children: const [
      AgSkeleton(height: 160),
      SizedBox(height: AdamaGoSpace.s16),
      AgSkeleton(height: 120),
    ],
  );
}

/// A label and an amount on one line, the amount at the end; at large text
/// sizes the amount moves to its own line instead of overflowing.
class AmountLine extends StatelessWidget {
  const AmountLine({super.key, required this.label, required this.amount});

  final Widget label;
  final Widget amount;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    child: Wrap(
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: AdamaGoSpace.s8,
      children: [label, amount],
    ),
  );
}
