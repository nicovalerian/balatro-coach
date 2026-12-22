import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Dialog } from "radix-ui";
import { AlertTriangle, RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const SUIT_CLASS = {
  "♥": "text-suit-heart",
  "♦": "text-suit-diamond",
  "♣": "text-suit-club",
  "♠": "text-suit-spade",
};

function colorSuits(children) {
  if (typeof children !== "string") return children;
  const parts = children.split(/(♥|♦|♣|♠)/);
  if (parts.length === 1) return children;
  return parts.map((part, i) =>
    SUIT_CLASS[part] ? (
      <span key={i} className={SUIT_CLASS[part]}>
        {part}
      </span>
    ) : (
      part
    )
  );
}

function applyToChildren(children) {
  if (Array.isArray(children))
    return children.map((c, i) => (typeof c === "string" ? <span key={i}>{colorSuits(c)}</span> : c));
  return colorSuits(children);
}

const MARKDOWN_COMPONENTS = {
  p: ({ node, children }) => {
    // Replies open with the verdict in bold; when one does, set it as the headline.
    const first = node?.children?.[0];
    const opens = node?.position?.start.offset === 0 && first?.tagName === "strong";
    const short = (first?.children?.[0]?.value?.length ?? 999) <= 90;
    return <p className={cn("mb-3", opens && short && "verdict")}>{applyToChildren(children)}</p>;
  },
  ul: ({ children }) => <ul className="mb-3 list-disc space-y-1.5 pl-5 marker:text-ink-subtle">{children}</ul>,
  ol: ({ children }) => <ol className="mb-3 list-decimal space-y-1.5 pl-5 marker:text-ink-subtle">{children}</ol>,
  li: ({ children }) => <li>{applyToChildren(children)}</li>,
  strong: ({ children }) => <strong>{applyToChildren(children)}</strong>,
  em: ({ children }) => <em>{applyToChildren(children)}</em>,
  a: ({ children, href }) => (
    <a href={href} target="_blank" rel="noreferrer" className="text-chips-text underline underline-offset-4 hover:text-money">
      {children}
    </a>
  ),
  code: ({ inline, children }) =>
    inline ? (
      <code className="rounded-sm bg-paper px-1.5 py-0.5 text-[13px] text-money">{children}</code>
    ) : (
      <pre className="mb-3 overflow-x-auto rounded-control bg-paper px-4 py-3 text-[13px] leading-6 text-ink">
        <code>{children}</code>
      </pre>
    ),
  h1: ({ children }) => <h1 className="pixel-font mb-3 mt-5 text-[33px] leading-none text-money">{children}</h1>,
  h2: ({ children }) => <h2 className="pixel-font mb-2 mt-5 text-[22px] leading-none text-money">{children}</h2>,
  h3: ({ children }) => <h3 className="pixel-font mb-2 mt-4 text-[22px] leading-none text-chips-text">{children}</h3>,
  blockquote: ({ children }) => (
    <blockquote className="mb-3 border-l-4 border-money pl-4 text-ink-muted">{children}</blockquote>
  ),
  table: ({ children }) => (
    <div className="-mx-1 mb-3 overflow-x-auto px-1" tabIndex={0} role="region" aria-label="Table, scrolls sideways">
      <table className="w-full min-w-[440px] border-collapse text-[14px]">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="border-b-2 border-line-strong">{children}</thead>,
  tbody: ({ children }) => <tbody>{children}</tbody>,
  tr: ({ children }) => <tr className="border-b border-line last:border-0">{children}</tr>,
  th: ({ children }) => <th className="pixel-font px-3 py-2 text-left text-[16px] font-normal text-money">{children}</th>,
  td: ({ children }) => <td className="px-3 py-2 text-ink-muted">{applyToChildren(children)}</td>,
};

const ROLE_META = {
  user: { name: "You", bubble: "chat-bubble-user" },
  system: { name: "Not sent", bubble: "chat-bubble-system", label: "text-mult-text" },
  assistant: { name: "Coach", bubble: "chat-bubble-assistant", label: "text-money" },
};

/** A small thumbnail that opens the full screenshot in a dialog. */
function Screenshot({ src, index }) {
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild>
        <button type="button" className="chat-thumb" aria-label={`Open screenshot ${index + 1}`}>
          <img src={src} alt="" />
        </button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-paper-3/90 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed inset-0 z-50 flex items-center justify-center p-4 outline-none sm:p-10">
          <Dialog.Title className="sr-only">Screenshot {index + 1}</Dialog.Title>
          <Dialog.Description className="sr-only">The screenshot you sent, at full size.</Dialog.Description>
          <img src={src} alt={`Screenshot ${index + 1}`} className="max-h-full max-w-full rounded-control border border-line object-contain" />
          <Dialog.Close asChild>
            <Button size="icon" className="absolute right-3 top-3" aria-label="Close">
              <X />
            </Button>
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export default function ChatMessage({ role, content, label, streaming, imagePreviews = [], onRetry, retryDisabled }) {
  const isUser = role === "user";
  const isSystem = role === "system";
  const meta = ROLE_META[role] ?? ROLE_META.assistant;
  const showLoader = streaming && !content.trim();

  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")} aria-busy={streaming || undefined}>
      <div className={cn("min-w-0", isUser ? "flex max-w-[88%] flex-col items-end sm:max-w-[70%]" : "w-full max-w-[720px]")}>
        {!isUser ? (
          <p className={cn("pixel-font mb-2 flex items-center gap-2 text-[22px] leading-none", meta.label)}>
            {isSystem ? <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" /> : null}
            {meta.name}
            {streaming && !showLoader ? <span className="text-[16px] text-ink-subtle">is writing</span> : null}
          </p>
        ) : (
          <p className="sr-only">You said:</p>
        )}

        {isUser && imagePreviews.length > 0 ? (
          <div className="mb-2 flex flex-wrap justify-end gap-2">
            {imagePreviews.map((preview, index) => (
              <Screenshot key={preview} src={preview} index={index} />
            ))}
          </div>
        ) : null}

        {isUser && !content.trim() && !label ? null : (
          <div className={cn("chat-bubble", meta.bubble)}>
            {showLoader ? (
              <div className="flex items-center gap-3 py-1" role="status">
                <span className="thinking-dots" aria-hidden="true">
                  <span className="thinking-dot" />
                  <span className="thinking-dot" />
                  <span className="thinking-dot" />
                </span>
                <span className="pixel-font text-[16px] text-money">Reading your screenshots</span>
              </div>
            ) : isUser ? (
              <p className={cn("whitespace-pre-wrap text-[15px] leading-[1.6]", label && "text-ink-muted")}>
                {label ?? content}
              </p>
            ) : isSystem ? (
              <div className="text-[15px] leading-[1.6]">
                <p>{content}</p>
                <p className="mt-1 text-[13px] leading-5 text-white/85">Your question and screenshots are kept.</p>
                {onRetry ? (
                  <Button variant="ghost" size="sm" className="mt-3" onClick={onRetry} disabled={retryDisabled}>
                    <RotateCcw />
                    Try again
                  </Button>
                ) : null}
              </div>
            ) : (
              <div className="markdown-copy reading-copy text-[15px] leading-[1.6] text-inherit">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
                  {content}
                </ReactMarkdown>
                {streaming ? <span className="streaming-cursor" aria-hidden="true" /> : null}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
