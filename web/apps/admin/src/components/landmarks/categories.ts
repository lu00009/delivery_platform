import type { Schemas } from "@adamago/api-client";

export type LandmarkCategory = Schemas["LandmarkCategory"];

export const LANDMARK_CATEGORIES: LandmarkCategory[] = [
  "university",
  "school",
  "hospital",
  "bus_station",
  "train_station",
  "hotel",
  "market",
  "government_office",
  "bank",
  "place_of_worship",
  "area",
  "other",
];
