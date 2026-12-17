# Balatro Coach UI theme

The app uses the Hallmark "Console" theme (graphite colourway). The tokens and the stamp
comment are at the top of `frontend/src/index.css`.

- Ground: graphite in three steps (`--paper`, `--paper-2`, `--paper-3`), 1px hairline rules,
  10px panel radius and 6px on controls. No shadows, gradients or glow.
- Type: Host Grotesk 400/500 for everything a person reads; Atkinson Hyperlegible Mono
  (`.measured`) only for values read from the game: ante, money, hands, discards,
  chips x mult, levels, confidence.
- Two meanings, never swapped: amber (`--accent`) is the person (your messages, the one
  primary button, a hand level you set); cool blue (`--cool`) is a reading from the screenshot.
  `--ok` and `--bad` are for status only (a failed send, a low-confidence read).
- Motion is state only: a new message fades in; nothing lifts, scales or reveals.
