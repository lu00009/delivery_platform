import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'place_providers.dart';

/// A search field above a map ([child]). Results (or recent searches while
/// nothing is typed) are listed over the map; choosing one closes the list
/// and calls [onSelected]. Places outside the delivery area are greyed and
/// cannot be chosen.
class PlaceSearch extends ConsumerStatefulWidget {
  const PlaceSearch({
    super.key,
    required this.near,
    required this.onSelected,
    required this.child,
  });

  /// The point results are ranked around, read at each search.
  final GeoPoint Function() near;
  final ValueChanged<Place> onSelected;
  final Widget child;

  /// Waits this long after the last keystroke before searching.
  static const debounce = Duration(milliseconds: 300);

  @override
  ConsumerState<PlaceSearch> createState() => _PlaceSearchState();
}

class _PlaceSearchState extends ConsumerState<PlaceSearch> {
  final _text = TextEditingController();
  Timer? _timer;
  bool _open = false;

  /// What is searched; trails the text by [PlaceSearch.debounce].
  PlaceQuery? _query;

  /// The list shown while the next search runs, so it does not flicker.
  PlaceSearchResult? _last;

  @override
  void dispose() {
    _timer?.cancel();
    _text.dispose();
    super.dispose();
  }

  void _changed(String value) {
    _timer?.cancel();
    final text = value.trim();
    setState(() {
      _open = true;
      if (text.length < minPlaceSearchLength) {
        _query = null;
        _last = null;
      }
    });
    if (text.length >= minPlaceSearchLength) {
      _timer = Timer(PlaceSearch.debounce, () {
        if (mounted) {
          final near = widget.near();
          setState(
            () => _query = (
              text: text,
              // About 1 km: a small move of the pin is the same search.
              near: GeoPoint(_rounded(near.latitude), _rounded(near.longitude)),
            ),
          );
        }
      });
    }
  }

  static double _rounded(double degrees) => (degrees * 100).round() / 100;

  void _close() {
    FocusManager.instance.primaryFocus?.unfocus();
    setState(() => _open = false);
  }

  void _clear() {
    _text.clear();
    _changed('');
  }

  void _select(Place place) {
    _timer?.cancel();
    ref.read(recentPlacesProvider.notifier).add(place);
    _text.text = place.name;
    _close();
    widget.onSelected(place);
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final results = _open ? _results(context) : null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(
            AdamaGoSpace.s16,
            AdamaGoSpace.s8,
            AdamaGoSpace.s16,
            AdamaGoSpace.s12,
          ),
          // Opens the recent searches when the field gets the focus.
          child: Focus(
            canRequestFocus: false,
            skipTraversal: true,
            onFocusChange: (focused) {
              if (focused) {
                setState(() => _open = true);
              }
            },
            child: ListenableBuilder(
              listenable: _text,
              builder: (context, _) => AgTextField(
                key: const ValueKey('place-search'),
                label: l.placeSearchLabel,
                hint: l.placeSearchHint,
                controller: _text,
                prefixIcon: AgIcons.magnifyingGlass,
                suffix: _text.text.isEmpty
                    ? null
                    : IconButton(
                        tooltip: l.placeSearchClear,
                        onPressed: _clear,
                        icon: const Icon(AgIcons.x),
                      ),
                textInputAction: TextInputAction.search,
                inputFormatters: [
                  LengthLimitingTextInputFormatter(maxPlaceSearchLength),
                ],
                onChanged: _changed,
              ),
            ),
          ),
        ),
        Expanded(
          child: Stack(
            fit: StackFit.expand,
            children: [
              widget.child,
              if (results != null) ...[
                // A tap beside the list closes it instead of moving the map.
                GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: _close,
                ),
                Align(
                  alignment: Alignment.topCenter,
                  child: Material(
                    color: c.surface,
                    elevation: 2,
                    child: results,
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }

  /// The list over the map; null when there is nothing to say.
  Widget? _results(BuildContext context) {
    final l = context.l10n;
    if (_text.text.trim().length < minPlaceSearchLength) {
      final recent = ref.watch(recentPlacesProvider);
      return recent.isEmpty
          ? null
          : _PlaceList(
              title: l.placeSearchRecent,
              places: recent,
              onSelected: _select,
            );
    }
    final query = _query;
    final result = query == null
        ? const AsyncLoading<PlaceSearchResult>()
        : ref.watch(placeSearchProvider(query));
    if (result.hasError && !result.isLoading) {
      return SingleChildScrollView(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        child: AgBanner(
          tone: StatusTone.error,
          message: AppFailure.from(result.error!).message(l),
          actionLabel: l.commonRetry,
          onAction: () => ref.invalidate(placeSearchProvider(query!)),
        ),
      );
    }
    final found = _last = result.value ?? _last;
    if (found == null) {
      return Semantics(
        label: l.placeSearchSearching,
        child: const SingleChildScrollView(
          padding: EdgeInsets.all(AdamaGoSpace.s16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              AgSkeleton(height: 40),
              SizedBox(height: AdamaGoSpace.s8),
              AgSkeleton(height: 40),
            ],
          ),
        ),
      );
    }
    if (found.items.isEmpty) {
      return SingleChildScrollView(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        child: Text(l.placeSearchEmpty),
      );
    }
    return _PlaceList(
      places: found.items,
      attribution: found.attribution,
      onSelected: _select,
    );
  }
}

class _PlaceList extends StatelessWidget {
  const _PlaceList({
    required this.places,
    required this.onSelected,
    this.title,
    this.attribution,
  });

  final String? title;
  final List<Place> places;
  final String? attribution;
  final ValueChanged<Place> onSelected;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final caption = Theme.of(context).textTheme.bodySmall!
        .copyWith(color: c.textSecondary);
    const padding = EdgeInsets.fromLTRB(
      AdamaGoSpace.s16,
      AdamaGoSpace.s12,
      AdamaGoSpace.s16,
      AdamaGoSpace.s4,
    );
    return ListView(
      shrinkWrap: true,
      padding: EdgeInsets.zero,
      children: [
        if (title case final title?)
          Padding(
            padding: padding,
            child: Text(title, style: caption),
          ),
        for (final place in places)
          ListTile(
            enabled: place.inZone,
            leading: Icon(placeIcon(place)),
            title: Text(
              place.name,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            subtitle: switch ([
              if (!place.inZone) l.placeOutside,
              ?place.area,
            ]) {
              [] => null,
              final parts => Text(
                parts.join(' · '),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
            },
            onTap: () => onSelected(place),
          ),
        if (attribution case final attribution?)
          Padding(
            padding: padding,
            child: Text(attribution, style: caption),
          ),
      ],
    );
  }
}
