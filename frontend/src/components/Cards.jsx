import { JOKER_COLUMNS, JOKER_ROWS, jokerCell } from "@/lib/jokers";
import { cn } from "@/lib/utils";

// Both sets are sprite sheets of 34 by 50 pixel cards (see src/assets/cards/CREDITS.md). CSS picks
// the cell from --col and --row, so a card costs one element and no request of its own.

const DECK_ROWS = { heart: 0, diamond: 1, spade: 2, club: 3 };
const DECK_COLUMNS = ["A", "K", "Q", "J", "2", "3", "4", "5", "6", "7", "8", "9", "10"];

const SUIT_NAMES = { heart: "hearts", diamond: "diamonds", spade: "spades", club: "clubs" };
const RANK_NAMES = { A: "Ace", K: "King", Q: "Queen", J: "Jack" };
export const cardName = (card) => `${RANK_NAMES[card.rank] ?? card.rank} of ${SUIT_NAMES[card.suit]}`;

export function PlayingCard({ card, className }) {
  const style = { "--col": DECK_COLUMNS.indexOf(String(card.rank)), "--row": DECK_ROWS[card.suit] };
  return <span className={cn("card-art play-card", className)} style={style} aria-hidden="true" />;
}

export function JokerCard({ name, className }) {
  const cell = jokerCell(name);
  const style = {
    "--cols": JOKER_COLUMNS,
    "--rows": JOKER_ROWS,
    "--col": cell % JOKER_COLUMNS,
    "--row": Math.floor(cell / JOKER_COLUMNS),
  };
  return <span className={cn("card-art joker-card", className)} style={style} aria-hidden="true" />;
}
