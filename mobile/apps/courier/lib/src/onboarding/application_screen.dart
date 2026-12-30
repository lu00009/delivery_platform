import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../payout_account/payout_account_screen.dart';
import '../providers.dart';
import '../widgets/labels.dart';
import 'document_upload.dart';
import 'image_pipeline.dart';

/// The application while draft or rejected: details, the payout account,
/// one tile per required document, and "Submit for approval". The gate shows it
/// for a draft; it is pushed at `/application` from the rejected screen. A
/// courier sent back to draft sees the reason at the top.
class ApplicationScreen extends ConsumerStatefulWidget {
  const ApplicationScreen({super.key});

  @override
  ConsumerState<ApplicationScreen> createState() => _ApplicationScreenState();
}

class _ApplicationScreenState extends ConsumerState<ApplicationScreen> {
  bool _submitting = false;
  AppFailure? _failure;

  @override
  void initState() {
    super.initState();
    unawaited(_recoverLostPhoto());
  }

  /// Android may kill the app while the camera is open; the photo is kept and
  /// uploaded now.
  Future<void> _recoverLostPhoto() async {
    final lost = await recoverLostPhoto(
      ref.read(photoPickerProvider),
      ref.read(sharedPreferencesProvider),
    );
    if (lost != null && mounted) {
      final (type, photo) = lost;
      await ref.read(documentUploadProvider(type).notifier).uploadPhoto(photo);
    }
  }

  Future<void> _submit() async {
    setState(() {
      _submitting = true;
      _failure = null;
    });
    try {
      final profile = await ref.read(courierApiProvider).submit();
      ref.read(courierProfileProvider.notifier).set(profile);
      if (mounted && context.canPop()) {
        context.pop();
      }
    } on AppFailure catch (f) {
      if (!mounted) {
        return;
      }
      if (f is ServerFailure && f.code == 'PHONE_REQUIRED') {
        openAddPhone(context);
      } else {
        setState(() => _failure = f);
      }
      if (f is ServerFailure && f.code == 'COURIER_DOCUMENTS_REQUIRED') {
        await ref.read(courierProfileProvider.notifier).refresh();
      }
    } finally {
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final profile = ref.watch(courierProfileProvider).value;
    if (profile == null) {
      return const Scaffold(body: AgLoadingState());
    }
    final required = profile.requiredDocuments
        .where((t) => t != CourierDocumentType.unknown)
        .toList();
    final uploaded = profile.uploadedTypes;
    final busy = required.any(
      (t) => ref.watch(documentUploadProvider(t).select((s) => s.busy)),
    );
    final account = ref.watch(payoutAccountProvider);
    final complete = required.every(uploaded.contains) && account.value != null;
    final failure = _failure;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.courierApplicationTitle),
        actions: [
          if (!context.canPop())
            IconButton(
              tooltip: l.commonSignOut,
              icon: const Icon(AgIcons.signOut),
              onPressed: () => ref.read(sessionProvider.notifier).signOut(),
            ),
        ],
      ),
      body: ConnectivityBanner(
        child: RefreshIndicator(
          onRefresh: ref.read(courierProfileProvider.notifier).refresh,
          child: ListView(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            children: [
              if (profile.rejectionReason?.trim() case final reason?
                  when reason.isNotEmpty) ...[
                AgBanner(
                  message: l.courierRejectedReason(reason),
                  tone: StatusTone.warning,
                ),
                const SizedBox(height: AdamaGoSpace.s12),
              ],
              _DetailsCard(profile: profile),
              const SizedBox(height: AdamaGoSpace.s12),
              _PayoutAccountCard(account: account),
              const SizedBox(height: AdamaGoSpace.s24),
              Text(l.courierDocuments, style: AdamaGoText.heading2),
              const SizedBox(height: AdamaGoSpace.s4),
              Text(l.courierDocumentsHint),
              const SizedBox(height: AdamaGoSpace.s12),
              for (final type in required) ...[
                DocumentTile(type: type, uploaded: uploaded.contains(type)),
                const SizedBox(height: AdamaGoSpace.s12),
              ],
              if (failure != null) ...[
                AgBanner(message: failure.message(l), tone: StatusTone.error),
                const SizedBox(height: AdamaGoSpace.s12),
              ],
              if (!complete) ...[
                Text(
                  l.courierSubmitMissing,
                  style: AdamaGoText.bodySmall,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: AdamaGoSpace.s8),
              ],
              AgButton(
                label: l.courierSubmit,
                size: AgButtonSize.large,
                loading: _submitting,
                onPressed: complete && !busy && !_submitting ? _submit : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _DetailsCard extends StatelessWidget {
  const _DetailsCard({required this.profile});

  final CourierProfile profile;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final lines = [
      vehicleLabel(l, profile.vehicleType),
      if (profile.nationalIdNumber case final id?)
        '${l.courierNationalId}: $id',
      if (profile.plateNumber case final plate?) '${l.courierPlate}: $plate',
      if (profile.insurancePolicyNumber case final policy?)
        '${l.courierInsurancePolicy}: $policy',
      if (profile.insuranceExpiresOn case final until?)
        '${l.courierInsuranceExpiry}: '
            '${MaterialLocalizations.of(context).formatMediumDate(until)}',
    ];
    return AgCard(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(vehicleIcon(profile.vehicleType), color: c.text),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(profile.fullName, style: AdamaGoText.title),
                for (final line in lines)
                  Text(line, style: TextStyle(color: c.textSecondary)),
              ],
            ),
          ),
          TextButton(
            onPressed: () =>
                unawaited(context.push<void>('/register', extra: profile)),
            child: Text(l.courierEditDetails),
          ),
        ],
      ),
    );
  }
}

