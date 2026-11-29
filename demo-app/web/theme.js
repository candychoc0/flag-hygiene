// Front-end part of the demo shop.
import flagsmith from "flagsmith";

export function applyTheme() {
  if (flagsmith.hasFeature("dark_mode")) {
    document.body.classList.add("dark");
  }
}
// Note: "legacy_banner" exists in Flagsmith but no code uses it any more.
flagsmith.hasFeature("promo_banner");
