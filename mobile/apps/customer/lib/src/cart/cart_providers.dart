import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

/// `GET /cart`, with the fixes the cart screen offers for each problem.
/// Each action throws [AppFailure] and leaves the last cart in place.
final cartProvider = AsyncNotifierProvider.autoDispose<CartController, Cart>(
  CartController.new,
  retry: noRetry,
);

class CartController extends AsyncNotifier<Cart> {
  CartApi get _api => ref.read(cartApiProvider);

  @override
  Future<Cart> build() => ref.watch(cartApiProvider).get();

  /// Removes the line (also the fix for `PRODUCT_UNAVAILABLE`,
  /// `OPTION_INVALID`, `MERCHANT_CLOSED` and a sold-out line).
  Future<void> remove(CartItem item) async {
    await _api.deleteItem(item.id);
    state = AsyncData(await _api.get());
  }

  /// Saves the line again at [quantity]. With the same quantity this accepts
  /// the current price (clears `PRICE_CHANGED`); with `available_qty` it
  /// fixes `OUT_OF_STOCK`.
  Future<void> setQuantity(CartItem item, int quantity) async {
    state = AsyncData(await _api.updateItem(item.id, quantity: quantity));
  }
}

/// What the customer can do about a cart line's problem.
sealed class CartFix {
  const CartFix();
}

final class RemoveItem extends CartFix {
  const RemoveItem();
}

final class AcceptPrice extends CartFix {
  const AcceptPrice();
}

final class ReduceQuantity extends CartFix {
  const ReduceQuantity(this.quantity);
  final int quantity;
}

/// The one fix offered for [problem].
CartFix fixFor(CartItemProblem problem) => switch (problem.code) {
  CartProblemCode.priceChanged => const AcceptPrice(),
  CartProblemCode.outOfStock => switch (problem.availableQty) {
    final int n when n > 0 => ReduceQuantity(n),
    _ => const RemoveItem(),
  },
  CartProblemCode.productUnavailable ||
  CartProblemCode.merchantClosed ||
  CartProblemCode.optionInvalid ||
  CartProblemCode.unknown => const RemoveItem(),
};
