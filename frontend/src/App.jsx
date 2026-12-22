import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, LazyMotion, MotionConfig, domMax, m, useReducedMotion } from "motion/react";
import {
  ChevronDown,
  ImagePlus,
  MessageSquareText,
  RotateCcw,
  Send,
  Square,
  X,
} from "lucide-react";
import { useChat } from "./hooks/useChat";
import ChatMessage from "./components/ChatMessage";
import GameStateCard from "./components/GameStateCard";
import Landing, { STARTERS } from "./components/Landing";
import RunStrip from "./components/RunStrip";
import Swirl from "./components/Swirl";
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
} from "@/components/ui/sheet";
import { SPRING, arrive } from "@/lib/motion";
import { cn } from "@/lib/utils";


// Shown under the composer once a conversation is going; the starter cards cover the empty screen.
const QUICK_PROMPTS = [...STARTERS.map((starter) => starter.prompt), "What's the highest score I can get here?"];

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

const NOTES_WIDTH = 320;

function SidebarPanel({ gameState, handSettings, updateHandSetting, mobile = false }) {
  const state = gameState ?? EMPTY_GAME_STATE;
  const Title = mobile ? SheetTitle : "h2";
  const Description = mobile ? SheetDescription : "p";

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex min-h-11 items-center justify-between gap-3 px-5 pt-4">
        <Title className="panel-label">Run notes</Title>
        {mobile ? (
          <SheetClose asChild>
            <Button size="icon-sm" aria-label="Close run notes">
              <X />
            </Button>
          </SheetClose>
        ) : null}
        <Description className="sr-only">What to watch for in this run, and the level of each poker hand.</Description>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-5 pt-1">
        <GameStateCard state={state} handSettings={handSettings} updateHandSetting={updateHandSetting} />
      </div>
    </div>
  );
}

function MessageList({ items, onRetry, busy }) {
  const reduceMotion = useReducedMotion();

  return items.map((message) => (
    <m.div
      key={message.id}
      initial={reduceMotion ? false : arrive.initial}
      animate={arrive.animate}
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
  const [notesOpen, setNotesOpen] = useState(true);
  const [mood, setMood] = useState("calm");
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
  // The puzzle tints the backdrop; a conversation is always calm.
  const backdrop = isEmpty ? mood : "calm";
  const userMessageCount = messages.filter((message) => message.role === "user").length;

  return (
    <LazyMotion features={domMax} strict>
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
          <Swirl mood={backdrop} />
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
                <p className="pixel-font text-[33px] text-money">Drop to add</p>
                <p className="mt-2 text-[14px] text-ink-muted">Up to {MAX_FILES} screenshots</p>
              </div>
            </div>
          ) : null}

          <main className="relative flex h-full flex-col">
            <header className="app-header">
              <h1 className="pixel-font text-[22px] leading-none text-ink sm:text-[33px]">
                Balatro <span className="text-mult-text">Coach</span>
              </h1>
              <div className="flex shrink-0 items-center gap-3">
                <span className={cn("pixel-font text-[16px] text-ink-muted", !isLoading && "sr-only")} role="status">
                  {isLoading ? "Reading your run" : "Ready"}
                </span>
                {isEmpty ? null : (
                  <Button variant="danger" size="sm" onClick={clearChat}>
                    <RotateCcw />
                    New chat
                  </Button>
                )}
              </div>
            </header>

            <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}>
              <SheetContent side="right" className="mobile-sheet w-[92vw] max-w-[360px]">
                <SidebarPanel gameState={gameState} handSettings={handSettings} updateHandSetting={updateHandSetting} mobile />
              </SheetContent>
            </Sheet>

            {isEmpty ? (
              <div className="min-h-0 flex-1 overflow-y-auto" tabIndex={-1}>
                <Landing onPick={handlePrompt} onAddScreenshots={openPicker} onMood={setMood} />
              </div>
            ) : (
              <>
                <RunStrip
                  state={gameState}
                  notesOpen={notesOpen}
                  onToggleNotes={() => setNotesOpen((value) => !value)}
                  onOpenSheet={() => setSidebarOpen(true)}
                />
                <div className="flex min-h-0 flex-1">
                  <ChatContainerRoot className="min-w-0 flex-1">
                    <ChatContainerFollow signal={userMessageCount} />
                    <ChatContainerContent className="mx-auto max-w-[860px] gap-7 px-4 py-6 sm:px-6">
                      <MessageList items={messages} onRetry={retry} busy={isLoading} />
                    </ChatContainerContent>
                    <div className="pointer-events-none absolute inset-x-0 bottom-3 flex justify-center">
                      <ScrollButton className="pointer-events-auto" />
                    </div>
                  </ChatContainerRoot>
                  {notesOpen ? (
                    <aside id="run-notes" aria-label="Run notes" className="run-notes" style={{ width: NOTES_WIDTH }}>
                      <SidebarPanel gameState={gameState} handSettings={handSettings} updateHandSetting={updateHandSetting} />
                    </aside>
                  ) : null}
                </div>
              </>
            )}

              <div className="composer-dock">
                <div className="mx-auto max-w-[860px]">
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
                          ? "Add a question, or just send"
                          : "Ask about your run"
                      }
                    />

                    {fileNote ? (
                      <p className="composer-note px-3 pb-1 text-[13px] text-ink-muted" role="status">
                        {fileNote}
                      </p>
                    ) : null}

                    <PromptInputActions className="composer-actions p-1.5">
                      <div className="flex min-w-0 items-center gap-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={openPicker}
                          disabled={imageFiles.length >= MAX_FILES}
                          title={imageFiles.length >= MAX_FILES ? `${MAX_FILES} screenshots is the limit` : undefined}
                        >
                          <ImagePlus />
                          <span className="sr-only sm:not-sr-only">Screenshots</span>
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
                            <MessageSquareText />
                            <span className="sr-only sm:not-sr-only">Quick prompts</span>
                            <ChevronDown
                              className={cn("transition-transform duration-200 ease-out", promptsOpen && "rotate-180")}
                              aria-hidden="true"
                            />
                          </Button>
                        )}
                      </div>

                      {isLoading ? (
                        <Button variant="danger" size="sm" onClick={stop}>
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

                    <Disclosure open={promptsOpen && !isEmpty} id="composer-prompts" className="composer-prompts">
                      <DisclosureContent>
                        <ul className="flex flex-wrap gap-2 px-1 pb-1 pt-2" aria-label="Quick prompts">
                          {QUICK_PROMPTS.map((prompt) => (
                            <li key={prompt}>
                              <button
                                type="button"
                                className="prompt-chip"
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
          </main>
        </div>
      </MotionConfig>
    </LazyMotion>
  );
}
