# Balatro Coach UI theme

A fan tool that feels at home next to the game and uses none of its art. Tokens are at the top of `frontend/src/index.css`.

- **The first screen is a hand you can play.** Eight cards, three jokers, one hand left, 600 to
  beat. The best flush falls short at 584; the pair of kings wins with 720, but only with Jolly
  Joker left of The Duo (the other order scores 480). `src/lib/scoring.js` holds the rules. If you
  change the hand or the jokers, score every play again and check that one line still wins.
- **Backdrop:** marbled paint in hard pixels (`Swirl.jsx`, WebGL at a fifth of the screen size,
  about 20 frames a second). It turns gold on a win and red on a loss, holds still under reduced
  motion, and falls back to a CSS gradient.
- **Cards:** two sprite sheets of 34 by 50 pixel cards in `src/assets/cards/`, about 22 KB
  together, from openly licensed art (`CREDITS.md` there has the sources; keep the credit on the
  landing page). All 150 jokers have their own picture, looked up by name in `src/lib/jokers.js`; an
  unknown name gets a plain jester. Show cards at multiples of 34px wide so the pixels stay square.
- **Few boxes.** The puzzle, the run strip and the headings sit on the paint. Only text you read at
  length gets a dark plate. You speak on an ivory card.
- **The verdict comes first.** A reply that opens with a short bold sentence shows it as a headline.
- **Type:** the m6x11plus pixel face (by Daniel Linssen, free to use with credit) for headings,
  labels, numbers and buttons, kept on multiples of 11px (16 is the one exception). Long text uses
  Host Grotesk.
- **Colour means what it means in a run:** chips blue, mult red, money gold, ante orange.
- **Buttons:** solid fills with a ledge they press into. Blue plays, orange adds screenshots, red
  starts over, slate for the rest.
