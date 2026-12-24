import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

/// Opens the product sheet: photos, description, option groups, note,
/// quantity and "Add to cart · total". When [closedMessage] is set the
/// merchant is closed: the sheet says so and adding is off.
///
/// Returns true when the product was added to the cart.
Future<bool> showProductSheet(
  BuildContext context, {
  required Product product,
  String? closedMessage,
}) async {
  final selection = ProductSelection(product);
  final groupKeys = {for (final g in selection.groups) g.id: GlobalKey()};
  try {
    final added = await showAgBottomSheet<bool>(
      context: context,
      full: product.optionGroups.isNotEmpty,
      hero: _Hero(product: product),
      body: ProductSheetBody(
        selection: selection,
        groupKeys: groupKeys,
        closedMessage: closedMessage,
      ),
      stickyAction: AddToCartBar(
        selection: selection,
        groupKeys: groupKeys,
        enabled: closedMessage == null,
      ),
    );
    return added ?? false;
  } finally {
    selection.dispose();
  }
}

class ProductSheetBody extends StatelessWidget {
  const ProductSheetBody({
    super.key,
    required this.selection,
    required this.groupKeys,
    this.closedMessage,
  });

  final ProductSelection selection;
  final Map<String, GlobalKey> groupKeys;
  final String? closedMessage;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final p = selection.product;
    final description = p.description;
    final closed = closedMessage;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (closed != null) ...[
          AgBanner(message: closed, tone: StatusTone.warning),
          const SizedBox(height: AdamaGoSpace.s16),
        ],
        // A Wrap: with large text the price goes under the name.
        Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: AdamaGoSpace.s12,
          children: [
            Text(p.name, style: text.headlineMedium),
            MoneyText(p.price, style: text.titleLarge),
          ],
        ),
        if (description != null && description.isNotEmpty) ...[
          const SizedBox(height: AdamaGoSpace.s8),
          Text(
            description,
            style: text.bodyMedium!.copyWith(color: c.textSecondary),
          ),
        ],
        for (final group in selection.groups)
          _OptionGroupView(
            key: groupKeys[group.id],
            group: group,
            selection: selection,
          ),
        const SizedBox(height: AdamaGoSpace.s24),
        _NoteField(selection: selection),
        const SizedBox(height: AdamaGoSpace.s16),
      ],
    );
  }
}

/// The photos, or the item's icon when it has none.
class _Hero extends StatelessWidget {
  const _Hero({required this.product});

  final Product product;

  @override
  Widget build(BuildContext context) {
    final cover = AgIconCover(icons: [product.icon], iconSize: 128);
    return product.imageUrls.isEmpty
        ? SizedBox(height: 176, child: cover)
        : _Photos(urls: product.imageUrls, placeholder: cover);
  }
}

/// Swipeable photos with "1 / 3".
class _Photos extends StatefulWidget {
  const _Photos({required this.urls, required this.placeholder});

  final List<String> urls;
  final Widget placeholder;

  @override
  State<_Photos> createState() => _PhotosState();
}

