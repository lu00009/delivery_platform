// GENERATED FILE. DO NOT EDIT.
// Source: design/icons/*.webp
// Regenerate: python3 design/tokens/scripts/build_tokens.py (or: make tokens)

import 'package:flutter/material.dart';

import 'adamago_tokens.dart';

/// The item icon catalog (`icon_key` in the API).
enum ItemIconKey {
  babyCare('baby-care'),
  bakeryBread('bakery-bread'),
  boxLarge('box-large'),
  boxMedium('box-medium'),
  boxSmall('box-small'),
  breakfast('breakfast'),
  burger('burger'),
  butcherMeat('butcher-meat'),
  cakeDessert('cake-dessert'),
  chicken('chicken'),
  cleaning('cleaning'),
  coffee('coffee'),
  dairy('dairy'),
  eggs('eggs'),
  envelope('envelope'),
  fastingFood('fasting-food'),
  firstAid('first-aid'),
  fish('fish'),
  foodDefault('food-default'),
  fruits('fruits'),
  grainsTeff('grains-teff'),
  groceryDefault('grocery-default'),
  hygiene('hygiene'),
  iceCream('ice-cream'),
  injeraCombo('injera-combo'),
  itemDefault('item-default'),
  juice('juice'),
  kitfo('kitfo'),
  medicineOtc('medicine-otc'),
  oilSpices('oil-spices'),
  pasta('pasta'),
  personalCare('personal-care'),
  pharmacyDefault('pharmacy-default'),
  pizza('pizza'),
  salad('salad'),
  sandwich('sandwich'),
  shiroStew('shiro-stew'),
  snacks('snacks'),
  softDrink('soft-drink'),
  tibs('tibs'),
  vegetables('vegetables'),
  vitamins('vitamins'),
  water('water');

  const ItemIconKey(this.wire);

  /// The API's `icon_key`.
  final String wire;

  /// The picture, bundled by this package.
  AssetImage get image =>
      AssetImage('assets/item_icons/$wire.webp', package: 'core');

  /// The icon for an API `icon_key`. A key this build does not know yet (or
  /// null) is the shopping bags.
  static ItemIconKey fromWire(String? wire) => values.firstWhere(
    (ItemIconKey key) => key.wire == wire,
    orElse: () => itemDefault,
  );
}

/// An item icon, a realistic picture in a circle: 64 in the category row, 40
/// in lists and chips.
///
/// The circle follows the theme, the picture does not. [selected] fills the
/// circle (make the label bold too); [enabled] false (closed, unavailable)
/// fades the whole icon to 40 %.
class ItemIcon extends StatelessWidget {
  const ItemIcon(
    this.iconKey, {
    super.key,
    this.size = 40,
    this.selected,
    this.enabled = true,
    this.circle = true,
    this.semanticLabel,
  });

  /// The color fade between not selected and selected.
  static const Duration fade = Duration(milliseconds: 150);

  final ItemIconKey iconKey;

  /// Diameter of the circle.
  final double size;

  /// Null for an icon that cannot be selected.
  final bool? selected;
  final bool enabled;

  /// False leaves the circle out, on a surface that already is one.
  final bool circle;

  /// Leave null when the item's name is beside the icon.
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    final AdamaGoColors c = AdamaGoColors.of(context);
    final Widget picture = Image(
      image: iconKey.image,
      width: size * 0.75,
      height: size * 0.75,
      filterQuality: FilterQuality.medium,
      semanticLabel: semanticLabel,
      excludeFromSemantics: semanticLabel == null,
    );
    return Opacity(
      opacity: enabled ? 1 : 0.4,
      child: AnimatedContainer(
        duration: MediaQuery.maybeDisableAnimationsOf(context) ?? false
            ? Duration.zero
            : fade,
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration: circle
            ? BoxDecoration(
                color: selected ?? false ? c.iconSelectedBg : c.surface2,
                shape: BoxShape.circle,
              )
            : null,
        child: picture,
      ),
    );
  }
}
