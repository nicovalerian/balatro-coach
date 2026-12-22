import { NotebookText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { JokerCard } from "@/components/Cards";
import { cn } from "@/lib/utils";

/** The run as the coach read it, across the top of the conversation: numbers, then jokers in order. */
export default function RunStrip({ state, notesOpen, onToggleNotes, onOpenSheet }) {
  const resources = state?.resources ?? {};
  const jokers = state?.jokers ?? [];
  const stats = [
    { label: "Ante", value: state?.ante, tone: "text-orange" },
    { label: "Money", value: resources.money != null ? `$${resources.money}` : null, tone: "text-money" },
    { label: "Hands", value: resources.hands, tone: "text-chips-text" },
    { label: "Discards", value: resources.discards, tone: "text-mult-text" },
  ];
  const hasRead = stats.some((stat) => stat.value != null) || jokers.length > 0;

  return (
    <section className="run-strip" aria-label="Your run">
      {hasRead ? (
        <>
          <div className="run-read">
            <dl className="run-stats">
              {stats.map((stat) => (
                <div key={stat.label}>
                  <dt className="pixel-font text-[16px] leading-none text-ink-muted">{stat.label}</dt>
                  <dd className={cn("pixel-font run-stat-value", stat.value == null ? "text-ink-subtle" : stat.tone)}>
                    {stat.value ?? "-"}
                  </dd>
                </div>
              ))}
            </dl>
            {state.low_confidence ? (
              <p className="text-[13px] leading-5 text-mult-text">Hard to read. Check these before you act.</p>
            ) : state.confidence != null ? (
              <p className="text-[13px] leading-5 text-ink-muted">
                Read from your screenshot, {Math.round(state.confidence * 100)}% sure
              </p>
            ) : null}
          </div>
          {jokers.length > 0 ? (
            <ol className="run-jokers" aria-label="Jokers, left to right" tabIndex={0}>
              {jokers.map((joker, index) => (
                <li key={`${joker.name}-${index}`}>
                  <JokerCard name={joker.name} className="is-small" />
                  <span className="run-joker-name">
                    {joker.name ?? "Unknown joker"}
                    {joker.edition && joker.edition !== "base" ? (
                      <span className="block text-chips-text first-letter:uppercase">{joker.edition}</span>
                    ) : null}
                  </span>
                </li>
              ))}
            </ol>
          ) : null}
        </>
      ) : (
        <p className="text-[14px] text-ink-muted">Add a screenshot and your ante, money and jokers show up here.</p>
      )}
      <Button size="sm" className="is-toggle ml-auto hidden shrink-0 xl:inline-flex" aria-expanded={notesOpen} aria-controls="run-notes" onClick={onToggleNotes}>
        <NotebookText />
        Run notes
      </Button>
      <Button size="sm" className="ml-auto shrink-0 xl:hidden" onClick={onOpenSheet} aria-label="Run notes">
        <NotebookText />
        <span className="hidden sm:inline">Run notes</span>
      </Button>
    </section>
  );
}
