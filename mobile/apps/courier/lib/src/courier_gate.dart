import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'home/home_screen.dart';
import 'onboarding/application_screen.dart';
import 'onboarding/registration_screen.dart';
import 'onboarding/status_screens.dart';
import 'providers.dart';

/// `/`: the screen for where the courier is.
///
/// - not a courier account → [WrongAccountScreen];
/// - no profile → [RegistrationScreen];
/// - draft → [ApplicationScreen] (documents, submit);
/// - submitted → [PendingApprovalScreen];
/// - rejected → [RejectedScreen] with the reason;
/// - suspended → [SuspendedScreen];
/// - approved → [HomeScreen].
class CourierGate extends ConsumerWidget {
  const CourierGate({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(sessionProvider);
    if (session is SignedIn && session.user.role != UserRole.courier) {
      return const WrongAccountScreen();
    }
    final profile = ref.watch(courierProfileProvider);
    // A reload keeps the current screen; only the first load shows a spinner.
    if (profile.hasValue) {
      return _forProfile(profile.requireValue);
    }
    return Scaffold(
      body: SafeArea(
        child: AsyncValueView<CourierProfile?>(
          value: profile,
          onRetry: () => ref.invalidate(courierProfileProvider),
          data: (_) => const SizedBox.shrink(),
        ),
      ),
    );
  }

  static Widget _forProfile(CourierProfile? p) => switch (p?.status) {
    null => const RegistrationScreen(),
    CourierStatus.draft => const ApplicationScreen(),
    CourierStatus.submitted => const PendingApprovalScreen(),
    CourierStatus.rejected => RejectedScreen(reason: p!.rejectionReason),
    CourierStatus.suspended => const SuspendedScreen(),
    CourierStatus.approved => HomeScreen(profile: p!),
    CourierStatus.unknown => const PendingApprovalScreen(),
  };
}
