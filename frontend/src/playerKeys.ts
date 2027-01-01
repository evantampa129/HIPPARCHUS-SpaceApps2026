// HIPPARCHUS: keyboard shortcuts of the image player: Space play/pause, Left and Right step, L loop. Pure helpers, no runtime imports
// (tests/playerKeys.test.mjs transpiles this file alone). The shortcuts never fire while a person is typing, or when the key already has a job on the focused control.
// The four actions a key can have, and the parts of a key event this module reads.
export type PlayerKey = "toggle" | "back" | "forward" | "loop";

export interface KeyEventLike {
  key: string; ctrlKey?: boolean; metaKey?: boolean; altKey?: boolean; shiftKey?: boolean; defaultPrevented?: boolean; repeat?: boolean;
  target?: { tagName?: string; isContentEditable?: boolean; getAttribute?: (name: string) => string | null } | null;
}

// Hint line shown beside the player.
export const PLAYER_KEYS_HINT = "Keyboard: Space play or pause, ◀ ▶ step, L loop.";

// Fields where typing must never trigger a shortcut, and roles whose arrow keys and Space belong to the control itself.
const TYPING = new Set(["INPUT", "TEXTAREA", "SELECT"]);
const OWN_ARROWS = new Set(["slider", "tab", "option", "menuitem", "radio", "spinbutton", "listbox", "tablist", "grid", "combobox"]);

/** Which player action a key press is, or null when it is not one, or when it must be left to the page or to the control in focus. */
export function playerKey(e: KeyEventLike): PlayerKey | null {
  if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return null;
  const t = e.target ?? null, tag = (t?.tagName ?? "").toUpperCase(), role = t?.getAttribute?.("role") ?? "";
  if (t?.isContentEditable || TYPING.has(tag) || role === "textbox") return null;   // typing in a form field: never
  switch (e.key) {
    case " ": case "Spacebar":
      // a focused button or link is operated by Space itself, so the shortcut would press it twice
      return tag === "BUTTON" || tag === "A" || tag === "SUMMARY" || role === "button" || role === "link" || OWN_ARROWS.has(role) ? null : "toggle";
    case "ArrowLeft": return OWN_ARROWS.has(role) ? null : "back";
    case "ArrowRight": return OWN_ARROWS.has(role) ? null : "forward";
    case "l": case "L": return "loop";
    default: return null;
  }
}
