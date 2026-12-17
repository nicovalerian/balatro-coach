import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, LazyMotion, MotionConfig, domAnimation, m, useReducedMotion } from "motion/react";
import {
  ChevronDown,
  Club,
  Diamond,
  Heart,
  ImagePlus,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  RotateCcw,
  Send,
  Spade,
  Square,
  X,
} from "lucide-react";
import { useChat } from "./hooks/useChat";
import ChatMessage from "./components/ChatMessage";
import GameStateCard from "./components/GameStateCard";
import ComposerAttachments, { MAX_FILES, addImageFiles, useClipboardImages } from "./components/ImageUploader";
import { Button } from "@/components/ui/button";
import {
  ChatContainerContent,
  ChatContainerFollow,
  ChatContainerRoot,
  ScrollButton,
} from "@/components/ui/chat-container";
import { Disclosure, DisclosureContent } from "@/components/ui/disclosure";
import { PromptInput, PromptInputActions, PromptInputTextarea } from "@/components/ui/prompt-input";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { SPRING, dealIn } from "@/lib/motion";
import { cn } from "@/lib/utils";


const STARTERS = [
  { title: "Best play this hand", detail: "Which cards to play or discard to clear the blind.", prompt: "What's the best play with this hand?" },
  { title: "Joker order", detail: "Where each joker should sit for the highest score.", prompt: "How do I arrange my jokers here?" },
  { title: "Shop decision", detail: "What to buy, sell or reroll, and what it does to interest.", prompt: "What's the best buy in this shop?" },
  { title: "Can I survive?", detail: "Whether this build beats the next blind or boss.", prompt: "Can this line survive the next blind?" },
];

// Shown under the composer once a conversation is going; the starter cards cover the empty screen.
const QUICK_PROMPTS = [...STARTERS.map((starter) => starter.prompt), "What's the highest score I can get here?"];

