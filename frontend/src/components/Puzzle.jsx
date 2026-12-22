import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, m, useReducedMotion } from "motion/react";
import { ChevronLeft, ChevronRight, ImagePlus, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { JokerCard, PlayingCard, cardName } from "@/components/Cards";
import { LEVEL_ONE, PUZZLE, PUZZLE_JOKERS, classify, explain, scoreHand } from "@/lib/scoring";
import { SPRING } from "@/lib/motion";
import { cn } from "@/lib/utils";

const STEP_MS = 520;
const SOLUTION = { picked: ["ks", "kh"], jokers: ["photograph", "jolly", "duo"] };

/** The number that pops over a card or joker as it scores. */
function Pop({ step, on }) {
  return (
    <AnimatePresence>
      {step?.on === on && step.kind ? (
        <m.span
          key={`${step.on}-${step.label}`}
          className={cn("score-pop", step.kind === "chips" ? "score-pop-chips" : "score-pop-mult")}
          initial={{ opacity: 0, y: 14, scale: 0.6 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -10 }}
          transition={{ type: "spring", stiffness: 700, damping: 22 }}
          aria-hidden="true"
        >
          {step.label}
        </m.span>
      ) : null}
    </AnimatePresence>
  );
}

/**
 * One hand to play before you upload anything. Pick cards, put the jokers in order, play it, and
 * the score runs the way the game runs it.
 */
export default function Puzzle({ onMood, onAddScreenshots }) {
  const [picked, setPicked] = useState([]);
  const [jokers, setJokers] = useState(PUZZLE.jokers);
  const [run, setRun] = useState(null); // { result, at }
  const [announce, setAnnounce] = useState("");
  const reduceMotion = useReducedMotion();
  const rowRef = useRef(null);
  const againRef = useRef(null);

  const cards = PUZZLE.hand.filter((card) => picked.includes(card.id));
  const preview = useMemo(() => classify(cards), [picked]); // eslint-disable-line react-hooks/exhaustive-deps
  const playing = run !== null && run.at < run.result.steps.length;
  const done = run !== null && !playing;
  const won = done && run.result.total >= PUZZLE.target;
  const step = playing ? run.result.steps[run.at] : null;
  const scored = new Set(run?.result.scored.map((card) => card.id));

  useEffect(() => {
    if (!playing) return undefined;
    const timer = setTimeout(
      () => setRun((current) => ({ ...current, at: current.at + 1 })),
      reduceMotion ? 0 : STEP_MS
    );
    return () => clearTimeout(timer);
  }, [playing, run, reduceMotion]);

  useEffect(() => {
    onMood?.(done ? (won ? "win" : "lose") : "calm");
    if (done) againRef.current?.focus({ preventScroll: true });
  }, [done, won, onMood]);

  const toggle = (id) => {
    if (run) return;
    setPicked((current) =>
      current.includes(id) ? current.filter((other) => other !== id) : current.length < 5 ? [...current, id] : current
    );
  };

  const move = (from, to) => {
    if (run || to < 0 || to >= jokers.length || to === from) return;
    const next = [...jokers];
    const [joker] = next.splice(from, 1);
    next.splice(to, 0, joker);
    setJokers(next);
    setAnnounce(`${PUZZLE_JOKERS[joker].name} is now ${to + 1} of ${next.length}`);
  };

  const play = (chosen = cards, order = jokers) => setRun({ result: scoreHand(chosen, order), at: 0 });
  const reset = () => setRun(null);
  const showLine = () => {
    setPicked(SOLUTION.picked);
    setJokers(SOLUTION.jokers);
    play(PUZZLE.hand.filter((card) => SOLUTION.picked.includes(card.id)), SOLUTION.jokers);
  };

  const [baseChips, baseMult] = preview ? LEVEL_ONE[preview.name] : [0, 0];
  const last = run ? run.result.steps[Math.min(run.at, run.result.steps.length - 1)] : null;
  const chips = last ? last.chips : baseChips;
  const mult = last ? last.mult : baseMult;

  return (
    <section className="puzzle" aria-label="Try a hand">
      <ol className="puzzle-jokers" ref={rowRef} aria-label="Jokers, scored left to right">
        {jokers.map((id, index) => {
          const joker = PUZZLE_JOKERS[id];
          return (
            <m.li
              key={id}
              layout={!reduceMotion}
              drag={run ? false : "x"}
              dragSnapToOrigin
              dragElastic={0.9}
              dragMomentum={false}
              whileDrag={{ zIndex: 5, scale: 1.04 }}
              onDragEnd={(_, info) => {
                const slot = (rowRef.current?.offsetWidth ?? 540) / jokers.length;
                move(index, Math.max(0, Math.min(jokers.length - 1, index + Math.round(info.offset.x / slot))));
              }}
              transition={SPRING}
              className={cn("puzzle-joker", step?.on === id && "is-scoring", !run && "is-loose")}
            >
              <Pop step={step} on={id} />
              <JokerCard name={joker.name} />
              <div className="min-w-0">
                <p className="pixel-font text-[22px] leading-none text-ink">{joker.name}</p>
                <p className="mt-1.5 text-[13px] leading-[1.35] text-ink-muted">{joker.effect}</p>
                <div className="mt-2 flex gap-1">
                  <button
                    type="button"
                    className="nudge"
                    aria-label={`Move ${joker.name} left`}
                    disabled={index === 0 || run !== null}
                    onClick={() => move(index, index - 1)}
                  >
                    <ChevronLeft aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="nudge"
                    aria-label={`Move ${joker.name} right`}
                    disabled={index === jokers.length - 1 || run !== null}
                    onClick={() => move(index, index + 1)}
                  >
                    <ChevronRight aria-hidden="true" />
                  </button>
                </div>
              </div>
            </m.li>
          );
        })}
      </ol>

      <div className="puzzle-score">
        <p className="pixel-font puzzle-hand-name">{run?.result.name ?? preview?.name ?? "Pick up to 5 cards"}</p>
        <div className="puzzle-sum" aria-hidden="true">
          <span className="sum-box sum-chips">{chips}</span>
          <span className="pixel-font text-[33px] text-mult-text">X</span>
          <span className="sum-box sum-mult">{mult}</span>
          <span className={cn("pixel-font puzzle-total", done && (won ? "text-money" : "text-mult-text"))}>
            {done ? run.result.total : ""}
          </span>
        </div>
        <p className="sr-only" role="status">
          {done
            ? `${run.result.name}. ${chips} chips times ${mult} mult is ${run.result.total}. ${won ? "You beat the blind." : "Not enough."}`
            : announce}
        </p>
      </div>

      <div className="puzzle-hand" role="group" aria-label="Your hand">
        {PUZZLE.hand.map((card, index) => {
          const isPicked = picked.includes(card.id);
          return (
            <button
              key={card.id}
              type="button"
              className={cn("hand-slot", isPicked && "is-picked", run && isPicked && !scored.has(card.id) && "is-idle", step?.on === card.id && "is-scoring")}
              style={{ "--i": index }}
              aria-pressed={isPicked}
              aria-label={cardName(card)}
              aria-disabled={run !== null || undefined}
              onClick={() => toggle(card.id)}
            >
              <Pop step={step} on={card.id} />
              <PlayingCard card={card} />
            </button>
          );
        })}
      </div>

      <div className="puzzle-foot">
        {done ? (
          <m.div
            className="puzzle-verdict"
            initial={reduceMotion ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={SPRING}
          >
            <p className="text-[15px] leading-[1.5] text-ink">
              <strong className={cn("pixel-font mr-2 text-[22px]", won ? "text-money" : "text-mult-text")}>
                {won ? "Blind beaten." : "Not enough."}
              </strong>
              {explain(run.result, jokers)}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button ref={againRef} size="sm" variant={won ? "ghost" : "primary"} onClick={reset}>
                <RotateCcw />
                Try again
              </Button>
              {won ? (
                <Button size="sm" variant="primary" onClick={onAddScreenshots}>
                  <ImagePlus />
                  Add a hand from your run
                </Button>
              ) : (
                <Button size="sm" onClick={showLine}>
                  Show me the line
                </Button>
              )}
            </div>
          </m.div>
        ) : (
          <Button variant="primary" className="puzzle-play" onClick={() => play()} disabled={cards.length === 0 || playing}>
            {playing ? "Scoring" : "Play hand"}
          </Button>
        )}
      </div>
    </section>
  );
}
