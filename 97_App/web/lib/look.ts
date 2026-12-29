import type { AppLook } from "hadi-ui";

/** ATC's own colours for the library (hadi-ui), the same as the old pages show (app/tokens.css, and what app/kit.css sets over it on screen): all the rest of the look is Hadi's.
 *  lib/look.test.ts holds that none is left to the library and that all can be read, light and dark. */
export const look: AppLook = {
  light: {
    bg: "#f3f6f9", surface: "#ffffff", quiet: "#f6f7f9", text: "#18212d", soft: "#2f3a48", muted: "#566170", border: "#e2e5ea", track: "#e2e5ea", edge: "#818b9a", rule: "#c8ced7",
    action: "#1a8150", "on-action": "#ffffff", brand: "#1a8150", "on-brand": "#ffffff", "brand-tint": "#e4f2ea", link: "#157045", scrim: "#12182066",
    "hue-1": "#2a78d6", "hue-2": "#c2541f", "hue-3": "#4a3aa7", "hue-4": "#008c9e", "hue-5": "#b84d78",
    success: "#136041", "success-tint": "#dcefe4", "success-fill": "#1a8150", info: "#1d5aa8", "info-tint": "#e4eefb", "info-fill": "#2a78d6",
    warning: "#7f6000", "warning-tint": "#fff2cc", "warning-fill": "#c98500", danger: "#9c2006", "danger-tint": "#fbd9d3", "danger-fill": "#d0343a",
    unknown: "#4a3aa7", "unknown-tint": "#e8e5fb", "unknown-fill": "#7a6fd0",
  },
  dark: {
    bg: "#10151d", surface: "#19212c", quiet: "#202a36", text: "#edf3fa", soft: "#cfd6de", muted: "#a7b6c7", border: "#2e3b4b", track: "#2e3b4b", edge: "#6b7584", rule: "#445467",
    action: "#4cbf86", "on-action": "#0b1f15", brand: "#4cbf86", "on-brand": "#0b1f15", "brand-tint": "#1d3628", link: "#6fd19f", scrim: "#000000a6",
    "hue-1": "#3987e5", "hue-2": "#d95926", "hue-3": "#9085e9", "hue-4": "#26a6b3", "hue-5": "#d55181",
    success: "#6fd19f", "success-tint": "#1a3627", "success-fill": "#1f9660", info: "#86b8f2", "info-tint": "#1c3149", "info-fill": "#3987e5",
    warning: "#e3c25d", "warning-tint": "#3a3218", "warning-fill": "#c98500", danger: "#f08c78", "danger-tint": "#42231e", "danger-fill": "#d65050",
    unknown: "#b4adf5", "unknown-tint": "#2a2748", "unknown-fill": "#8d7cbc",
  },
  signs: { warm: "#c98a52", steel: "#8b97a6" },
  assistant: [],
};
