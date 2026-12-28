// GENERATED FILE. DO NOT EDIT.
// Source: design/icons/*.webp
// Regenerate: python3 design/tokens/scripts/build_tokens.py (or: make tokens)

/// <reference types="next/image-types/global" />

import babyCare from "./item-icons/baby-care.webp";
import bakeryBread from "./item-icons/bakery-bread.webp";
import boxLarge from "./item-icons/box-large.webp";
import boxMedium from "./item-icons/box-medium.webp";
import boxSmall from "./item-icons/box-small.webp";
import breakfast from "./item-icons/breakfast.webp";
import burger from "./item-icons/burger.webp";
import butcherMeat from "./item-icons/butcher-meat.webp";
import cakeDessert from "./item-icons/cake-dessert.webp";
import chicken from "./item-icons/chicken.webp";
import cleaning from "./item-icons/cleaning.webp";
import coffee from "./item-icons/coffee.webp";
import dairy from "./item-icons/dairy.webp";
import eggs from "./item-icons/eggs.webp";
import envelope from "./item-icons/envelope.webp";
import fastingFood from "./item-icons/fasting-food.webp";
import firstAid from "./item-icons/first-aid.webp";
import fish from "./item-icons/fish.webp";
import foodDefault from "./item-icons/food-default.webp";
import fruits from "./item-icons/fruits.webp";
import grainsTeff from "./item-icons/grains-teff.webp";
import groceryDefault from "./item-icons/grocery-default.webp";
import hygiene from "./item-icons/hygiene.webp";
import iceCream from "./item-icons/ice-cream.webp";
import injeraCombo from "./item-icons/injera-combo.webp";
import itemDefault from "./item-icons/item-default.webp";
import juice from "./item-icons/juice.webp";
import kitfo from "./item-icons/kitfo.webp";
import medicineOtc from "./item-icons/medicine-otc.webp";
import oilSpices from "./item-icons/oil-spices.webp";
import pasta from "./item-icons/pasta.webp";
import personalCare from "./item-icons/personal-care.webp";
import pharmacyDefault from "./item-icons/pharmacy-default.webp";
import pizza from "./item-icons/pizza.webp";
import salad from "./item-icons/salad.webp";
import sandwich from "./item-icons/sandwich.webp";
import shiroStew from "./item-icons/shiro-stew.webp";
import snacks from "./item-icons/snacks.webp";
import softDrink from "./item-icons/soft-drink.webp";
import tibs from "./item-icons/tibs.webp";
import vegetables from "./item-icons/vegetables.webp";
import vitamins from "./item-icons/vitamins.webp";
import water from "./item-icons/water.webp";

const ICONS = {
  "baby-care": babyCare,
  "bakery-bread": bakeryBread,
  "box-large": boxLarge,
  "box-medium": boxMedium,
  "box-small": boxSmall,
  "breakfast": breakfast,
  "burger": burger,
  "butcher-meat": butcherMeat,
  "cake-dessert": cakeDessert,
  "chicken": chicken,
  "cleaning": cleaning,
  "coffee": coffee,
  "dairy": dairy,
  "eggs": eggs,
  "envelope": envelope,
  "fasting-food": fastingFood,
  "first-aid": firstAid,
  "fish": fish,
  "food-default": foodDefault,
  "fruits": fruits,
  "grains-teff": grainsTeff,
  "grocery-default": groceryDefault,
  "hygiene": hygiene,
  "ice-cream": iceCream,
  "injera-combo": injeraCombo,
  "item-default": itemDefault,
  "juice": juice,
  "kitfo": kitfo,
  "medicine-otc": medicineOtc,
  "oil-spices": oilSpices,
  "pasta": pasta,
  "personal-care": personalCare,
  "pharmacy-default": pharmacyDefault,
  "pizza": pizza,
  "salad": salad,
  "sandwich": sandwich,
  "shiro-stew": shiroStew,
  "snacks": snacks,
  "soft-drink": softDrink,
  "tibs": tibs,
  "vegetables": vegetables,
  "vitamins": vitamins,
  "water": water,
} as const;

/** The item icon catalog (`icon_key` in the API). */
export type ItemIconKey = keyof typeof ICONS;

export const ITEM_ICON_KEYS = Object.keys(ICONS) as ItemIconKey[];

/** Whether this build has a picture for an API `icon_key`. */
export function isItemIconKey(key: string): key is ItemIconKey {
  return Object.hasOwn(ICONS, key);
}

/** Next.js imports a picture as an object, Vite (the unit tests) as its URL. */
function urlOf(picture: string | { src: string }): string {
  return typeof picture === "string" ? picture : picture.src;
}

export interface ItemIconProps {
  /** An API `icon_key`. One this build does not know yet shows the shopping bags. */
  iconKey: string;
  /** Diameter of the circle in px: 64 in the category row, 40 in lists and chips. */
  size?: number;
  /** Fills the circle; make the label bold too. */
  selected?: boolean;
  /** Closed or unavailable: the whole icon at 40 % opacity. */
  disabled?: boolean;
  /** Leave out when the item's name is beside the icon. */
  label?: string;
  className?: string;
}

/** An item icon, a realistic picture in a circle. Only the circle follows the theme. */
export function ItemIcon({
  iconKey,
  size = 40,
  selected = false,
  disabled = false,
  label,
  className,
}: ItemIconProps) {
  const key = isItemIconKey(iconKey) ? iconKey : "item-default";
  return (
    <span
      // The class only carries the color fade (packages/ui styles.css).
      className={className ? `ag-item-icon ${className}` : "ag-item-icon"}
      style={{
        display: "inline-flex",
        flexShrink: 0,
        alignItems: "center",
        justifyContent: "center",
        width: size,
        height: size,
        borderRadius: "50%",
        backgroundColor: selected ? "var(--ag-color-icon-selected-bg)" : "var(--ag-color-surface-2)",
        opacity: disabled ? 0.4 : undefined,
      }}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      {/* Lazy also keeps React from preloading every icon on the page. */}
      <img src={urlOf(ICONS[key])} alt="" width={size * 0.75} height={size * 0.75} loading="lazy" decoding="async" />
    </span>
  );
}
