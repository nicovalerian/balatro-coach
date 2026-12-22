import { cn } from "@/lib/utils";

// Every picture here is drawn from small character grids, so there are no image files and no game art.

const SUITS = {
  heart: [".##.##.", "#######", "#######", "#######", ".#####.", "..###..", "...#..."],
  diamond: ["...#...", "..###..", ".#####.", "#######", ".#####.", "..###..", "...#..."],
  spade: ["...#...", "..###..", ".#####.", "#######", "#######", "##.#.##", "..###.."],
  club: ["..###..", "..###..", "##.#.##", "#######", "##.#.##", "...#...", "..###.."],
};

function gridPath(rows, test) {
  let d = "";
  rows.forEach((row, y) => {
    [...row].forEach((cell, x) => {
      if (test(cell)) d += `M${x} ${y}h1v1h-1z`;
    });
  });
  return d;
}

export function Suit({ suit, className }) {
  return (
    <svg viewBox="0 0 7 7" className={className} shapeRendering="crispEdges" aria-hidden="true">
      <path d={gridPath(SUITS[suit], (cell) => cell === "#")} fill="currentColor" />
    </svg>
  );
}

// Spelled out so Tailwind keeps the classes.
const SUIT_CLASS = { heart: "suit-heart", diamond: "suit-diamond", spade: "suit-spade", club: "suit-club" };
const SUIT_NAMES = { heart: "hearts", diamond: "diamonds", spade: "spades", club: "clubs" };
const RANK_NAMES = { A: "Ace", K: "King", Q: "Queen", J: "Jack" };
export const cardName = (card) => `${RANK_NAMES[card.rank] ?? card.rank} of ${SUIT_NAMES[card.suit]}`;

export function PlayingCard({ card, className }) {
  return (
    <span className={cn("play-card", SUIT_CLASS[card.suit], className)} aria-hidden="true">
      <span className="play-card-rank">{card.rank}</span>
      <Suit suit={card.suit} className="play-card-pip" />
      <Suit suit={card.suit} className="play-card-center" />
    </span>
  );
}

// ── Joker masks ──────────────────────────────────────────────────────────────
// Each name always gets the same mask: a hat, eyes, a mouth and a colour picked by hashing the
// name. Rows hold the left half and the middle column; the right half mirrors them.
const HATS = [
  ["b.....", "hh....", "hhh..h", ".hhhhh", "..hhhh"],
  [".....b", "b....h", "hh..hh", "hhhhhh", ".hhhhh"],
  ["...hhh", "...hhh", "...hhh", "...bbb", ".hhhhh"],
  ["......", "h..h.h", "hh.hhh", "hhhhhh", ".bhbhb"],
  ["..hhhh", ".hhhhh", "hhhhhh", "hh.hhh", "b...hh"],
];
const EYES = [
  [".seess", ".seess"],
  [".sssss", ".seees"],
  [".ssess", ".seses"],
  [".seeee", ".sseess"],
];
const MOUTHS = [
  [".smsss", ".ssmmm"],
  [".ssmmm", ".ssmmm"],
  [".ssmmm", ".smsss"],
  [".sssss", ".smmmm"],
];
const HUES = ["#de4036", "#0080d6", "#e08a1c", "#2f9e6e", "#8a55c8", "#c43d7c", "#3b6fd1", "#a8552a"];

function hash(name) {
  let h = 2166136261;
  for (const char of name.toLowerCase()) h = Math.imul(h ^ char.charCodeAt(0), 16777619);
  h ^= h >>> 15;
  return Math.imul(h, 2246822507) >>> 0;
}

export function JokerMask({ name, className }) {
  const h = hash(name ?? "Joker");
  const eyes = EYES[(h >>> 4) % EYES.length];
  const mouth = MOUTHS[(h >>> 8) % MOUTHS.length];
  const half = [...HATS[h % HATS.length], "..ssss", eyes[0], eyes[1], ".scsss", mouth[0], mouth[1], "..ssss"];
  const rows = half.map((row) => row + [...row.slice(0, 5)].reverse().join(""));
  const hue = HUES[(h >>> 12) % HUES.length];
  const trim = HUES[((h >>> 12) + 2 + ((h >>> 16) % 4)) % HUES.length];
  const fills = { h: hue, b: trim, s: "#fff6e0", e: "#1b1f2a", m: "#1b1f2a", c: "#f0a08c" };
  return (
    <svg viewBox="0 0 11 12" className={className} shapeRendering="crispEdges" aria-hidden="true">
      {Object.entries(fills).map(([key, fill]) => (
        <path key={key} d={gridPath(rows, (cell) => cell === key)} fill={fill} />
      ))}
    </svg>
  );
}

export function JokerCard({ name, className }) {
  return (
    <span className={cn("joker-card", className)} aria-hidden="true">
      <JokerMask name={name} className="joker-card-mask" />
    </span>
  );
}
