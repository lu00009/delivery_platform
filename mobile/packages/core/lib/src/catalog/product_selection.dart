import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import '../models/money.dart';
import '../models/product.dart';

/// Why an option group's choice cannot be added to the cart.
sealed class OptionGroupError {
  const OptionGroupError();
}

/// Fewer than [min] options chosen.
final class TooFewOptions extends OptionGroupError {
  const TooFewOptions(this.min);
  final int min;
}

/// More than [max] options chosen.
final class TooManyOptions extends OptionGroupError {
  const TooManyOptions(this.max);
  final int max;
}

/// Maximum quantity of one cart line (the API's `MAX_ITEM_QUANTITY`).
const int maxCartItemQuantity = 50;

/// Maximum length of a cart line note (the API's `NOTE_MAX_LENGTH`).
const int maxCartItemNoteLength = 200;

/// The options, quantity and note chosen for a [product], with the API's
/// rules: each group needs between [minSelectOf] and `maxSelect` options.
/// A group with `maxSelect == 1` behaves like radio buttons (a new choice
/// replaces the old one); other groups stop accepting choices at the maximum.
class ProductSelection extends ChangeNotifier {
  ProductSelection(this.product)
    : groups = [...product.optionGroups]
        ..sort((a, b) => a.sortOrder.compareTo(b.sortOrder));

  final Product product;

  /// [Product.optionGroups] by `sortOrder`.
  final List<OptionGroup> groups;

  final Map<String, Set<String>> _chosen = {};
  int _quantity = 1;
  String _note = '';
  bool _showErrors = false;

  /// At least one when the group is `required`, whatever `minSelect` says.
  static int minSelectOf(OptionGroup group) =>
      math.max(group.minSelect, group.required ? 1 : 0);

  /// Radio buttons rather than checkboxes.
  static bool isSingleChoice(OptionGroup group) => group.maxSelect == 1;

  int get quantity => _quantity;
  String get note => _note;

  /// True once the user tried to add an invalid choice: from then on, the
  /// groups show their errors as the user fixes them.
  bool get showErrors => _showErrors;

  bool isChosen(OptionGroup group, ProductOption option) =>
      _chosen[group.id]?.contains(option.id) ?? false;

  int chosenCount(OptionGroup group) => _chosen[group.id]?.length ?? 0;

  /// Whether tapping [option] would change anything: false for an
  /// unavailable option, and for an unchosen one in a full multi-choice group.
  bool canToggle(OptionGroup group, ProductOption option) {
    if (!option.isAvailable) {
      return false;
    }
    if (isChosen(group, option) || isSingleChoice(group)) {
      return true;
    }
    return chosenCount(group) < group.maxSelect;
  }

  /// Chooses or un-chooses [option]. In a single-choice group, choosing
  /// replaces the previous choice, and the choice can be removed only when
  /// the group is optional.
  void toggle(OptionGroup group, ProductOption option) {
    if (!canToggle(group, option)) {
      return;
    }
    final chosen = _chosen.putIfAbsent(group.id, () => <String>{});
    if (chosen.contains(option.id)) {
      if (isSingleChoice(group) && minSelectOf(group) > 0) {
        return;
      }
      chosen.remove(option.id);
    } else {
      if (isSingleChoice(group)) {
        chosen.clear();
      }
      chosen.add(option.id);
    }
    notifyListeners();
  }

  set quantity(int value) {
    final q = value.clamp(1, maxCartItemQuantity);
    if (q != _quantity) {
      _quantity = q;
      notifyListeners();
    }
  }

  set note(String value) {
    if (value != _note) {
      _note = value;
      notifyListeners();
    }
  }

  /// The group's error, or null when its choice is valid.
  OptionGroupError? errorOf(OptionGroup group) {
    final count = chosenCount(group);
    final min = minSelectOf(group);
    if (count < min) {
      return TooFewOptions(min);
    }
    if (count > group.maxSelect) {
      return TooManyOptions(group.maxSelect);
    }
    return null;
  }

  bool get isValid => groups.every((g) => errorOf(g) == null);

  /// The first group with an error, to scroll to it.
  OptionGroup? get firstInvalidGroup {
    for (final g in groups) {
      if (errorOf(g) != null) {
        return g;
      }
    }
    return null;
  }

  /// Validates before adding: returns [isValid], and shows the errors if not.
  bool validate() {
    if (!isValid && !_showErrors) {
      _showErrors = true;
      notifyListeners();
    }
    return isValid;
  }

  /// Chosen option ids, in menu order.
  List<String> get optionIds => [
    for (final g in groups)
      for (final o in g.options)
        if (isChosen(g, o)) o.id,
  ];

  /// Product price plus the chosen options.
  Money get unitPrice {
    var total = product.price;
    for (final g in groups) {
      for (final o in g.options) {
        if (isChosen(g, o)) {
          total += o.priceDelta;
        }
      }
    }
    return total;
  }

  Money get total => unitPrice * _quantity;

  /// The note to send: trimmed, or null when empty.
  String? get noteToSend {
    final n = _note.trim();
    return n.isEmpty ? null : n;
  }
}
