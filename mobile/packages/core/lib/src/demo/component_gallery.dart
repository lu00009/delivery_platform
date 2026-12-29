import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../errors/app_failure.dart';
import '../l10n/locale_controller.dart';
import '../l10n/localization.dart';
import '../models/enums.dart';
import '../models/merchant.dart';
import '../models/money.dart';
import '../models/order.dart';
import '../theme/adamago_item_icons.dart';
import '../theme/adamago_tokens.dart';
import '../ui/banners.dart';
import '../ui/buttons.dart';
import '../ui/cards.dart';
import '../ui/chips_and_pills.dart';
import '../ui/icons.dart';
import '../ui/inputs.dart';
import '../ui/sheets.dart';
import '../ui/skeleton.dart';
import '../ui/states.dart';

/// Every core component in light and dark (a tab each), in the current
/// language. A developer screen: section titles and sample data are fixed
/// English/Amharic demo content, not app strings.
class ComponentGalleryScreen extends ConsumerWidget {
  const ComponentGalleryScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ethiopic = ref.watch(effectiveLanguageProvider) == AppLanguage.am;
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: Text(context.l10n.demoComponentGallery),
          bottom: const TabBar(
            tabs: [
              // Icon beside the label, so the tab still fits at 200 % text.
              Tab(
                child: _TabLabel(icon: AgIcons.sun, label: 'Light'),
              ),
              Tab(
                child: _TabLabel(icon: AgIcons.moon, label: 'Dark'),
              ),
            ],
          ),
        ),
        body: TabBarView(
          children: [
            _Themed(theme: AdamaGoTheme.light(ethiopic: ethiopic)),
            _Themed(theme: AdamaGoTheme.dark(ethiopic: ethiopic)),
          ],
        ),
      ),
    );
  }
}

class _TabLabel extends StatelessWidget {
  const _TabLabel({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Icon(icon),
      const SizedBox(width: AdamaGoSpace.s8),
      Flexible(child: Text(label, overflow: TextOverflow.ellipsis)),
    ],
  );
}

class _Themed extends StatelessWidget {
  const _Themed({required this.theme});

  final ThemeData theme;

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: theme,
      child: Builder(
        builder: (context) => ColoredBox(
          color: AdamaGoColors.of(context).bg,
          child: const _GalleryBody(),
        ),
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section(this.title, this.children);

  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: AdamaGoSpace.s32),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            title,
            style: Theme.of(context).textTheme.titleLarge!
                .copyWith(color: c.text),
          ),
          const SizedBox(height: AdamaGoSpace.s12),
          for (final child in children) ...[
            child,
            const SizedBox(height: AdamaGoSpace.s12),
          ],
        ],
      ),
    );
  }
}

class _IconSample extends StatelessWidget {
  const _IconSample({
    required this.icon,
    required this.label,
    this.bold = false,
  });

  final Widget icon;
  final String label;
  final bool bold;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme.labelSmall!;
    return SizedBox(
      width: 96,
      child: Column(
        children: [
          icon,
          const SizedBox(height: AdamaGoSpace.s4),
          Text(
            label,
            textAlign: TextAlign.center,
            style: bold
                ? AdamaGoText.withWeight(style, FontWeight.w700)
                : style,
          ),
        ],
      ),
    );
  }
}

class _GalleryBody extends StatefulWidget {
  const _GalleryBody();

  @override
  State<_GalleryBody> createState() => _GalleryBodyState();
}

class _GalleryBodyState extends State<_GalleryBody> {
  final _text = TextEditingController(text: 'Near Adama University main gate');
  final _textError = TextEditingController();
  final _phone = TextEditingController();
  final _otp = TextEditingController(text: '123');
  final _otpError = TextEditingController(text: '481');
  final _selected = <MerchantCategory>{MerchantCategory.food};
  bool _bannerVisible = true;

  @override
  void dispose() {
    _text.dispose();
    _textError.dispose();
    _phone.dispose();
    _otp.dispose();
    _otpError.dispose();
    super.dispose();
  }

