import type { Schemas } from "@adamago/api-client";

import type { ItemIconKey } from "../components/item-icon";

/** The picture of each store type, the same as in the customer app. Stores never choose or upload one. */
export const storeIconKeys: Record<Schemas["MerchantCategory"], ItemIconKey> = {
  food: "injera-combo",
  grocery_shop: "grocery-default",
  pharmacy: "pharmacy-default",
};
