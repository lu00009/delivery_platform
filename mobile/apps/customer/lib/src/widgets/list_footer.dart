import 'package:core/core.dart';
import 'package:flutter/material.dart';

/// Spinner while the next page loads, or "Couldn't load more · Try again".
class ListFooter extends StatelessWidget {
  const ListFooter({super.key, required this.failed, required this.onRetry});

  final bool failed;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    if (!failed) {
      return const Padding(
        padding: EdgeInsets.all(AdamaGoSpace.s16),
        child: AgLoadingState(),
      );
    }
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s8),
      child: Row(
        children: [
          Expanded(child: Text(l.listLoadMoreFailed)),
          TextButton(onPressed: onRetry, child: Text(l.commonRetry)),
        ],
      ),
    );
  }
}
