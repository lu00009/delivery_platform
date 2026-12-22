import 'dart:math' as math;

import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../models/merchant.dart';
import '../models/money.dart';
import '../models/order.dart';
import '../theme/adamago_tokens.dart';
import 'buttons.dart';
import 'chips_and_pills.dart';
import 'icons.dart';
import 'money_text.dart';
import 'skeleton.dart';

/// Card surface: `surface`, `border` outline, radius 12, ripple.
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
    return Card(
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
  }
}

/// Network image with the branded placeholder (cream with [placeholderIcon])
/// while loading and when there is no URL, and a broken-image tile when it
/// fails. Cached on disk and in memory (`cached_network_image`).
///
/// The image is decoded at the size it is shown (box size × device pixel
/// ratio), not at its full resolution, which keeps memory low and scrolling
/// smooth on low-end phones. The API serves original files, so the download
/// itself is full size.
class AgImage extends StatelessWidget {
  const AgImage({
    super.key,
    required this.url,
    required this.placeholderIcon,
    this.aspectRatio = 4 / 3,
    this.size,
    this.borderRadius = AdamaGoRadius.cardAll,
  });

  /// Fills the parent's box (which must be bounded), e.g. a header cover.
  const AgImage.fill({
    super.key,
    required this.url,
    required this.placeholderIcon,
    this.borderRadius = BorderRadius.zero,
  }) : aspectRatio = null,
       size = null;

  final String? url;
  final IconData placeholderIcon;

  /// Width / height when neither [size] nor [AgImage.fill] is used.
  final double? aspectRatio;

  /// Square size; else fills the width at [aspectRatio].
  final double? size;
  final BorderRadius borderRadius;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final src = url;
    final placeholder = _Tile(icon: placeholderIcon, color: c.brand);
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
                placeholder: (_, _) => placeholder,
                errorWidget: (_, _, _) =>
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
                placeholderIcon: categoryIcon(m.category),
                aspectRatio: 16 / 9,
              ),
              if (!m.isOpenNow)
                Positioned.fill(
                  child: ColoredBox(color: c.surface.withValues(alpha: 0.4)),
                ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: Text(m.name, style: text.titleMedium)),
                    const SizedBox(width: AdamaGoSpace.s8),
                    m.isOpenNow
                        ? AgStatusPill(
                            label: l.merchantOpen,
                            icon: AgIcons.clock,
                            tone: StatusTone.success,
                          )
                        : AgStatusPill(
                            label: l.merchantClosed,
                            icon: AgIcons.clock,
                            tone: StatusTone.neutral,
                          ),
                  ],
                ),
                const SizedBox(height: AdamaGoSpace.s4),
                Wrap(
                  spacing: AdamaGoSpace.s12,
                  runSpacing: AdamaGoSpace.s4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    if (rating != null)
                      Semantics(
                        label: l.merchantRatingLabel(
                          rating.toStringAsFixed(1),
                          m.ratingCount,
                        ),
                        child: ExcludeSemantics(
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(AgIconsFill.star, size: 16, color: c.brand),
                              const SizedBox(width: AdamaGoSpace.s4),
                              Text(
                                '${rating.toStringAsFixed(1)} (${m.ratingCount})',
                                style: AdamaGoText.tabular(meta),
                              ),
                            ],
                          ),
                        ),
                      ),
                    Text(l.merchantDistanceKm(km), style: meta),
                    Text(
                      l.merchantPrepMinutes(m.prepTimeDefaultMin),
                      style: meta,
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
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
          AspectRatio(aspectRatio: 16 / 9, child: AgSkeleton()),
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

/// Product row: image, name, short description, price, "Add" (or sold out,
/// or the quantity already in the cart).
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
    this.placeholderIcon = AgIcons.bowlFood,
  });

  final String name;
  final Money price;
  final String? description;
  final String? imageUrl;
  final bool available;
  final int quantityInCart;
  final VoidCallback? onAdd;
  final VoidCallback? onTap;

  /// Shown while the image loads or when there is none, e.g. [categoryIcon].
  final IconData placeholderIcon;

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
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(name, style: text.titleMedium),
                    if (desc != null) ...[
                      const SizedBox(height: AdamaGoSpace.s4),
                      Text(
                        desc,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: text.bodySmall!.copyWith(color: c.textSecondary),
                      ),
                    ],
                    const SizedBox(height: AdamaGoSpace.s8),
                    MoneyText(price, style: text.titleMedium),
                    // Under the price rather than under the image, so long
                    // labels and large text wrap instead of overflowing.
                    const SizedBox(height: AdamaGoSpace.s8),
                    if (!available)
                      AgStatusPill(
                        label: l.productSoldOut,
                        icon: AgIcons.xCircle,
                        tone: StatusTone.neutral,
                      )
                    else if (quantityInCart > 0)
                      AgStatusPill(
                        label: l.productInCart(quantityInCart),
                        icon: AgIcons.shoppingCart,
                        tone: StatusTone.success,
                      )
                    else
                      AgButton(
                        label: l.productAdd,
                        onPressed: onAdd,
                        variant: AgButtonVariant.secondary,
                      ),
                  ],
                ),
              ),
              const SizedBox(width: AdamaGoSpace.s12),
              AgImage(
                url: imageUrl,
                placeholderIcon: placeholderIcon,
                size: 88,
              ),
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
      highlighted: !order.status.isFinal,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(order.merchantName, style: text.titleMedium),
              ),
              const SizedBox(width: AdamaGoSpace.s8),
              Flexible(child: AgStatusPill.order(context, order.status)),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          Wrap(
            spacing: AdamaGoSpace.s12,
            runSpacing: AdamaGoSpace.s4,
            children: [
              Text('#${order.shortCode}', style: AdamaGoText.tabular(meta)),
              Text(l.orderItemCount(order.itemCount), style: meta),
              Text(time, style: meta, locale: locale),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          MoneyText(order.total, style: text.titleMedium),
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
