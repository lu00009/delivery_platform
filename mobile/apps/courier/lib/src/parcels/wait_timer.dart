import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/part2_common.dart';
import '../providers.dart';

/// `m:ss` (or `h:mm:ss`) of [d].
String waitText(Duration d) {
  final h = d.inHours;
  final m = d.inMinutes.remainder(60).toString();
  final s = d.inSeconds.remainder(60).toString().padLeft(2, '0');
  return h > 0 ? '$h:${m.padLeft(2, '0')}:$s' : '$m:$s';
}

/// How long the courier has waited since [start] (the app clock), and how
/// much of the [freeWaitMin] free wait is left. Past it, the extra minutes
/// are recorded for support (not charged). Redraws every second.
class WaitTimer extends ConsumerStatefulWidget {
  const WaitTimer({super.key, required this.start, required this.freeWaitMin});

  final DateTime start;
  final int freeWaitMin;

  @override
  ConsumerState<WaitTimer> createState() => _WaitTimerState();
}

class _WaitTimerState extends ConsumerState<WaitTimer> {
  Timer? _tick;

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) {
        setState(() {});
      }
    });
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final now = ref.read(clockProvider)();
    final waited = now.difference(widget.start);
    final elapsed = waited.isNegative ? Duration.zero : waited;
    final free = Duration(minutes: widget.freeWaitMin);
    final over = widget.freeWaitMin > 0 && elapsed > free;
    final String detail;
    if (widget.freeWaitMin <= 0) {
      detail = s.parcelWaitNoFree;
    } else if (over) {
      detail = s.parcelWaitOver((elapsed - free).inMinutes);
    } else {
      detail = s.parcelWaitFreeLeft(waitText(free - elapsed));
    }
    return AgBanner(
      key: const ValueKey('wait-timer'),
      message: '${s.parcelWaiting(waitText(elapsed))}\n$detail',
      tone: over ? StatusTone.warning : StatusTone.info,
    );
  }
}
