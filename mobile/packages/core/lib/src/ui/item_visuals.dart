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

/// The tint behind the picture of a store without a photo, one per store type.
/// No text goes on it.
Color categoryTint(AdamaGoColors c, MerchantCategory category) =>
    Color.alphaBlend(
      switch (category) {
        MerchantCategory.food => c.accent,
        MerchantCategory.groceryShop => c.primary,
        MerchantCategory.pharmacy => c.info,
        MerchantCategory.unknown => c.surface2,
      }.withValues(alpha: 0.15),
      c.bg,
    );

/// An item's photo or, when it has none, its icon on a gray tile.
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
/// one larger in the middle.
class AgIconCover extends StatelessWidget {
  const AgIconCover({
    super.key,
    required this.icons,
    this.iconSize = 128,
    this.background,
  }) : assert(icons.length > 0, 'a cover needs an icon');

  /// At most three are drawn.
  final List<ItemIconKey> icons;
  final double iconSize;

  /// `surface-2` when null; a store's cover has its [categoryTint].
  final Color? background;

  @override
  Widget build(BuildContext context) {
    Widget icon(ItemIconKey key, double size) => Flexible(
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: ItemIcon(key, size: size, circle: false),
      ),
    );
    return ExcludeSemantics(
      child: ColoredBox(
        color: background ?? AdamaGoColors.of(context).surface2,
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

/// A merchant type in the home row: a tile with its picture and name.
/// Selected: a `primary-soft` tile with an `action` outline and a bold name.
class AgCategoryButton extends StatelessWidget {
  const AgCategoryButton({
    super.key,
    required this.label,
    required this.icon,
    required this.selected,
    required this.onSelected,
    this.horizontal = false,
  });

  final String label;
  final ItemIconKey icon;
  final bool selected;
  final ValueChanged<bool> onSelected;

  /// The name beside the picture instead of under it, for a wide tile.
  final bool horizontal;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final style = (horizontal ? AdamaGoText.title : AdamaGoText.label).copyWith(
      color: c.text,
    );
    final name = Text(
      label,
      textAlign: horizontal ? TextAlign.start : TextAlign.center,
      style: selected
          ? AdamaGoText.withWeight(
              style,
              FontWeight.w700,
            ).copyWith(color: c.onPrimarySoft)
          : style,
    );
    return Semantics(
      button: true,
      selected: selected,
      child: Material(
        color: selected ? c.primarySoft : c.surface,
        clipBehavior: Clip.antiAlias,
        shape: RoundedRectangleBorder(
          borderRadius: AdamaGoRadius.cardAll,
          side: BorderSide(
            color: selected ? c.action : c.border,
            width: selected ? 2 : 1,
          ),
        ),
        child: InkWell(
          onTap: () => onSelected(!selected),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AdamaGoSpace.s4,
              vertical: AdamaGoSpace.s8,
            ),
            child: horizontal
                ? Row(
                    children: [
                      ItemIcon(icon, size: 64, circle: false),
                      const SizedBox(width: AdamaGoSpace.s8),
                      Expanded(child: name),
                    ],
                  )
                : Column(
                    children: [ItemIcon(icon, size: 72, circle: false), name],
                  ),
          ),
        ),
      ),
    );
  }
}