  static final _now = DateTime.utc(2026, 12, 14, 9, 30);

  static const _merchant = MerchantCard(
    id: 'm1',
    slug: 'kategna-adama',
    name: 'Kategna Restaurant · ቃተኛ',
    category: MerchantCategory.food,
    description: null,
    logoUrl: null,
    coverUrl: null,
    addressText: 'Near Adama University',
    latitude: 8.54,
    longitude: 39.27,
    distanceM: 1200,
    isOpenNow: true,
    ratingAvg: 4.6,
    ratingCount: 128,
    prepTimeDefaultMin: 25,
  );

  static OrderSummary _order(OrderStatus status) => OrderSummary(
    id: 'o-${status.name}',
    shortCode: 'AG7K2Q',
    merchantId: 'm1',
    merchantName: 'Kategna Restaurant',
    status: status,
    itemCount: 3,
    totalSantim: 112000,
    createdAt: _now,
    updatedAt: _now,
  );

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        _Section('Buttons', [
          AgButton(label: l.commonContinue, onPressed: () {}),
          AgButton(
            label: l.authSendCode,
            onPressed: () {},
            variant: AgButtonVariant.secondary,
          ),
          AgButton(
            label: l.authResend,
            onPressed: () {},
            variant: AgButtonVariant.tertiary,
          ),
          AgButton(
            label: l.commonSignOut,
            onPressed: () {},
            variant: AgButtonVariant.destructive,
          ),
          AgButton(label: l.authVerify, onPressed: () {}, loading: true),
          AgButton(label: l.commonContinue, onPressed: null),
          AgButton(
            label: l.orderStatusPickedUp,
            icon: AgIcons.package,
            onPressed: () {},
            size: AgButtonSize.large,
          ),
          AgPayButton(amount: const Money(112000), onPressed: () {}),
          AgPayButton(
            amount: const Money(112000),
            onPressed: () {},
            disabledReason: l.errorPhoneRequired,
          ),
        ]),
        _Section('Inputs', [
          AgTextField(
            label: 'Landmark',
            controller: _text,
            helper: 'Helps the courier find you',
          ),
          AgTextField(
            label: 'Landmark',
            controller: _textError,
            error: l.errorValidation,
          ),
          AgPhoneField(controller: _phone),
          AgOtpInput(controller: _otp, autofocus: false),
          AgOtpInput(
            controller: _otpError,
            length: 4,
            autofocus: false,
            error: l.errorOtpInvalidAttempts(2),
          ),
        ]),
        _Section('Chips', [
          Wrap(
            spacing: AdamaGoSpace.s8,
            runSpacing: AdamaGoSpace.s8,
            children: [
              for (final category in const [
                MerchantCategory.food,
                MerchantCategory.groceryShop,
                MerchantCategory.pharmacy,
              ])
                AgChip(
                  label: switch (category) {
                    MerchantCategory.food => 'Food · ምግብ',
                    MerchantCategory.groceryShop => 'Groceries',
                    _ => 'Pharmacy',
                  },
                  icon: categoryIcon(category),
                  selected: _selected.contains(category),
                  onSelected: (on) => setState(
                    () => on
                        ? _selected.add(category)
                        : _selected.remove(category),
                  ),
                ),
              AgChip(label: 'Open now', selected: true, onSelected: (_) {}),
              AgChip(
                label: 'Free delivery',
                selected: false,
                onSelected: (_) {},
              ),
            ],
          ),
        ]),
        _Section('Item icons', [
          Wrap(
            spacing: AdamaGoSpace.s8,
            runSpacing: AdamaGoSpace.s12,
            children: [
              for (final key in ItemIconKey.values)
                _IconSample(icon: ItemIcon(key, size: 64), label: key.wire),
            ],
          ),
          const Wrap(
            spacing: AdamaGoSpace.s8,
            children: [
              _IconSample(icon: ItemIcon(ItemIconKey.burger), label: '40'),
              _IconSample(
                icon: ItemIcon(ItemIconKey.burger, selected: true),
                label: 'Selected',
                bold: true,
              ),
              _IconSample(
                icon: ItemIcon(ItemIconKey.burger, enabled: false),
                label: 'Closed',
              ),
            ],
          ),
        ]),
        _Section('Status pills', [
          Wrap(
            spacing: AdamaGoSpace.s8,
            runSpacing: AdamaGoSpace.s8,
            children: [
              for (final s in OrderStatus.values)
                AgStatusPill.order(context, s),
            ],
          ),
        ]),
        _Section('Cards', [
          AgMerchantCard(merchant: _merchant, onTap: () {}),
          AgMerchantCard(
            merchant: _merchant.copyWith(
              name: 'Adama Fresh Market',
              category: MerchantCategory.groceryShop,
              isOpenNow: false,
              ratingAvg: null,
            ),
          ),
          AgMerchantCard.skeleton(),
          AgCard(
            child: Column(
              children: [
                AgProductRow(
                  name: 'Shiro Wat · ሽሮ ወጥ',
                  description: 'Chickpea stew with injera, served hot.',
                  price: const Money(18000),
                  onAdd: () {},
                ),
                const Divider(),
                const AgProductRow(
                  name: 'Special Kitfo',
                  price: Money(42000),
                  quantityInCart: 2,
                ),
                const Divider(),
                const AgProductRow(
                  name: 'Tibs Firfir',
                  price: Money(25000),
                  available: false,
                ),
              ],
            ),
          ),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: AgProductTile(
                  name: 'Shiro Wat · ሽሮ ወጥ',
                  description: 'Chickpea stew with injera, served hot.',
                  price: const Money(18000),
                  onAdd: () {},
                ),
              ),
              const SizedBox(width: AdamaGoSpace.s16),
              const Expanded(
                child: AgProductTile(
                  name: 'Special Kitfo',
                  price: Money(42000),
                ),
              ),
            ],
          ),
          AgOrderCard(order: _order(OrderStatus.onTheWay), onTap: () {}),
          AgOrderCard(order: _order(OrderStatus.delivered), onTap: () {}),
        ]),
        _Section('Banners', [
          if (_bannerVisible)
            AgBanner(
              message: l.stateOfflineBanner,
              tone: StatusTone.warning,
              onDismiss: () => setState(() => _bannerVisible = false),
            ),
          AgBanner(message: l.errorPhoneRequired, tone: StatusTone.info),
          AgBanner(
            message: l.errorServerUnavailable,
            tone: StatusTone.error,
            actionLabel: l.commonRetry,
            onAction: () {},
          ),
          AgBanner(message: l.authCodeResent, tone: StatusTone.success),
        ]),
        _Section('Bottom sheet', [
          AgButton(
            label: 'Open bottom sheet',
            variant: AgButtonVariant.secondary,
            onPressed: () => showAgBottomSheet<void>(
              context: context,
              title: 'Shiro Wat · ሽሮ ወጥ',
              body: Text(
                'Chickpea stew with injera, served hot.\n\n' * 4,
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              stickyAction: AgPayButton(
                amount: const Money(18000),
                onPressed: () => Navigator.of(context).pop(),
              ),
            ),
          ),
        ]),
        const _Section('Skeletons', [
          AgSkeleton(height: 20, width: 200),
          AgSkeleton(height: 14),
          AgSkeleton(height: 120, radius: 12),
        ]),
        _Section('States', [
          const SizedBox(height: 320, child: AgEmptyState()),
          SizedBox(
            height: 360,
            child: AgErrorState(
              failure: const ServerFailure(
                statusCode: 503,
                code: 'HTTP_503',
                requestId: '0190a1b2-demo',
              ),
              onRetry: () {},
            ),
          ),
          SizedBox(height: 360, child: AgOfflineState(onRetry: () {})),
          const SizedBox(height: 120, child: AgLoadingState()),
        ]),
      ],
    );
  }
}
