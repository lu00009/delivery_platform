import 'dart:math' as math;

import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../models/merchant.dart';
import '../models/money.dart';
import '../models/order.dart';
import '../theme/adamago_item_icons.dart';
import '../theme/adamago_tokens.dart';
import 'buttons.dart';
import 'chips_and_pills.dart';
import 'icons.dart';
import 'item_visuals.dart';
import 'money_text.dart';
import 'skeleton.dart';

/// Card surface: `surface`, `border` outline, radius 12, ripple, and in light
/// mode the soft card shadow that lifts it off the gray canvas.
class AgCard extends StatelessWidget {
  const AgCard({
    super.key,
    required this.child,
    this.onTap,
    this.highlighted = false,
    this.padding = const EdgeInsets.all(AdamaGoSpace.s16),
  });

  final Widget child;
  final VoidCallback? onTap;

  /// `action` border, e.g. an active order.
  final bool highlighted;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final card = Card(
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        borderRadius: AdamaGoRadius.cardAll,
        side: BorderSide(
          color: highlighted ? c.action : c.border,
          width: highlighted ? 2 : 1,
        ),
      ),
      child: InkWell(
        onTap: onTap,
        child: Padding(padding: padding, child: child),
      ),
    );
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: AdamaGoRadius.cardAll,
        boxShadow: Theme.of(context).brightness == Brightness.light
            ? AdamaGoShadow.card
            : null,
      ),
      child: card,
    );
  }
}

/// Network image: a skeleton while it loads, and the [placeholder] (the item's
/// or store type's picture) when there is no URL or it fails. Cached on disk
/// and in memory (`cached_network_image`).
///
/// The image is decoded at the size it is shown (box size × device pixel
/// ratio), not at its full resolution, which keeps memory low and scrolling
/// smooth on low-end phones. Lists get the small copy's URL from the API, so
/// the download is small too.
class AgImage extends StatelessWidget {
  const AgImage({
    super.key,
    required this.url,
    this.placeholderIcon = AgIcons.image,
    this.placeholder,
    this.aspectRatio = 4 / 3,
    this.size,
    this.borderRadius = AdamaGoRadius.cardAll,
  });

  /// Fills the parent's box (which must be bounded), e.g. a header cover.
  const AgImage.fill({
    super.key,
    required this.url,
    this.placeholderIcon = AgIcons.image,
    this.placeholder,
    this.borderRadius = BorderRadius.zero,
  }) : aspectRatio = null,
       size = null;

  final String? url;
  final IconData placeholderIcon;

  /// Shown instead of [placeholderIcon], e.g. an `AgIconCover`. Without one, a
  /// photo that fails (a courier's, say) shows a broken-image tile.
  final Widget? placeholder;

  /// Width / height when neither [size] nor [AgImage.fill] is used.
  final double? aspectRatio;

  /// Square size; else fills the width at [aspectRatio].
  final double? size;
  final BorderRadius borderRadius;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final src = url;
    final placeholder =
        this.placeholder ??
        _Tile(icon: placeholderIcon, color: c.textSecondary);
    final Widget image = src == null || src.isEmpty
        ? placeholder
        : LayoutBuilder(
            builder: (context, constraints) {
              final reduceMotion =
                  MediaQuery.maybeDisableAnimationsOf(context) ?? false;
              return CachedNetworkImage(
                imageUrl: src,
                fit: BoxFit.cover,
                width: double.infinity,
                height: double.infinity,
                memCacheWidth: decodeWidth(
                  constraints,
                  MediaQuery.devicePixelRatioOf(context),
                ),
                fadeInDuration: reduceMotion
                    ? Duration.zero
                    : const Duration(milliseconds: 150),
                fadeOutDuration: Duration.zero,
                // Lists have many images: not "Loading" for each.
                placeholder: (_, _) =>
                    const ExcludeSemantics(child: AgSkeleton(radius: 0)),
                errorWidget: (_, _, _) =>
                    this.placeholder ??
                    _Tile(icon: AgIcons.imageBroken, color: c.textSecondary),
              );
            },
          );
    final rounded = borderRadius == BorderRadius.zero
        ? image
        : ClipRRect(borderRadius: borderRadius, child: image);
    final s = size;
    final ratio = aspectRatio;
    if (s != null) {
      return SizedBox.square(dimension: s, child: rounded);
    }
    if (ratio != null) {
      return AspectRatio(aspectRatio: ratio, child: rounded);
    }
    return SizedBox.expand(child: rounded);
  }

  /// Pixel width to decode an image shown in [constraints]. The longer side
  /// of the box, so a cropped (`BoxFit.cover`) image stays sharp in both
  /// directions for the usual square and landscape photos. Null (full size)
  /// when the box is unbounded.
  static int? decodeWidth(BoxConstraints constraints, double pixelRatio) {
    final w = constraints.maxWidth;
    final h = constraints.maxHeight;
    final longest = math.max(w.isFinite ? w : 0.0, h.isFinite ? h : 0.0);
    if (longest <= 0) {
      return null;
    }
    return (longest * pixelRatio).ceil();
  }
}

