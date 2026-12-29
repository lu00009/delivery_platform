import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/navigation.dart';
import '../delivery/part2_common.dart';
import '../issues/issue_sheet.dart';
import 'check_item_step.dart';
import 'parcel_controller.dart';
import 'parcel_models.dart';
import 'wait_timer.dart';

/// Where the active parcel opens.
const parcelPath = '/parcel';

/// `/parcel`: the courier's active parcel and its steps. Opens after
/// accepting a parcel offer and when the app restarts mid-parcel.
class ParcelScreen extends ConsumerWidget {
  const ParcelScreen({super.key});

  void _home(BuildContext context, WidgetRef ref) {
    ref.read(parcelControllerProvider.notifier).reset();
    context.go('/');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(parcelControllerProvider);
    final s = ref.watch(courierStringsProvider);
    final controller = ref.read(parcelControllerProvider.notifier);
    final current = state.parcel.value;
    final end = state.end;
    final ended = state.ended;

    final Widget body;
    if (end != null) {
      body = _Ended(end: end, parcel: ended, onDone: () => _home(context, ref));
    } else if (current != null && current.returning && !state.returnSeen) {
      body = AgEmptyState(
        key: const ValueKey('return-notice'),
        icon: AgIcons.arrowUUpLeft,
        title: s.parcelReturnTitle,
        message: s.parcelReturnBody,
        actionLabel: s.parcelReturnStart,
        onAction: controller.returnNoticeSeen,
      );
    } else {
      body = RefreshIndicator(
        onRefresh: controller.refresh,
        child: AsyncValueView<CourierParcel?>(
          value: state.parcel,
          onRetry: () => unawaited(controller.refresh()),
          isEmpty: (p) => p == null,
          empty: AgEmptyState(
            icon: AgIcons.package,
            title: s.parcelNone,
            message: s.deliveryNoneBody,
            actionLabel: s.backToHome,
            onAction: () => _home(context, ref),
          ),
          data: (p) => _ParcelBody(parcel: p!, state: state),
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: Text(
          current == null ? s.parcelNone : s.parcelTitle(current.shortCode),
        ),
        actions: [
          if (current != null)
            IconButton(
              key: const ValueKey('report-issue'),
              tooltip: s.issueOpen,
              icon: const Icon(AgIcons.warning),
              onPressed: () => showParcelIssueSheet(context, current.id),
            ),
        ],
      ),
      body: ConnectivityBanner(child: body),
    );
  }
}

class _ParcelBody extends ConsumerWidget {
  const _ParcelBody({required this.parcel, required this.state});

  final CourierParcel parcel;
  final ParcelState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final error = state.error;
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        Row(
          children: [
            AgStatusPill(
              key: const ValueKey('parcel-label'),
              label: s.parcelLabel,
              icon: parcelSizeIcon(parcel.size),
              tone: StatusTone.info,
            ),
            const SizedBox(width: AdamaGoSpace.s8),
            Expanded(child: Text(parcelSizeLabel(l, parcel.size))),
          ],
        ),
        if (parcel.returning) ...[
          const SizedBox(height: AdamaGoSpace.s8),
          AgBanner(
            key: const ValueKey('returning'),
            message: s.parcelReturningBanner,
            tone: StatusTone.warning,
          ),
        ],
        const SizedBox(height: AdamaGoSpace.s12),
        _Destination(parcel: parcel),
        const SizedBox(height: AdamaGoSpace.s16),
        if (parcel.returning)
          _ReturnSteps(parcel: parcel, state: state)
        else
          _Steps(parcel: parcel, state: state),
        if (error != null) ...[
          const SizedBox(height: AdamaGoSpace.s8),
          AgBanner(
            key: const ValueKey('step-error'),
            message: error.message(l),
            tone: StatusTone.error,
          ),
        ],
        const SizedBox(height: AdamaGoSpace.s16),
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(AgIcons.wallet),
          title: Text(s.earningLabel),
          trailing: AmountText(moneyText(ref, parcel.earning)),
        ),
        AgButton(
          label: s.issueOpen,
          variant: AgButtonVariant.tertiary,
          icon: AgIcons.warning,
          onPressed: () => showParcelIssueSheet(context, parcel.id),
        ),
      ],
    );
  }
}

