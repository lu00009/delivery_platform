import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'permissions.dart';

/// `/permissions`: asks, one step at a time and each with an explanation,
/// for precise location (required), then background location, then
/// notifications (both can be skipped with "Not now"). Pops `true` once the
/// courier can go online, `false` if they leave.
class PermissionScreen extends ConsumerStatefulWidget {
  const PermissionScreen({super.key});

  @override
  ConsumerState<PermissionScreen> createState() => _PermissionScreenState();
}

class _PermissionScreenState extends ConsumerState<PermissionScreen> {
  PermissionStep? _step;
  PermissionAnswer? _answer;
  bool _working = true;
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    // Back from the system settings: look again.
    _lifecycle = AppLifecycleListener(onResume: () => unawaited(_next()));
    unawaited(_next());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }

  PermissionGateway get _gateway => ref.read(permissionGatewayProvider);

  Future<void> _next() async {
    final step = await nextPermissionStep(
      _gateway,
      ref.read(skippedPermissionsProvider),
    );
    if (!mounted) {
      return;
    }
    if (step == null) {
      context.pop(true);
      return;
    }
    final answer = await _gateway.check(step);
    if (mounted) {
      setState(() {
        _step = step;
        _answer = answer;
        _working = false;
      });
    }
  }

  Future<void> _allow() async {
    final step = _step;
    final answer = _answer;
    if (step == null) {
      return;
    }
    setState(() => _working = true);
    if (answer == PermissionAnswer.permanentlyDenied ||
        answer == PermissionAnswer.serviceDisabled) {
      await _gateway.openSettings(answer!);
      // Checked again on resume.
      if (mounted) {
        setState(() => _working = false);
      }
      return;
    }
    final result = await _gateway.request(step);
    if (!mounted) {
      return;
    }
    if (result.ok) {
      await _next();
    } else {
      setState(() {
        _answer = result;
        _working = false;
      });
    }
  }

  void _skip() {
    final step = _step;
    if (step != null) {
      ref.read(skippedPermissionsProvider.notifier).skip(step);
      unawaited(_next());
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final step = _step;
    final answer = _answer;
    if (step == null) {
      return const Scaffold(body: AgLoadingState());
    }
    final (icon, title, body) = switch (step) {
      PermissionStep.location => (
        AgIcons.mapPin,
        l.courierPermLocationTitle,
        l.courierPermLocationBody,
      ),
      PermissionStep.background => (
        AgIcons.navigationArrow,
        l.courierPermBackgroundTitle,
        l.courierPermBackgroundBody,
      ),
      PermissionStep.notification => (
        AgIcons.bell,
        l.courierPermNotificationTitle,
        l.courierPermNotificationBody,
      ),
    };
    final problem = switch (answer) {
      PermissionAnswer.permanentlyDenied => l.courierPermDenied,
      PermissionAnswer.serviceDisabled => l.courierPermServiceOff,
      _ => null,
    };
    final action = switch (answer) {
      PermissionAnswer.permanentlyDenied => l.locationOpenSettings,
      PermissionAnswer.serviceDisabled => l.courierTurnOn,
      _ => l.courierAllow,
    };
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) {
          context.pop(false);
        }
      },
      child: Scaffold(
        appBar: AppBar(title: Text(l.courierPermTitle)),
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  l.courierPermStep(
                    step.index + 1,
                    PermissionStep.values.length,
                  ),
                  style: AdamaGoText.caption.copyWith(color: c.textSecondary),
                ),
                const SizedBox(height: AdamaGoSpace.s24),
                Icon(icon, size: 64, color: c.brand),
                const SizedBox(height: AdamaGoSpace.s16),
                Text(
                  title,
                  style: AdamaGoText.heading1,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: AdamaGoSpace.s12),
                Text(body, textAlign: TextAlign.center),
                if (problem != null) ...[
                  const SizedBox(height: AdamaGoSpace.s16),
                  AgBanner(message: problem, tone: StatusTone.warning),
                ],
                const Spacer(),
                AgButton(
                  label: action,
                  size: AgButtonSize.large,
                  loading: _working,
                  onPressed: _working ? null : () => unawaited(_allow()),
                ),
                if (step != PermissionStep.location) ...[
                  const SizedBox(height: AdamaGoSpace.s8),
                  AgButton(
                    label: l.courierNotNow,
                    variant: AgButtonVariant.tertiary,
                    expand: true,
                    onPressed: _working ? null : _skip,
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
