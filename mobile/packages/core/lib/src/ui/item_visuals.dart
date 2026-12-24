import 'package:flutter/material.dart';

import '../models/enums.dart';
import '../theme/adamago_item_icons.dart';
import '../theme/adamago_tokens.dart';
import 'cards.dart';

/// The item icon that stands for a merchant type.
ItemIconKey categoryItemIcon(MerchantCategory category) => switch (category) {
  MerchantCategory.food => ItemIconKey.injeraCombo,
  MerchantCategory.groceryShop => ItemIconKey.groceryDefault,
  MerchantCategory.pharmacy => ItemIconKey.pharmacyDefault,
  MerchantCategory.unknown => ItemIconKey.itemDefault,
};

/// An item's photo or, when it has none, its icon in a circle on a gray tile.
class AgItemImage extends StatelessWidget {
  const AgItemImage({
    super.key,
    required this.url,
    required this.icon,
    this.size = 72,
  });

  final String? url;
  final ItemIconKey icon;
  final double size;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final tile = DecoratedBox(
      decoration: BoxDecoration(
        color: c.surface2,
        borderRadius: AdamaGoRadius.cardAll,
        border: Border.all(color: c.border),
      ),
      child: Center(child: ItemIcon(icon, size: size * 0.75)),
    );
    final src = url;
    if (src == null || src.isEmpty) {
      return SizedBox.square(dimension: size, child: tile);
    }
    return AgImage(url: src, size: size, placeholder: tile);
  }
}

/// A cover for a shop or product without a photo: its item icons, the first
/// one larger in the middle. The cover stays gray; only the circles are green.
class AgIconCover extends StatelessWidget {
  const AgIconCover({super.key, required this.icons, this.iconSize = 80})
    : assert(icons.length > 0, 'a cover needs an icon');

  /// At most three are drawn.
  final List<ItemIconKey> icons;
  final double iconSize;

  @override
  Widget build(BuildContext context) {
    Widget icon(ItemIconKey key, double size) => Flexible(
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: ItemIcon(key, size: size),
      ),
    );
    return ExcludeSemantics(
      child: ColoredBox(
        color: AdamaGoColors.of(context).surface2,
        child: Center(
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icons.length > 1) ...[
                icon(icons[1], iconSize * 0.6),
                const SizedBox(width: AdamaGoSpace.s24),
              ],
              icon(icons.first, iconSize),
              if (icons.length > 2) ...[
                const SizedBox(width: AdamaGoSpace.s24),
                icon(icons[2], iconSize * 0.6),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// A merchant type in the home row: the icon in a circle, its name below.
/// Selected: a filled circle and a bold name.
class AgCategoryButton extends StatelessWidget {
  const AgCategoryButton({
    super.key,
    required this.label,
    required this.icon,
    required this.selected,
    required this.onSelected,
  });

  final String label;
  final ItemIconKey icon;
  final bool selected;
  final ValueChanged<bool> onSelected;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme.labelMedium!;
    return Semantics(
      button: true,
      selected: selected,
      child: InkWell(
        borderRadius: AdamaGoRadius.cardAll,
        onTap: () => onSelected(!selected),
        child: ConstrainedBox(
          constraints: const BoxConstraints(minWidth: 80, maxWidth: 136),
          child: Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s4),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ItemIcon(icon, size: 64, selected: selected),
                const SizedBox(height: AdamaGoSpace.s8),
                Text(
                  label,
                  textAlign: TextAlign.center,
                  style: selected
                      ? AdamaGoText.withWeight(style, FontWeight.w700)
                      : style,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