/** First screen: what the coach needs, and four ways to start. */
function EmptyState({ onPick, onAddScreenshots }) {
  const reduceMotion = useReducedMotion();
  return (
    <m.div
      className="mx-auto flex w-full max-w-[720px] flex-col gap-6 py-4 sm:py-10"
      initial={reduceMotion ? false : dealIn.initial}
      animate={dealIn.animate}
      transition={{ ...SPRING, delay: 0.1 }}
    >
      <div>
        <h2 className="pixel-font text-[22px] text-gold sm:text-[26px]">Show me your run</h2>
        <p className="reading-copy mt-3 max-w-[60ch] text-[15px] leading-7 text-ink-muted">
          Add up to 3 screenshots of your hand, the blind or the shop. I read the ante, money,
          hands, discards and jokers from them, then answer with the math behind the advice.
        </p>
        <Button variant="primary" className="mt-5" onClick={onAddScreenshots}>
          <ImagePlus />
          Add screenshots
        </Button>
      </div>
      <div>
        <p className="pixel-font mb-3 text-[13px] text-ink-subtle">Or start with a question</p>
        <ul className="grid gap-2 sm:grid-cols-2">
          {STARTERS.map((starter) => (
            <li key={starter.title}>
              <button type="button" className="starter-card" onClick={() => onPick(starter.prompt)}>
                <span className="pixel-font block text-[14px] text-gold-soft">{starter.title}</span>
                <span className="reading-copy mt-1.5 block text-[13px] leading-5 text-ink-muted">{starter.detail}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </m.div>
  );
}

const EMPTY_GAME_STATE = {
  screen_type: "waiting",
  confidence: null,
  low_confidence: false,
  resources: {},
  sidebar: {
    reminders: [
      "No screenshot analyzed yet.",
      "Upload a blind, hand, or shop view to refresh this panel.",
      "Ask one tactical question at a time.",
    ],
    synergy_targets: [
      "Retriggers for played cards",
      "Right-side xMult finishers",
      "Economy jokers that fund rerolls",
    ],
  },
};

const SIDEBAR_WIDTH = 320;
const SIDEBAR_GAP = 20;

function SidebarPanel({ gameState, handSettings, updateHandSetting, mobile = false }) {
  const state = gameState ?? EMPTY_GAME_STATE;
  const Title = mobile ? SheetTitle : "h2";
  const Description = mobile ? SheetDescription : "p";

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="px-5 pt-5">
        <div className="flex items-center justify-between gap-3">
          <Title className="panel-label text-gold">Game State</Title>
          <div className="flex items-center gap-2">
            {state.screen_type && state.screen_type !== "waiting" ? (
              <span className="pixel-font text-[13px] text-ink-muted first-letter:uppercase">{state.screen_type} screen</span>
            ) : null}
            {mobile ? (
              <SheetClose asChild>
                <Button size="icon-sm" aria-label="Close game state panel">
                  <X />
                </Button>
              </SheetClose>
            ) : null}
          </div>
        </div>
        <Description className="sr-only">
          The run as read from your latest screenshots: ante, money, hands, discards, jokers and hand levels.
        </Description>
      </div>
      <div className="mt-3 min-h-0 flex-1 overflow-y-auto border-t-2 border-white/[0.06] px-5 pb-5 pt-2">
        <GameStateCard state={state} handSettings={handSettings} updateHandSetting={updateHandSetting} />
      </div>
    </div>
  );
}

function SuitMark() {
  return (
    <div
      className="hidden h-12 w-12 shrink-0 items-center justify-center rounded-control border-2 border-line bg-black/40 sm:flex"
      aria-hidden="true"
    >
      <div className="grid grid-cols-2 gap-1">
        <Spade className="h-3.5 w-3.5 text-gold" />
        <Heart className="h-3.5 w-3.5 text-suit-heart" />
        <Club className="h-3.5 w-3.5 text-felt-glow" />
        <Diamond className="h-3.5 w-3.5 text-sky" />
      </div>
    </div>
  );
}

function MessageList({ items, onRetry, busy }) {
  const reduceMotion = useReducedMotion();

  return items.map((message) => (
    <m.div
      key={message.id}
      initial={reduceMotion ? false : dealIn.initial}
      animate={dealIn.animate}
      transition={SPRING}
    >
      <ChatMessage
        role={message.role}
        content={message.content}
        label={message.label}
        streaming={message.streaming}
        imagePreviews={message.imagePreviews}
        onRetry={message.retry ? () => onRetry(message) : undefined}
        retryDisabled={busy}
      />
    </m.div>
  ));
}

export default function App() {
  const { messages, gameState, handSettings, isLoading, sendMessage, updateHandSetting, clearChat, stop, retry } =
    useChat();
  const [input, setInput] = useState("");
  const [imageFiles, setImageFiles] = useState([]);
  const [fileNote, setFileNote] = useState("");
  const [dragging, setDragging] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarVisible, setSidebarVisible] = useState(true);
  const [promptsOpen, setPromptsOpen] = useState(false);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);
  const imageFilesRef = useRef(imageFiles);
  imageFilesRef.current = imageFiles;
  const reduceMotion = useReducedMotion();

  const addFiles = useCallback((incoming) => {
    const { files, note } = addImageFiles(imageFilesRef.current, incoming);
    setImageFiles(files);
    setFileNote(note);
  }, []);
  useClipboardImages(addFiles);

  const openPicker = () => fileInputRef.current?.click();

  const removeFileAt = (indexToRemove) => {
    setImageFiles((current) => current.filter((_, index) => index !== indexToRemove));
    setFileNote("");
    textareaRef.current?.focus();
  };

  // Dropping a screenshot anywhere on the page attaches it, instead of the browser opening the image.
  useEffect(() => {
    let depth = 0;
    const hasFiles = (event) => Array.from(event.dataTransfer?.types ?? []).includes("Files");
    const onEnter = (event) => {
      if (!hasFiles(event)) return;
      depth += 1;
      setDragging(true);
    };
    const onLeave = (event) => {
      if (!hasFiles(event)) return;
      depth = Math.max(0, depth - 1);
      if (depth === 0) setDragging(false);
    };
    const onOver = (event) => {
      if (hasFiles(event)) event.preventDefault();
    };
    const onDrop = (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth = 0;
      setDragging(false);
      addFiles(event.dataTransfer.files);
      textareaRef.current?.focus();
    };
    window.addEventListener("dragenter", onEnter);
    window.addEventListener("dragleave", onLeave);
    window.addEventListener("dragover", onOver);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragenter", onEnter);
      window.removeEventListener("dragleave", onLeave);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("drop", onDrop);
    };
  }, [addFiles]);

  const handlePrompt = (prompt) => {
    setInput(prompt);
    textareaRef.current?.focus();
  };

  const canSend = !isLoading && (input.trim().length > 0 || imageFiles.length > 0);

  const handleSend = () => {
    if (!canSend) return;
    const text = input.trim();

    sendMessage(
      text || "(screenshots uploaded - please analyse my game state)",
      imageFiles,
      text ? undefined : "Screenshots only"
    );
    setInput("");
    setImageFiles([]);
    setFileNote("");
    setPromptsOpen(false);
    textareaRef.current?.focus();
  };

  const isEmpty = messages.length === 0;
  const userMessageCount = messages.filter((message) => message.role === "user").length;

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user" transition={SPRING}>
        <div className="relative h-[100dvh] overflow-hidden text-ink">
          <a
            href="#composer-input"
            className="action-button action-button-primary sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50"
            onClick={(event) => {
              event.preventDefault();
              textareaRef.current?.focus();
            }}
          >
            Skip to message box
          </a>
          <div className="vignette-overlay pointer-events-none absolute inset-0" />
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            multiple
            className="hidden"
            tabIndex={-1}
            aria-hidden="true"
            onChange={(event) => {
              addFiles(event.target.files);
              event.target.value = "";
              textareaRef.current?.focus();
            }}
          />
          {dragging ? (
            <div className="drop-overlay" aria-hidden="true">
              <div>
                <p className="pixel-font text-[24px] text-gold">Drop to add</p>
                <p className="reading-copy mt-2 text-[14px] text-ink-muted">Up to {MAX_FILES} screenshots</p>
              </div>
            </div>
          ) : null}

          <div className="relative flex h-full xl:p-5">
            <AnimatePresence initial={false}>
              {sidebarVisible ? (
                <m.aside
                  key="sidebar"
                  id="game-state-sidebar"
                  aria-label="Game state"
                  className="hidden shrink-0 overflow-hidden xl:block"
                  initial={{ width: 0, opacity: 0 }}
                  animate={{ width: SIDEBAR_WIDTH + SIDEBAR_GAP, opacity: 1 }}
                  exit={{ width: 0, opacity: 0 }}
                  transition={reduceMotion ? { duration: 0 } : SPRING}
                >
                  <div className="terminal-shell h-full overflow-hidden" style={{ width: SIDEBAR_WIDTH }}>
                    <SidebarPanel
                      gameState={gameState}
                      handSettings={handSettings}
                      updateHandSetting={updateHandSetting}
                    />
                  </div>
                </m.aside>
              ) : null}
            </AnimatePresence>

            <m.main
              className="terminal-shell flex min-w-0 flex-1 flex-col overflow-hidden rounded-none border-0 xl:rounded-shell xl:border-2"
              initial={reduceMotion ? false : { opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
            >
              <header className="flex items-center justify-between gap-3 border-b-2 border-white/[0.06] bg-black/20 px-3 py-3 sm:px-6 sm:py-4">
                <div className="flex min-w-0 items-center gap-3 sm:gap-4">
                  <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}>
                    <SheetTrigger asChild>
                      <Button size="icon" className="xl:hidden" aria-label="Open game state panel">
                        <PanelLeftOpen />
                      </Button>
                    </SheetTrigger>
                    <SheetContent side="left" className="mobile-sheet w-[92vw] max-w-[360px]">
                      <SidebarPanel
                        gameState={gameState}
                        handSettings={handSettings}
                        updateHandSetting={updateHandSetting}
                        mobile
                      />
                    </SheetContent>
                  </Sheet>

                  <Button
                    size="icon"
                    className="hidden xl:inline-flex"
                    aria-controls="game-state-sidebar"
                    aria-expanded={sidebarVisible}
                    aria-label={sidebarVisible ? "Hide game state" : "Show game state"}
                    title={sidebarVisible ? "Hide game state" : "Show game state"}
                    onClick={() => setSidebarVisible((value) => !value)}
                  >
                    {sidebarVisible ? <PanelLeftClose /> : <PanelLeftOpen />}
                  </Button>

                  <SuitMark />

                  <div className="min-w-0">
                    <h1 className="pixel-font truncate text-[24px] text-gold sm:text-[32px]">Balatro Coach</h1>
                    <p className="reading-copy mt-1.5 hidden max-w-2xl truncate text-[13px] text-ink-muted sm:block">
                      Coaching for blind survival, shop choices, score math, and joker order.
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2 sm:gap-3">
                  <span className={cn("status-pill", isLoading && "status-live")} role="status">
                    <span className="status-light" aria-hidden="true" />
                    <span className="pixel-font sr-only text-[12px] text-ink sm:not-sr-only">
                      {isLoading ? "Thinking" : "Ready"}
                    </span>
                  </span>

                  <AnimatePresence initial={false}>
                    {messages.length > 0 ? (
                      <m.div
                        key="clear"
                        initial={{ opacity: 0, scale: 0.9 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.9 }}
                      >
                        <Button size="icon" className="sm:hidden" onClick={clearChat} aria-label="New chat">
                          <RotateCcw />
                        </Button>
                        <Button className="hidden sm:inline-flex" onClick={clearChat}>
                          <RotateCcw />
                          New Chat
                        </Button>
                      </m.div>
                    ) : null}
                  </AnimatePresence>
                </div>
              </header>

              {gameState && (gameState.ante != null || gameState.resources?.money != null) ? (
                <button
                  type="button"
                  onClick={() => setSidebarOpen(true)}
                  className="pixel-font flex min-h-11 items-center gap-4 border-b-2 border-white/[0.06] bg-black/30 px-4 text-[13px] text-ink-muted xl:hidden"
                >
                  <span className="sr-only">Game state:</span>
                  {gameState.ante != null ? <span>Ante <b className="font-normal text-ink">{gameState.ante}</b></span> : null}
                  {gameState.resources?.money != null ? <span className="text-gold">${gameState.resources.money}</span> : null}
                  {gameState.resources?.hands != null ? <span>Hands <b className="font-normal text-[#7cc4ff]">{gameState.resources.hands}</b></span> : null}
                  {gameState.resources?.discards != null ? <span>Disc. <b className="font-normal text-[#ff8f84]">{gameState.resources.discards}</b></span> : null}
                  {gameState.jokers?.length ? <span className="ml-auto">{gameState.jokers.length} jokers</span> : null}
                </button>
              ) : null}

              {isEmpty ? (
                // A plain scroller: the chat container sticks to the bottom, which would hide the heading on phones.
                <div className="min-h-0 flex-1 overflow-y-auto">
                  <div className="mx-auto max-w-[920px] px-3 py-5 sm:px-6 lg:px-8">
                    <EmptyState onPick={handlePrompt} onAddScreenshots={openPicker} />
                  </div>
                </div>
              ) : (
                <ChatContainerRoot className="flex-1">
                  <ChatContainerFollow signal={userMessageCount} />
                  <ChatContainerContent className="mx-auto max-w-[920px] gap-5 px-3 py-5 sm:px-6 lg:px-8">
                    <MessageList items={messages} onRetry={retry} busy={isLoading} />
                  </ChatContainerContent>
                  <div className="pointer-events-none absolute inset-x-0 bottom-3 flex justify-center">
                    <ScrollButton className="pointer-events-auto" />
                  </div>
                </ChatContainerRoot>
              )}

              <div className="border-t-2 border-white/[0.06] bg-black/20 px-3 pb-3 pt-3 sm:px-6 lg:px-8">
                <div className="mx-auto max-w-[920px]">
                  <PromptInput
                    value={input}
                    onValueChange={setInput}
                    onSubmit={handleSend}
                    isLoading={isLoading}
                    textareaRef={textareaRef}
                    maxHeight={200}
                  >
                    <ComposerAttachments files={imageFiles} onRemove={removeFileAt} />

                    <PromptInputTextarea
                      id="composer-input"
                      aria-label="Ask the coach"
                      placeholder={
                        imageFiles.length > 0
                          ? "Add a question, or send the screenshots as they are"
                          : "Ask about a play, the shop or your joker order"
                      }
                    />

                    {fileNote ? (
                      <p className="reading-copy px-3 pb-1 text-[13px] text-[#ffd6a0]" role="status">
                        {fileNote}
                      </p>
                    ) : null}

                    <PromptInputActions className="justify-between px-1 pb-1 pt-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <Button
                          size="sm"
                          onClick={openPicker}
                          disabled={imageFiles.length >= MAX_FILES}
                          title={imageFiles.length >= MAX_FILES ? `${MAX_FILES} screenshots is the limit` : undefined}
                        >
                          <ImagePlus className="text-gold" />
                          <span className="sr-only min-[400px]:not-sr-only">Screenshots</span>
                          {imageFiles.length > 0 ? (
                            <span className="button-count">
                              {imageFiles.length}
                              <span className="sr-only"> of {MAX_FILES} attached</span>
                            </span>
                          ) : null}
                        </Button>

                        {isEmpty ? null : (
                          <Button
                            size="sm"
                            className="is-toggle"
                            aria-expanded={promptsOpen}
                            aria-controls="composer-prompts"
                            onClick={() => setPromptsOpen((value) => !value)}
                          >
                            <MessageSquareText className="text-sky" />
                            <span className="sr-only min-[400px]:not-sr-only">Quick prompts</span>
                            <ChevronDown
                              className={cn("transition-transform duration-200 ease-out", promptsOpen && "rotate-180")}
                              aria-hidden="true"
                            />
                          </Button>
                        )}
                      </div>

                      {isLoading ? (
                        <Button size="sm" onClick={stop}>
                          <Square className="fill-current" />
                          Stop
                        </Button>
                      ) : (
                        <Button variant="primary" size="sm" onClick={handleSend} disabled={!canSend} aria-label="Send">
                          <Send />
                          <span className="hidden sm:inline">Send</span>
                        </Button>
                      )}
                    </PromptInputActions>

                    <Disclosure open={promptsOpen && !isEmpty} id="composer-prompts">
                      <DisclosureContent>
                        <ul className="flex flex-wrap gap-2 px-1 pb-1 pt-2" aria-label="Quick prompts">
                          {QUICK_PROMPTS.map((prompt) => (
                            <li key={prompt}>
                              <button
                                type="button"
                                className="prompt-chip reading-copy"
                                onClick={() => {
                                  handlePrompt(prompt);
                                  setPromptsOpen(false);
                                }}
                              >
                                {prompt}
                              </button>
                            </li>
                          ))}
                        </ul>
                      </DisclosureContent>
                    </Disclosure>
                  </PromptInput>
                </div>
              </div>
            </m.main>
          </div>
        </div>
      </MotionConfig>
    </LazyMotion>
  );
}
