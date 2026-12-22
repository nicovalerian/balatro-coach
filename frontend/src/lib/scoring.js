// The scoring rules the opening puzzle needs, played out step by step in the game's order:
// the hand's base chips and mult, then each scored card left to right, then the jokers left to right.

export const RANK_CHIPS = { A: 11, K: 10, Q: 10, J: 10, 10: 10, 9: 9, 8: 8, 7: 7, 6: 6, 5: 5, 4: 4, 3: 3, 2: 2 };
const ORDER = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"];
const FACES = new Set(["J", "Q", "K"]);

export const LEVEL_ONE = {
  "High Card": [5, 1],
  Pair: [10, 2],
  "Two Pair": [20, 2],
  "Three of a Kind": [30, 3],
  Straight: [30, 4],
  Flush: [35, 4],
  "Full House": [40, 4],
  "Four of a Kind": [60, 7],
  "Straight Flush": [100, 8],
};

function isStraight(cards) {
  const at = [...new Set(cards.map((card) => ORDER.indexOf(card.rank)))].sort((a, b) => a - b);
  if (at.length !== 5) return false;
  return at[4] - at[0] === 4 || at.join() === "0,1,2,3,12";
}

/** Names the hand and says which of the played cards score. */
export function classify(cards) {
  if (cards.length === 0) return null;
  const byRank = new Map();
  for (const card of cards) byRank.set(card.rank, [...(byRank.get(card.rank) ?? []), card]);
  const groups = [...byRank.values()].sort((a, b) => b.length - a.length);
  const sizes = groups.map((group) => group.length);
  const flush = cards.length === 5 && cards.every((card) => card.suit === cards[0].suit);
  const straight = cards.length === 5 && isStraight(cards);
  const hasPair = sizes[0] >= 2;
  const result = (name, scored) => ({ name, scored: cards.filter((card) => scored.includes(card)), hasPair });

  if (flush && straight) return result("Straight Flush", cards);
  if (sizes[0] === 4) return result("Four of a Kind", groups[0]);
  if (sizes[0] === 3 && sizes[1] === 2) return result("Full House", cards);
  if (flush) return result("Flush", cards);
  if (straight) return result("Straight", cards);
  if (sizes[0] === 3) return result("Three of a Kind", groups[0]);
  if (sizes[0] === 2 && sizes[1] === 2) return result("Two Pair", [...groups[0], ...groups[1]]);
  if (sizes[0] === 2) return result("Pair", groups[0]);
  const high = [...cards].sort((a, b) => ORDER.indexOf(b.rank) - ORDER.indexOf(a.rank))[0];
  return result("High Card", [high]);
}

export const PUZZLE_JOKERS = {
  photograph: { id: "photograph", name: "Photograph", effect: "First face card you score gives X2 Mult" },
  duo: { id: "duo", name: "The Duo", effect: "X2 Mult if the hand contains a pair" },
  jolly: { id: "jolly", name: "Jolly Joker", effect: "+8 Mult if the hand contains a pair" },
};

/** Every step of the score, in order, with the running chips and mult after it. */
export function scoreHand(cards, jokers) {
  const hand = classify(cards);
  if (!hand) return null;
  let [chips, mult] = LEVEL_ONE[hand.name];
  const steps = [{ on: "hand", label: hand.name, chips, mult }];
  let photographed = false;

  for (const card of hand.scored) {
    chips += RANK_CHIPS[card.rank];
    steps.push({ on: card.id, label: `+${RANK_CHIPS[card.rank]}`, kind: "chips", chips, mult });
    if (!photographed && FACES.has(card.rank) && jokers.includes("photograph")) {
      photographed = true;
      mult *= 2;
      steps.push({ on: "photograph", label: "X2", kind: "mult", chips, mult });
    }
  }
  for (const joker of jokers) {
    if (joker === "jolly" && hand.hasPair) {
      mult += 8;
      steps.push({ on: joker, label: "+8", kind: "mult", chips, mult });
    }
    if (joker === "duo" && hand.hasPair) {
      mult *= 2;
      steps.push({ on: joker, label: "X2", kind: "mult", chips, mult });
    }
  }
  return { ...hand, steps, chips, mult, total: chips * mult };
}

export const PUZZLE = {
  target: 600,
  hand: [
    { id: "ks", rank: "K", suit: "spade" },
    { id: "kh", rank: "K", suit: "heart" },
    { id: "qh", rank: "Q", suit: "heart" },
    { id: "9h", rank: "9", suit: "heart" },
    { id: "8c", rank: "8", suit: "club" },
    { id: "6h", rank: "6", suit: "heart" },
    { id: "3h", rank: "3", suit: "heart" },
    { id: "2d", rank: "2", suit: "diamond" },
  ],
  jokers: ["photograph", "duo", "jolly"],
};

/** What the coach says about the line you played. Numbers come from the score, not from here. */
export function explain(result, jokers) {
  const { name, total, hasPair } = result;
  const short = PUZZLE.target - total;
  if (total >= PUZZLE.target) {
    return "Jolly Joker added its 8 first, then The Duo doubled the lot. Swap those two and the same kings score 480.";
  }
  if (hasPair && jokers.indexOf("duo") < jokers.indexOf("jolly")) {
    return `Right cards, wrong order. The Duo doubled your mult before Jolly Joker added 8 to it, so the 8 never got doubled. You're ${short} short.`;
  }
  if (name === "Flush") {
    return `The flush starts bigger, but two of your three jokers only wake up for a pair. They sat this one out and you're ${short} short.`;
  }
  return `${name} leaves The Duo and Jolly Joker asleep: both need a pair. You're ${short} short.`;
}
