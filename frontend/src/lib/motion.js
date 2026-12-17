// Shared motion vocabulary. Mirrors the CSS tokens in index.css
// (--ease-out, --dur-*). Every animated component pulls from here.

export const EASE_OUT = [0.16, 1, 0.3, 1];

// Snappy, lightly damped: used for anything that enters or changes size.
export const SPRING = { type: "spring", stiffness: 420, damping: 36, mass: 0.9 };

export const FADE = { duration: 0.2, ease: EASE_OUT };

// A new message arrives: it fades in where it will stay. State, not a reveal: no rise, no scale.
export const arrive = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: FADE },
  exit: { opacity: 0, transition: FADE },
};

// Disclosure/expandable height animation.
export const collapse = {
  expanded: { height: "auto", opacity: 1 },
  collapsed: { height: 0, opacity: 0 },
};