class _PhotosState extends State<_Photos> {
  int _page = 0;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final count = widget.urls.length;
    return AspectRatio(
      aspectRatio: 4 / 3,
      child: Stack(
        children: [
          PageView.builder(
            itemCount: count,
            onPageChanged: (i) => setState(() => _page = i),
            itemBuilder: (context, i) => Semantics(
              image: true,
              label: l.productPhotoLabel(i + 1, count),
              child: AgImage.fill(
                url: widget.urls[i],
                placeholder: widget.placeholder,
              ),
            ),
          ),
          if (count > 1)
            Positioned(
              right: AdamaGoSpace.s8,
              bottom: AdamaGoSpace.s8,
              child: ExcludeSemantics(
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: c.surface.withValues(alpha: 0.9),
                    borderRadius: AdamaGoRadius.chipAll,
                  ),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AdamaGoSpace.s8,
                      vertical: AdamaGoSpace.s4,
                    ),
                    child: Text(
                      '${_page + 1} / $count',
                      style: AdamaGoText.tabular(
                        Theme.of(context).textTheme.labelSmall!,
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// One option group: name, "Required · Choose 1", its error once the
/// customer tried to add, and the options (radio or checkbox).
class _OptionGroupView extends StatelessWidget {
  const _OptionGroupView({
    super.key,
    required this.group,
    required this.selection,
  });

  final OptionGroup group;
  final ProductSelection selection;

  static String rule(CoreLocalizations l, OptionGroup group) {
    final min = ProductSelection.minSelectOf(group);
    final max = group.maxSelect;
    final choose = min == max
        ? l.productChooseExactly(max)
        : min == 0
        ? l.productChooseUpTo(max)
        : l.productChooseRange(min, max);
    final need = min > 0 ? l.productOptionRequired : l.productOptionOptional;
    return '$need · $choose';
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    // Radio buttons for "pick exactly one". An optional pick-one group uses a
    // checkbox, so the choice can be taken back.
    final single =
        ProductSelection.isSingleChoice(group) &&
        ProductSelection.minSelectOf(group) > 0;
    return ListenableBuilder(
      listenable: selection,
      builder: (context, _) {
        final error = selection.showErrors ? selection.errorOf(group) : null;
        final options = [
          for (final o in group.options) _option(context, o, single),
        ];
        return Padding(
          padding: const EdgeInsets.only(top: AdamaGoSpace.s24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Divider(height: 1),
              const SizedBox(height: AdamaGoSpace.s16),
              Wrap(
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: AdamaGoSpace.s12,
                children: [
                  Semantics(
                    header: true,
                    child: Text(group.name, style: text.titleMedium),
                  ),
                  Text(
                    rule(l, group),
                    style: text.bodySmall!.copyWith(color: c.textSecondary),
                  ),
                ],
              ),
              if (error != null)
                Padding(
                  padding: const EdgeInsets.only(top: AdamaGoSpace.s4),
                  child: Semantics(
                    liveRegion: true,
                    child: Row(
                      children: [
                        Icon(AgIcons.warningCircle, size: 16, color: c.error),
                        const SizedBox(width: AdamaGoSpace.s4),
                        Expanded(
                          child: Text(switch (error) {
                            TooFewOptions(:final min) => l.productErrorTooFew(
                              min,
                            ),
                            TooManyOptions(:final max) => l.productErrorTooMany(
                              max,
                            ),
                          }, style: text.bodySmall!.copyWith(color: c.error)),
                        ),
                      ],
                    ),
                  ),
                ),
              if (single)
                RadioGroup<String>(
                  groupValue: _chosenId(),
                  onChanged: (id) => _toggleById(id),
                  child: Column(children: options),
                )
              else
                ...options,
            ],
          ),
        );
      },
    );
  }

  String? _chosenId() {
    for (final o in group.options) {
      if (selection.isChosen(group, o)) {
        return o.id;
      }
    }
    return null;
  }

  void _toggleById(String? id) {
    for (final o in group.options) {
      if (o.id == id) {
        selection.toggle(group, o);
      }
    }
  }

  Widget _option(BuildContext context, ProductOption o, bool single) {
    final l = context.l10n;
    final enabled = selection.canToggle(group, o);
    final delta = o.priceDelta;
    final subtitle = !o.isAvailable ? Text(l.productOptionUnavailable) : null;
    final price = delta.isZero
        ? null
        : Text(
            l.productPriceDelta(formatMoney(context, delta)),
            style: AdamaGoText.tabular(Theme.of(context).textTheme.bodyMedium!),
          );
    if (single) {
      return RadioListTile<String>(
        value: o.id,
        enabled: o.isAvailable,
        title: Text(o.name),
        subtitle: subtitle,
        secondary: price,
        contentPadding: EdgeInsets.zero,
        controlAffinity: ListTileControlAffinity.leading,
      );
    }
    return CheckboxListTile(
      value: selection.isChosen(group, o),
      onChanged: enabled ? (_) => selection.toggle(group, o) : null,
      title: Text(o.name),
      subtitle: subtitle,
      secondary: price,
      contentPadding: EdgeInsets.zero,
      controlAffinity: ListTileControlAffinity.leading,
    );
  }
}

class _NoteField extends StatefulWidget {
  const _NoteField({required this.selection});

  final ProductSelection selection;

  @override
  State<_NoteField> createState() => _NoteFieldState();
}

class _NoteFieldState extends State<_NoteField> {
  late final _controller = TextEditingController(text: widget.selection.note);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AgTextField(
      label: l.productNoteLabel,
      hint: l.productNoteHint,
      controller: _controller,
      maxLines: 3,
      textInputAction: TextInputAction.done,
      inputFormatters: [
        LengthLimitingTextInputFormatter(maxCartItemNoteLength),
      ],
      onChanged: (v) => widget.selection.note = v,
    );
  }
}

/// Quantity stepper and "Add to cart · total". Adds through `POST
/// /cart/items` with an `Idempotency-Key` kept while the request body stays
/// the same, so tapping again after a timeout cannot add twice.
class AddToCartBar extends ConsumerStatefulWidget {
  const AddToCartBar({
    super.key,
    required this.selection,
    required this.groupKeys,
    required this.enabled,
  });

  final ProductSelection selection;
  final Map<String, GlobalKey> groupKeys;

  /// False for a closed merchant.
  final bool enabled;

  @override
  ConsumerState<AddToCartBar> createState() => _AddToCartBarState();
}

class _AddToCartBarState extends ConsumerState<AddToCartBar> {
  bool _adding = false;
  AppFailure? _failure;
  String? _key;
  Object? _keyBody;

  ProductSelection get _s => widget.selection;

  Future<void> _add() async {
    if (!_s.validate()) {
      final first = _s.firstInvalidGroup;
      final target = first == null
          ? null
          : widget.groupKeys[first.id]?.currentContext;
      if (target != null) {
        await Scrollable.ensureVisible(
          target,
          duration: const Duration(milliseconds: 250),
        );
      }
      return;
    }
    final body = (_s.quantity, _s.optionIds.join(','), _s.noteToSend);
    if (body != _keyBody) {
      _key = const Uuid().v4();
      _keyBody = body;
    }
    setState(() {
      _adding = true;
      _failure = null;
    });
    try {
      await ref
          .read(cartApiProvider)
          .addItem(
            productId: _s.product.id,
            quantity: _s.quantity,
            optionIds: _s.optionIds,
            note: _s.noteToSend,
            idempotencyKey: _key!,
          );
      if (mounted) {
        Navigator.of(context).pop(true);
      }
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        setState(() => _failure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _adding = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    return ListenableBuilder(
      listenable: _s,
      builder: (context, _) {
        final failure = _failure;
        final hint = _s.showErrors && !_s.isValid;
        return Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (failure != null) ...[
              AgBanner(message: failure.message(l), tone: StatusTone.error),
              const SizedBox(height: AdamaGoSpace.s12),
            ],
            if (hint) ...[
              Text(
                l.productFixChoices,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall!
                    .copyWith(color: c.error),
              ),
              const SizedBox(height: AdamaGoSpace.s8),
            ],
            Row(
              children: [
                AgQuantityStepper(
                  value: _s.quantity,
                  max: maxCartItemQuantity,
                  onChanged: _adding ? null : (q) => _s.quantity = q,
                ),
                const SizedBox(width: AdamaGoSpace.s12),
                Expanded(
                  child: AgButton(
                    label: l.productAddToCart(formatMoney(context, _s.total)),
                    onPressed: widget.enabled ? _add : null,
                    loading: _adding,
                    size: AgButtonSize.pay,
                    pill: true,
                    expand: true,
                  ),
                ),
              ],
            ),
          ],
        );
      },
    );
  }
}