/// Where to go now and who to meet: the sender until pickup and while
/// returning, else the recipient.
class _Destination extends ConsumerWidget {
  const _Destination({required this.parcel});

  final CourierParcel parcel;

  Future<void> _navigate(BuildContext context, WidgetRef ref) async {
    final s = ref.read(courierStringsProvider);
    final messenger = ScaffoldMessenger.of(context);
    final place = parcel.destination;
    final ok = await ref
        .read(mapLauncherProvider)
        .directionsTo(
          latitude: place.latitude,
          longitude: place.longitude,
          label: identical(place, parcel.pickup)
              ? s.pickupLabel
              : s.dropOffLabel,
        );
    if (!ok) {
      messenger.showSnackBar(SnackBar(content: Text(s.navigateFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final theme = Theme.of(context).textTheme;
    final place = parcel.destination;
    final toSender = identical(place, parcel.pickup);
    final (name, phone) = toSender
        ? (place.contactName, place.contactPhone)
        : (
            place.recipientName ?? place.contactName,
            place.recipientPhone ?? place.contactPhone,
          );
    return AgCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            parcel.returning
                ? s.parcelBackToSender
                : (toSender ? s.pickupLabel : s.dropOffLabel),
            style: theme.bodySmall,
          ),
          Text(place.addressText, style: theme.titleMedium),
          if (place.landmark != null) Text(s.landmarkLine(place.landmark!)),
          if (place.instructions != null)
            Text(s.instructionsLine(place.instructions!)),
          Text(
            toSender ? s.parcelSenderLine(name) : s.parcelRecipientLine(name),
          ),
          // Someone else hands it over or receives it for them.
          if (!toSender &&
              place.recipientName != null &&
              place.contactName != place.recipientName)
            Text(s.parcelContactLine(place.contactName, place.contactPhone)),
          Text(s.phoneLine(phone), key: const ValueKey('destination-phone')),
          const SizedBox(height: AdamaGoSpace.s12),
          AgButton(
            key: const ValueKey('navigate'),
            label: s.navigate,
            icon: AgIcons.navigationArrow,
            variant: AgButtonVariant.secondary,
            expand: true,
            onPressed: () => _navigate(context, ref),
          ),
        ],
      ),
    );
  }
}

/// The steps of a parcel on its way: done ones checked, the current one
/// open, later ones greyed.
class _Steps extends ConsumerWidget {
  const _Steps({required this.parcel, required this.state});

  final CourierParcel parcel;
  final ParcelState state;

