import 'package:flutter/material.dart';

import '../l10n/localization.dart';
import '../theme/adamago_tokens.dart';

/// Skeleton block with a soft shimmer. Static when Reduce Motion is on.
class AgSkeleton extends StatefulWidget {
  const AgSkeleton({super.key, this.width, this.height, this.radius = 8});

  final double? width;
  final double? height;
  final double radius;

  @override
  State<AgSkeleton> createState() => _AgSkeletonState();
}

class _AgSkeletonState extends State<AgSkeleton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (reduceMotion) {
      _controller.stop();
    } else if (!_controller.isAnimating) {
      _controller.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return Semantics(
      label: context.l10n.commonLoading,
      child: AnimatedBuilder(
        animation: _controller,
        builder: (context, _) => Container(
          width: widget.width,
          height: widget.height,
          decoration: BoxDecoration(
            color: Color.lerp(c.surface2, c.border, _controller.value * 0.5),
            borderRadius: BorderRadius.circular(widget.radius),
          ),
        ),
      ),
    );
  }
}