/// One document: uploaded or not, camera / gallery, progress and retry.
class DocumentTile extends ConsumerWidget {
  const DocumentTile({super.key, required this.type, required this.uploaded});

  final CourierDocumentType type;
  final bool uploaded;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final s = ref.watch(documentUploadProvider(type));
    final controller = ref.read(documentUploadProvider(type).notifier);
    final done = uploaded || s.phase == UploadPhase.done;
    return AgCard(
      highlighted: done,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(documentIcon(type), color: c.text),
              const SizedBox(width: AdamaGoSpace.s12),
              Expanded(
                child: Text(documentLabel(l, type), style: AdamaGoText.title),
              ),
              AgStatusPill(
                label: done ? l.courierDocUploaded : l.courierDocMissing,
                icon: done ? AgIcons.checkCircle : AgIcons.uploadSimple,
                tone: done ? StatusTone.success : StatusTone.neutral,
              ),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s12),
          if (s.busy)
            _Progress(state: s)
          else ...[
            if (s.phase == UploadPhase.failed) ...[
              Text(_errorText(l, s.error), style: TextStyle(color: c.error)),
              const SizedBox(height: AdamaGoSpace.s8),
              if (s.canRetry) ...[
                AgButton(
                  label: l.commonRetry,
                  icon: AgIcons.arrowClockwise,
                  expand: true,
                  onPressed: () => unawaited(controller.retry()),
                ),
                const SizedBox(height: AdamaGoSpace.s8),
              ],
            ],
            Row(
              children: [
                Expanded(
                  child: AgButton(
                    label: l.courierTakePhoto,
                    icon: AgIcons.camera,
                    variant: AgButtonVariant.secondary,
                    expand: true,
                    onPressed: () =>
                        unawaited(controller.pickAndUpload(PhotoSource.camera)),
                  ),
                ),
                const SizedBox(width: AdamaGoSpace.s8),
                Expanded(
                  child: AgButton(
                    label: l.courierChooseFromGallery,
                    icon: AgIcons.image,
                    variant: AgButtonVariant.secondary,
                    expand: true,
                    onPressed: () => unawaited(
                      controller.pickAndUpload(PhotoSource.gallery),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  static String _errorText(CoreLocalizations l, UploadError? e) => switch (e) {
    UploadRequestError(:final failure) => failure.message(l),
    UploadPhotoError(tooLarge: true) => l.courierPhotoTooLarge,
    UploadPhotoError() || null => l.courierPhotoUnreadable,
  };
}

class _Progress extends StatelessWidget {
  const _Progress({required this.state});

  final DocumentUploadState state;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final uploading = state.phase == UploadPhase.uploading;
    final label = switch (state.phase) {
      UploadPhase.compressing => l.courierCompressing,
      UploadPhase.uploading => l.courierUploading(
        (state.progress * 100).round(),
      ),
      _ => l.courierAttaching,
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        LinearProgressIndicator(
          value: uploading ? state.progress : null,
          semanticsLabel: label,
        ),
        const SizedBox(height: AdamaGoSpace.s8),
        Text(label, style: AdamaGoText.bodySmall),
      ],
    );
  }
}

/// The payout account: its summary and Change, or Add while missing.
class _PayoutAccountCard extends ConsumerWidget {
  const _PayoutAccountCard({required this.account});

  final AsyncValue<PayoutAccount?> account;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final c = AdamaGoColors.of(context);
    final a = account.value;
    return AgCard(
      child: Row(
        children: [
          Icon(AgIcons.wallet, color: a == null ? c.error : c.text),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(s.payoutAccountTitle, style: AdamaGoText.title),
                if (account.isLoading && a == null)
                  const LinearProgressIndicator()
                else
                  Text(
                    a == null
                        ? s.payoutAccountMissing
                        : payoutAccountSummary(s, a),
                    style: TextStyle(
                      color: a == null ? c.error : c.textSecondary,
                    ),
                  ),
              ],
            ),
          ),
          TextButton(
            onPressed: () => unawaited(context.push<void>(payoutAccountPath)),
            child: Text(a == null ? s.payoutAccountAdd : s.payoutAccountChange),
          ),
        ],
      ),
    );
  }
}