  /// 0 go to pickup, 1 check item, 2 pickup code, 3 go to drop-off,
  /// 4 delivery code.
  int _current() => switch (parcel.currentStep) {
    ParcelStep.goToPickup => 0,
    ParcelStep.pickUp => state.checkedPhotoKey == null ? 1 : 2,
    ParcelStep.goToDropoff => 3,
    ParcelStep.handOver => 4,
    ParcelStep.contactSupport =>
      parcel.status == ParcelStatus.courierAtPickup ? 2 : 4,
    ParcelStep.returnToSender || ParcelStep.unknown => -1,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final controller = ref.read(parcelControllerProvider.notifier);
    final current = _current();
    final busy = state.inFlight != null;
    final locked = parcel.currentStep == ParcelStep.contactSupport;
    final waitStart = state.waitStart(parcel);
    final labels = [
      s.parcelStepGoToPickup,
      s.parcelStepCheckItem,
      s.parcelStepPickupCode,
      s.parcelStepGoToDropoff,
      s.parcelStepDeliveryCode,
    ];

    Widget open(int i) => switch (i) {
      0 => _StepButton(
        stepKey: 'step-0',
        label: s.parcelArrivedAtPickup,
        loading: state.inFlight == ParcelAction.arrivedAtPickup,
        onPressed: busy ? null : controller.arrivedAtPickup,
      ),
      1 => CheckItemStep(parcel: parcel, busy: busy),
      3 => _StepButton(
        stepKey: 'step-3',
        label: s.parcelArrivedAtDropoff,
        loading: state.inFlight == ParcelAction.arrivedAtDropoff,
        onPressed: busy ? null : controller.arrivedAtDropoff,
      ),
      _ when locked => AgBanner(
        key: const ValueKey('code-locked'),
        message: s.parcelCodeLocked,
        tone: StatusTone.error,
      ),
      2 => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ParcelCodeEntry(
            key: const ValueKey('pickup-code-entry'),
            fieldKey: 'pickup-code',
            label: s.parcelPickupCodeLabel,
            hint: s.parcelPickupCodeHint,
            confirmLabel: s.parcelPickupConfirm,
            attemptsLeft: state.attemptsLeft,
            busy: busy,
            loading: state.inFlight == ParcelAction.pickedUp,
            onSubmit: controller.pickedUp,
          ),
          AgButton(
            key: const ValueKey('recheck-item'),
            label: s.parcelRetakePhoto,
            variant: AgButtonVariant.tertiary,
            onPressed: busy ? null : controller.recheckItem,
          ),
        ],
      ),
      _ => ParcelCodeEntry(
        key: const ValueKey('delivery-code-entry'),
        fieldKey: 'delivery-code',
        label: s.parcelDeliveryCodeLabel,
        hint: s.parcelDeliveryCodeHint,
        confirmLabel: s.codeConfirm,
        attemptsLeft: state.attemptsLeft,
        busy: busy,
        loading: state.inFlight == ParcelAction.deliver,
        onSubmit: controller.deliver,
      ),
    };

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var i = 0; i < labels.length; i++)
          if (i < current)
            _DoneStep(index: i, label: labels[i])
          else if (i == current)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (waitStart != null && (i == 1 || i == 4)) ...[
                    WaitTimer(
                      start: waitStart,
                      freeWaitMin: parcel.freeWaitMin,
                    ),
                    const SizedBox(height: AdamaGoSpace.s12),
                  ],
                  open(i),
                ],
              ),
            )
          else
            _LaterStep(index: i, label: labels[i]),
      ],
    );
  }
}

/// While an admin sends the parcel back: go back to the sender → arrived
/// (wait) → the sender's return code.
class _ReturnSteps extends ConsumerWidget {
  const _ReturnSteps({required this.parcel, required this.state});

  final CourierParcel parcel;
  final ParcelState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final controller = ref.read(parcelControllerProvider.notifier);
    final busy = state.inFlight != null;
    final atSender = state.atSender(parcel);
    final waitStart = state.waitStart(parcel);
    final locked = parcel.currentStep == ParcelStep.contactSupport;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!atSender && !locked)
          _StepButton(
            stepKey: 'return-arrived',
            label: s.parcelArrivedAtSender,
            loading: state.inFlight == ParcelAction.arrivedAtDropoff,
            onPressed: busy ? null : controller.arrivedAtDropoff,
          )
        else ...[
          _DoneStep(index: 10, label: s.parcelStepBackToSender),
          if (waitStart != null) ...[
            WaitTimer(start: waitStart, freeWaitMin: parcel.freeWaitMin),
            const SizedBox(height: AdamaGoSpace.s12),
          ],
          if (locked)
            AgBanner(
              key: const ValueKey('code-locked'),
              message: s.parcelCodeLocked,
              tone: StatusTone.error,
            )
          else
            ParcelCodeEntry(
              key: const ValueKey('return-code-entry'),
              fieldKey: 'return-code',
              label: s.parcelReturnCodeLabel,
              hint: s.parcelReturnCodeHint,
              confirmLabel: s.parcelReturnConfirm,
              attemptsLeft: state.attemptsLeft,
              busy: busy,
              loading: state.inFlight == ParcelAction.deliver,
              onSubmit: controller.deliver,
            ),
        ],
        if (!atSender && !locked)
          _LaterStep(index: 11, label: s.parcelStepReturnCode),
      ],
    );
  }
}

class _StepButton extends StatelessWidget {
  const _StepButton({
    required this.stepKey,
    required this.label,
    required this.loading,
    required this.onPressed,
  });

  final String stepKey;
  final String label;
  final bool loading;
  final Future<void> Function()? onPressed;

  @override
  Widget build(BuildContext context) {
    final press = onPressed;
    return AgButton(
      key: ValueKey(stepKey),
      label: label,
      size: AgButtonSize.large,
      loading: loading,
      onPressed: press == null ? null : () => unawaited(press()),
    );
  }
}

