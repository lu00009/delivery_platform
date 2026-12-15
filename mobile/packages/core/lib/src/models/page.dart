import 'package:freezed_annotation/freezed_annotation.dart';

import 'address.dart';
import 'merchant.dart';
import 'order.dart';

part 'page.freezed.dart';
part 'page.g.dart';

/// `Page[T]`: a page-numbered list (`?page=&page_size=`).
@Freezed(genericArgumentFactories: true)
abstract class Paged<T> with _$Paged<T> {
  const factory Paged({
    required List<T> items,
    required int page,
    required int pageSize,
    required bool hasNext,
  }) = _Paged<T>;

  factory Paged.fromJson(
    Map<String, Object?> json,
    T Function(Object? json) fromJsonT,
  ) => _$PagedFromJson(json, fromJsonT);
}

Map<String, Object?> _map(Object? json) => json! as Map<String, Object?>;

/// Order history: `GET /orders`.
typedef OrderHistoryPage = Paged<OrderSummary>;

OrderHistoryPage orderHistoryFromJson(Map<String, Object?> json) =>
    Paged.fromJson(json, (j) => OrderSummary.fromJson(_map(j)));

/// Browse: `GET /merchants`.
Paged<MerchantCard> merchantPageFromJson(Map<String, Object?> json) =>
    Paged.fromJson(json, (j) => MerchantCard.fromJson(_map(j)));

/// `AddressListOut`: `GET /me/addresses` (default first).
List<Address> addressListFromJson(Map<String, Object?> json) =>
    (json['items']! as List<Object?>)
        .map((j) => Address.fromJson(_map(j)))
        .toList();
