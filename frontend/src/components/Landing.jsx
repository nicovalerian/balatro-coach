import { ImagePlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { JokerCard } from "@/components/Cards";
import ChatMessage from "@/components/ChatMessage";
import Puzzle from "@/components/Puzzle";

export const STARTERS = [
  { title: "Best play this hand", detail: "Which cards to play or discard to clear the blind.", prompt: "What's the best play with this hand?" },
  { title: "Joker order", detail: "Where each joker should sit for the highest score.", prompt: "How do I arrange my jokers here?" },
  { title: "Shop decision", detail: "What to buy, sell or reroll, and what it does to interest.", prompt: "What's the best buy in this shop?" },
  { title: "Can I survive?", detail: "Whether this build beats the next blind or boss.", prompt: "Can this line survive the next blind?" },
];

const SAMPLE_QUESTION = "Ante 4 shop, $23. Hanging Chad or a reroll?";
const SAMPLE_JOKERS = ["Blueprint", "Photograph", "Sock and Buskin", "Bull"];
const SAMPLE_ANSWER = `**Buy Hanging Chad, skip the reroll.** Your build scores off face cards, and Chad retriggers the first one twice more.

| Option | Cost | Money after | Interest next round |
|---|---|---|---|
| Hanging Chad | $4 | $19 | $3 |
| Reroll | $5 | $18 | $3 |
| Both | $9 | $14 | $2 |

Put it on the far left, so **Blueprint** still sits next to **Photograph** and copies its X2.`;

/** The first screen: a hand to play straight away, then what the coach does with your own run. */
function Credit({ href, children }) {
  return (
    <a className="underline underline-offset-2 hover:text-ink" href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

export default function Landing({ onPick, onAddScreenshots, onMood }) {
  return (
    <div className="landing">
      <div className="landing-hero">
        <div className="landing-pitch">
          <h2 className="pixel-font landing-title">
            One hand left. <span className="text-money">600</span> to beat.
          </h2>
          <p className="mt-5 max-w-[34ch] text-[17px] leading-[1.5] text-ink">
            Pick cards, drag the jokers into order, and play it.
          </p>
          <div className="landing-own">
            <p className="max-w-[36ch] text-[15px] leading-[1.55] text-ink-muted">
              Stuck on a hand of your own? The coach reads screenshots of your run and works out the
              play, the shop and the joker order.
            </p>
            <Button variant="secondary" className="mt-4" onClick={onAddScreenshots}>
              <ImagePlus />
              Add screenshots
            </Button>
          </div>
        </div>
        <Puzzle onMood={onMood} onAddScreenshots={onAddScreenshots} />
      </div>

      <section className="landing-sample" aria-labelledby="sample-title">
        <div className="landing-sample-read">
          <h2 id="sample-title" className="pixel-font text-[44px] leading-[0.95] text-ink">
            It reads the screen, then does the sums
          </h2>
          <p className="mt-4 max-w-[42ch] text-[16px] leading-[1.55] text-ink-muted">
            From one shop screenshot it picks up the ante, your money, hands and discards left, and
            every joker from left to right. The advice is built on those numbers.
          </p>
          <ol className="mt-6 flex flex-wrap gap-4" aria-label="Jokers in this example">
            {SAMPLE_JOKERS.map((name) => (
              <li key={name} className="w-[76px]">
                <JokerCard name={name} className="is-small" />
                <span className="mt-2 block text-[13px] leading-4 text-ink">{name}</span>
              </li>
            ))}
          </ol>
        </div>
        <figure className="min-w-0">
          <div className="flex flex-col gap-5">
            <ChatMessage role="user" content={SAMPLE_QUESTION} />
            <ChatMessage role="assistant" content={SAMPLE_ANSWER} />
          </div>
          <figcaption className="mt-3 text-[13px] text-ink-muted">An example answer for a made-up run.</figcaption>
        </figure>
      </section>

      <section className="landing-ask" aria-labelledby="ask-title">
        <h2 id="ask-title" className="pixel-font text-[44px] leading-[0.95] text-ink">
          Ask it one thing at a time
        </h2>
        <ul className="mt-6">
          {STARTERS.map((starter) => (
            <li key={starter.title}>
              <button type="button" className="ask-row" onClick={() => onPick(starter.prompt)}>
                <span className="pixel-font text-[33px] leading-none">{starter.title}</span>
                <span className="text-[15px] leading-[1.45] text-ink-muted">{starter.detail}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-10 max-w-[70ch] text-[14px] leading-[1.6] text-ink-muted">
          It works from pictures, so it can misread a number. The run strip shows what it read and how
          sure it was, and you can correct hand levels yourself. It never touches your game. This is a
          fan project, not made or approved by the people behind Balatro.
        </p>
        <p className="mt-4 max-w-[80ch] text-[12px] leading-[1.6] text-ink-muted">
          Credits: Balatro by LocalThunk, published by Playstack. Playing cards from{" "}
          <Credit href="https://opengameart.org/content/asset-pack-pixel-poker">Pixel Poker</Credit> by Chasersgaming
          (CC0). Joker pictures from <Credit href="https://game-icons.net">game-icons.net</Credit> by Lorc, Delapouite
          and contributors, redrawn as pixels (
          <Credit href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</Credit>). Typefaces: m6x11plus by Daniel
          Linssen and Host Grotesk by Element Type.
        </p>
      </section>
    </div>
  );
}