class _DoneStep extends ConsumerWidget {
  const _DoneStep({required this.index, required this.label});

  final int index;
  final String label;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return ListTile(
      key: ValueKey('step-$index-done'),
      contentPadding: EdgeInsets.zero,
      leading: Icon(
        AgIcons.checkCircle,
        color: AdamaGoColors.of(context).success,
      ),
      title: Text(label),
      trailing: Text(s.stepDone),
    );
  }
}

class _LaterStep extends StatelessWidget {
  const _LaterStep({required this.index, required this.label});

  final int index;
  final String label;

  @override
  Widget build(BuildContext context) => ListTile(
    key: ValueKey('step-$index-later'),
    enabled: false,
    contentPadding: EdgeInsets.zero,
    leading: Icon(
      AgIcons.clock,
      color: AdamaGoColors.of(context).textSecondary,
    ),
    title: Text(label),
  );
}

/// A 4-digit code and its confirm button. Tries are limited, so a typo on
/// the 4th digit does not submit: the courier confirms.
class ParcelCodeEntry extends ConsumerStatefulWidget {
  const ParcelCodeEntry({
    super.key,
    required this.fieldKey,
    required this.label,
    required this.hint,
    required this.confirmLabel,
    required this.attemptsLeft,
    required this.busy,
    required this.loading,
    required this.onSubmit,
  });

  /// The code field's key; the button is `<fieldKey>-confirm`.
  final String fieldKey;
  final String label;
  final String hint;
  final String confirmLabel;
  final int? attemptsLeft;
  final bool busy;
  final bool loading;
  final Future<void> Function(String code) onSubmit;

  @override
  ConsumerState<ParcelCodeEntry> createState() => _ParcelCodeEntryState();
}

class _ParcelCodeEntryState extends ConsumerState<ParcelCodeEntry> {
  final _code = TextEditingController();

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final code = _code.text;
    if (code.length != 4) {
      return;
    }
    await widget.onSubmit(code);
    if (mounted && ref.read(parcelControllerProvider).attemptsLeft != null) {
      _code.clear();
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final theme = Theme.of(context).textTheme;
    final left = widget.attemptsLeft;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(widget.label, style: theme.titleMedium),
        Text(widget.hint, style: theme.bodySmall),
        const SizedBox(height: AdamaGoSpace.s8),
        AgOtpInput(
          key: ValueKey(widget.fieldKey),
          controller: _code,
          length: 4,
          autofocus: false,
          enabled: !widget.busy,
          error: left == null ? null : s.codeWrong(left),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        ListenableBuilder(
          listenable: _code,
          builder: (context, _) => AgButton(
            key: ValueKey('${widget.fieldKey}-confirm'),
            label: widget.confirmLabel,
            size: AgButtonSize.large,
            loading: widget.loading,
            onPressed: widget.busy || _code.text.length != 4 ? null : _submit,
          ),
        ),
      ],
    );
  }
}

/// The parcel left this courier: thanks, the refusal, or that it was taken
/// away.
class _Ended extends ConsumerWidget {
  const _Ended({required this.end, required this.parcel, required this.onDone});

  final ParcelEnd end;
  final CourierParcel? parcel;
  final VoidCallback onDone;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final p = parcel;
    final earned = p == null ? '' : moneyText(ref, p.earning);
    final (icon, title, message) = switch (end) {
      ParcelEnd.delivered => (
        AgIcons.checkCircle,
        s.deliveredTitle,
        s.deliveredBody(earned),
      ),
      ParcelEnd.returned => (
        AgIcons.checkCircle,
        s.parcelReturnedTitle,
        s.parcelReturnedBody(earned),
      ),
      ParcelEnd.refused => (
        AgIcons.xCircle,
        s.parcelRefusedTitle,
        s.parcelRefusedBody,
      ),
      ParcelEnd.ended => (AgIcons.info, s.parcelEnded, null),
    };
    return AgEmptyState(
      key: ValueKey('parcel-${end.name}'),
      icon: icon,
      title: title,
      message: message,
      actionLabel: s.backToHome,
      onAction: onDone,
    );
  }
}
