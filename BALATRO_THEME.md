# Balatro Coach UI theme

A fan tool that should feel at home next to the game, drawn entirely in CSS (no game art).
Tokens are at the top of `frontend/src/index.css`.

- **Background:** a slow red and blue paint swirl (`body::before`) with faint scanlines and a
  vignette (`body::after`). It stops under reduced motion.
- **Panels:** slate (`--paper-2`), a lighter 2px rim and a hard shadow straight down, no blur.
  Insets (`--paper-3`) hold stats, jokers and replies.
- **Type:** the m6x11plus pixel face (by Daniel Linssen, free to use with credit) for headings,
  labels, numbers and buttons, kept on its size grid (16, 22, 33px). Long advice and the
  composer use Host Grotesk so they stay easy to read.
- **Colour means what it means in a run:** chips blue (`--chips`), mult red (`--mult`), money
  gold (`--money`), ante orange (`--orange`). A hand's score is a blue box and a red box.
- **Buttons:** solid fills with a ledge they press into. Blue plays (Send, Add screenshots),
  orange helps (Screenshots), red stops (Stop, New chat), slate for the rest.