class _Tile extends StatelessWidget {
  const _Tile({required this.icon, required this.color});

  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) => ColoredBox(
    color: AdamaGoColors.of(context).surface2,
    child: Center(child: Icon(icon, color: color, size: 32)),
  );
}

/// Merchant card for browse lists.
class AgMerchantCard extends StatelessWidget {
  const AgMerchantCard({super.key, required this.merchant, this.onTap});

  final MerchantCard merchant;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    final m = merchant;
    final km = (m.distanceM / 1000).toStringAsFixed(1);
    final rating = m.ratingAvg;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    return AgCard(
      onTap: onTap,
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // A translucent veil dims closed merchants. Cheaper than Opacity,
          // which would paint every card's image offscreen while scrolling.
          Stack(
            children: [
              AgImage(
                url: m.coverUrl,
                placeholder: AgIconCover(icons: [categoryItemIcon(m.category)]),
                aspectRatio: 2,
                borderRadius: BorderRadius.zero,
              ),
              if (!m.isOpenNow)
                Positioned.fill(
                  child: ColoredBox(color: c.surface.withValues(alpha: 0.4)),
                ),
              PositionedDirectional(
                top: AdamaGoSpace.s8,
                start: AdamaGoSpace.s8,
                child: AgStatusPill(
                  label: m.isOpenNow ? l.merchantOpen : l.merchantClosed,
                  icon: m.isOpenNow ? AgIcons.checkCircle : AgIcons.clock,
                  tone: m.isOpenNow ? StatusTone.success : StatusTone.neutral,
                ),
              ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s12),
            child: _withLogo(
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(child: Text(m.name, style: text.titleMedium)),
                      if (rating != null) ...[
                        const SizedBox(width: AdamaGoSpace.s8),
                        Semantics(
                          label: l.merchantRatingLabel(
                            rating.toStringAsFixed(1),
                            m.ratingCount,
                          ),
                          child: ExcludeSemantics(
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(AgIconsFill.star, size: 16, color: c.text),
                                const SizedBox(width: AdamaGoSpace.s4),
                                Text(
                                  '${rating.toStringAsFixed(1)} (${m.ratingCount})',
                                  style: AdamaGoText.tabular(meta),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: AdamaGoSpace.s4),
                  Text(
                    '${l.merchantPrepMinutes(m.prepTimeDefaultMin)} · '
                    '${l.merchantDistanceKm(km)}',
                    style: meta,
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// The logo beside the name, when the store has one.
  Widget _withLogo(Widget details) {
    final url = merchant.logoUrl;
    if (url == null || url.isEmpty) {
      return details;
    }
    return Row(
      children: [
        AgItemImage(
          url: url,
          icon: categoryItemIcon(merchant.category),
          size: 48,
        ),
        const SizedBox(width: AdamaGoSpace.s12),
        Expanded(child: details),
      ],
    );
  }

  /// Loading placeholder of the same size.
  static Widget skeleton() => const _MerchantCardSkeleton();
}

class _MerchantCardSkeleton extends StatelessWidget {
  const _MerchantCardSkeleton();

  @override
  Widget build(BuildContext context) {
    return const AgCard(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AspectRatio(aspectRatio: 2, child: AgSkeleton(radius: 0)),
          Padding(
            padding: EdgeInsets.all(AdamaGoSpace.s12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                AgSkeleton(width: 160, height: 20),
                SizedBox(height: AdamaGoSpace.s8),
                AgSkeleton(width: 220, height: 14),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Product row: photo (or item icon), name, short description, price and a
/// round "+" (or sold out, or the quantity already in the cart).
class AgProductRow extends StatelessWidget {
  const AgProductRow({
    super.key,
    required this.name,
    required this.price,
    this.description,
    this.imageUrl,
    this.available = true,
    this.quantityInCart = 0,
    this.onAdd,
    this.onTap,
    this.icon = ItemIconKey.itemDefault,
  });

  final String name;
  final Money price;
  final String? description;
  final String? imageUrl;
  final bool available;
  final int quantityInCart;
  final VoidCallback? onAdd;
  final VoidCallback? onTap;

  /// Shown when there is no photo or it fails.
  final ItemIconKey icon;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    final desc = description;
    return InkWell(
      onTap: available ? onTap : null,
      child: Opacity(
        opacity: available ? 1 : 0.6,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s12),
          child: Row(
            children: [
              AgItemImage(url: imageUrl, icon: icon),
              const SizedBox(width: AdamaGoSpace.s12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(name, style: text.titleMedium),
                    if (desc != null && desc.isNotEmpty)
                      Text(
                        desc,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: text.bodySmall!.copyWith(color: c.textSecondary),
                      ),
                    const SizedBox(height: AdamaGoSpace.s4),
                    MoneyText(price, style: text.titleMedium),
                    if (!available) ...[
                      const SizedBox(height: AdamaGoSpace.s8),
                      AgStatusPill(
                        label: l.productSoldOut,
                        icon: AgIcons.xCircle,
                        tone: StatusTone.neutral,
                      ),
                    ] else if (quantityInCart > 0) ...[
                      const SizedBox(height: AdamaGoSpace.s8),
                      AgStatusPill(
                        label: l.productInCart(quantityInCart),
                        icon: AgIcons.checkCircle,
                        tone: StatusTone.success,
                      ),
                    ],
                  ],
                ),
              ),
              if (available) ...[
                const SizedBox(width: AdamaGoSpace.s12),
                AgRoundButton(
                  icon: AgIcons.plus,
                  tooltip: l.productAdd,
                  onPressed: onAdd,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Order card for the order history.
class AgOrderCard extends StatelessWidget {
  const AgOrderCard({super.key, required this.order, this.onTap});

  final OrderSummary order;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    final locale = Localizations.localeOf(context);
    final time = MaterialLocalizations.of(context)
        .formatShortDate(order.createdAt.toLocal());
    return AgCard(
      onTap: onTap,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const ItemIcon(ItemIconKey.itemDefault, size: 48),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // A Wrap: with large text the amount goes under the name.
                SizedBox(
                  width: double.infinity,
                  child: Wrap(
                    alignment: WrapAlignment.spaceBetween,
                    spacing: AdamaGoSpace.s8,
                    children: [
                      Text(order.merchantName, style: text.titleMedium),
                      MoneyText(order.total, style: text.titleMedium),
                    ],
                  ),
                ),
                const SizedBox(height: AdamaGoSpace.s4),
                Wrap(
                  spacing: AdamaGoSpace.s12,
                  children: [
                    Text(
                      '#${order.shortCode}',
                      style: AdamaGoText.tabular(meta),
                    ),
                    Text(l.orderItemCount(order.itemCount), style: meta),
                    Text(time, style: meta, locale: locale),
                  ],
                ),
                const SizedBox(height: AdamaGoSpace.s8),
                AgStatusPill.order(context, order.status),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Opens [url] full screen: the whole photo, pinch to zoom, a close button.
Future<void> showAgPhoto(BuildContext context, String url) =>
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        fullscreenDialog: true,
        builder: (_) => AgPhotoView(url: url),
      ),
    );

/// One photo on its own screen, uncropped, zoomable up to 5×.
class AgPhotoView extends StatelessWidget {
  const AgPhotoView({super.key, required this.url});

  final String url;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return Scaffold(
      backgroundColor: c.bg,
      appBar: AppBar(
        backgroundColor: c.bg,
        leading: const CloseButton(key: ValueKey('photo-view-close')),
      ),
      body: InteractiveViewer(
        key: const ValueKey('photo-view'),
        maxScale: 5,
        child: Center(
          child: CachedNetworkImage(
            imageUrl: url,
            fit: BoxFit.contain,
            placeholder: (_, _) =>
                const Center(child: CircularProgressIndicator()),
            errorWidget: (_, _, _) =>
                Icon(AgIcons.imageBroken, color: c.textSecondary, size: 48),
          ),
        ),
      ),
    );
  }
}
