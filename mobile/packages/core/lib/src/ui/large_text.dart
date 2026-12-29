import 'package:flutter/widgets.dart';

/// Whether the phone's text size is so large that things side by side should
/// go one under the other.
bool hasLargeText(BuildContext context) =>
    MediaQuery.textScalerOf(context).scale(16) > 16 * 1.2;
