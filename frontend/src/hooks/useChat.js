import { useCallback, useEffect, useReducer, useRef } from "react";
import { sendChatMessage } from "../api/client";

const HANDS_KEY = "balatro-coach:hand-levels";

// Planet levels are set by hand, so they outlive a page reload and New Chat.
function loadHandSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem(HANDS_KEY) ?? "null");
    if (!Array.isArray(saved)) return DEFAULT_HAND_SETTINGS;
    const byName = Object.fromEntries(saved.map((hand) => [hand.name, hand]));
    return DEFAULT_HAND_SETTINGS.map((hand) => ({
      ...hand,
      level: Math.max(1, Number(byName[hand.name]?.level) || 1),
      times_played: Math.max(0, Number(byName[hand.name]?.times_played) || 0),
    }));
  } catch {
    return DEFAULT_HAND_SETTINGS;
  }
}

/** "3 hours", rounded up so nobody comes back too early. */
function waitText(seconds) {
  const [amount, unit] =
    seconds < 90
      ? [seconds, "second"]
      : seconds < 5400
        ? [Math.ceil(seconds / 60), "minute"]
        : [Math.ceil(seconds / 3600), "hour"];
  return `${amount} ${unit}${amount === 1 ? "" : "s"}`;
}

/** Plain words for what went wrong. The question and screenshots are kept for a retry. */
export function describeError(error) {
  switch (error?.kind) {
    case "http":
      if (error.status === 429)
        return error.retryAfter
          ? `That's the limit on questions for now. Try again in ${waitText(error.retryAfter)}.`
          : "That's a lot of questions at once. Try again in a minute.";
      if (error.status === 413) return "Those screenshots are too large to send. Try smaller images.";
      if (error.status >= 400 && error.status < 500)
        return "The coach couldn't read that request. Check that the files are screenshots and try again.";
      return "The coach hit a server error before answering.";
    case "timeout":
      return "The coach took too long to answer.";
    case "stream":
      return "The answer stopped partway through.";
    default:
      return "Couldn't reach the coach. Check your connection.";
  }
}

const DEFAULT_HAND_SETTINGS = [
  { name: "Flush Five",       level: 1, times_played: 0 },
  { name: "Flush House",      level: 1, times_played: 0 },
  { name: "Five of a Kind",   level: 1, times_played: 0 },
  { name: "Straight Flush",   level: 1, times_played: 0 },
  { name: "Four of a Kind",   level: 1, times_played: 0 },
  { name: "Full House",       level: 1, times_played: 0 },
  { name: "Flush",            level: 1, times_played: 0 },
  { name: "Straight",         level: 1, times_played: 0 },
  { name: "Three of a Kind",  level: 1, times_played: 0 },
  { name: "Two Pair",         level: 1, times_played: 0 },
  { name: "Pair",             level: 1, times_played: 0 },
  { name: "High Card",        level: 1, times_played: 0 },
];

const initialState = {
  messages: [],
  gameState: null,
  handSettings: DEFAULT_HAND_SETTINGS,
  isLoading: false,
};

const init = () => ({ ...initialState, handSettings: loadHandSettings() });

function reducer(state, action) {
  switch (action.type) {
    case "ADD_USER_MESSAGE":
      return {
        ...state,
        messages: [
          ...state.messages,
          {
            id: action.id,
            role: "user",
            content: action.content,
            label: action.label,
            imagePreviews: action.imagePreviews,
          },
        ],
        isLoading: true,
      };

    case "START_ASSISTANT_MESSAGE":
      return {
        ...state,
        messages: [
          ...state.messages,
          { id: action.id, role: "assistant", content: "", streaming: true },
        ],
      };

    case "APPEND_TEXT":
      return {
        ...state,
        messages: state.messages.map((message) =>
          message.id === action.id
            ? { ...message, content: message.content + action.text }
            : message
        ),
      };

    case "FINISH_MESSAGE":
      return {
        ...state,
        messages: state.messages
          .map((message) => (message.id === action.id ? { ...message, streaming: false } : message))
          // A reply that never produced text (e.g. the request failed) leaves no empty bubble behind.
          .filter((message) => message.id !== action.id || message.content.trim().length > 0),
        isLoading: false,
      };

    case "SET_GAME_STATE": {
      // Merge BE hand structure with user's current level/times_played adjustments.
      // The BE always returns level:1 (CV doesn't detect planet levels), so we
      // preserve the user's current values and only adopt BE ordering/names.
      const backendHands = action.state?.sidebar?.hand_settings ?? [];
      const prevByName = Object.fromEntries(
        (state.handSettings ?? DEFAULT_HAND_SETTINGS).map((h) => [h.name, h])
      );
      const merged = backendHands.map((h) => ({
        name: h.name,
        level: prevByName[h.name]?.level ?? 1,
        times_played: prevByName[h.name]?.times_played ?? 0,
      }));
      return {
        ...state,
        gameState: action.state,
        handSettings: merged.length > 0 ? merged : state.handSettings,
      };
    }

    case "UPDATE_HAND_SETTING":
      return {
        ...state,
        handSettings: (state.handSettings ?? DEFAULT_HAND_SETTINGS).map((hand, i) => {
          if (i !== action.index) return hand;
          const min = action.field === "level" ? 1 : 0;
          const current = hand[action.field] ?? min;
          return { ...hand, [action.field]: Math.max(min, current + action.delta) };
        }),
      };

    case "ADD_SYSTEM_MESSAGE":
      return {
        ...state,
        messages: [
          ...state.messages,
          { id: action.id, role: "system", content: action.content, retry: action.retry, streaming: false },
        ],
        isLoading: false,
      };

    case "REMOVE_MESSAGES":
      return { ...state, messages: state.messages.filter((message) => !action.ids.includes(message.id)) };

    case "CLEAR":
      // Hand levels belong to the run, not the conversation, so they stay.
      return { ...initialState, handSettings: state.handSettings };

    default:
      return state;
  }
}

let idCounter = 0;
const uid = () => `msg_${++idCounter}_${Date.now()}`;

export function useChat() {
  const [state, dispatch] = useReducer(reducer, undefined, init);
  const abortRef = useRef(null);
  const activeReplyRef = useRef(null);

  useEffect(() => {
    try {
      localStorage.setItem(HANDS_KEY, JSON.stringify(state.handSettings));
    } catch {
      // Storage can be blocked; the levels still work for this visit.
    }
  }, [state.handSettings]);

  const buildHistoryPayload = useCallback((messages) => {
    return messages
      .filter((message) => {
        if (message.role !== "user" && message.role !== "assistant") return false;
        if (message.streaming) return false;
        return typeof message.content === "string" && message.content.trim().length > 0;
      })
      .map((message) => ({ role: message.role, content: message.content.trim() }))
      .slice(-12);
  }, []);

  const updateHandSetting = useCallback((index, field, delta) => {
    dispatch({ type: "UPDATE_HAND_SETTING", index, field, delta });
  }, []);

  const sendMessage = useCallback(
    (text, imageFiles = [], label, excludeIds = []) => {
      if (!text.trim() && imageFiles.length === 0) return;

      abortRef.current?.abort();

      const userMessageId = uid();
      const imagePreviews = imageFiles.map((file) => URL.createObjectURL(file));

      dispatch({
        type: "ADD_USER_MESSAGE",
        id: userMessageId,
        content: text,
        label,
        imagePreviews,
      });

      const assistantMessageId = uid();
      activeReplyRef.current = assistantMessageId;
      dispatch({ type: "START_ASSISTANT_MESSAGE", id: assistantMessageId });

      const history = buildHistoryPayload(state.messages.filter((message) => !excludeIds.includes(message.id)));

      abortRef.current = sendChatMessage(text, imageFiles, history, state.handSettings, state.gameState, {
        onState: (gameState) => dispatch({ type: "SET_GAME_STATE", state: gameState }),
        onText: (chunk) =>
          dispatch({ type: "APPEND_TEXT", id: assistantMessageId, text: chunk }),
        onDone: () => {
          dispatch({ type: "FINISH_MESSAGE", id: assistantMessageId });
          abortRef.current = null;
          activeReplyRef.current = null;
        },
        onError: (error) => {
          dispatch({ type: "FINISH_MESSAGE", id: assistantMessageId });
          dispatch({
            type: "ADD_SYSTEM_MESSAGE",
            id: uid(),
            content: describeError(error),
            retry: { text, files: imageFiles, label, userMessageId },
          });
          abortRef.current = null;
          activeReplyRef.current = null;
        },
      });
    },
    [buildHistoryPayload, state.messages, state.handSettings, state.gameState]
  );

  /** Stops the reply in progress and keeps whatever text has arrived. */
  const stop = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    if (activeReplyRef.current) {
      dispatch({ type: "FINISH_MESSAGE", id: activeReplyRef.current });
      activeReplyRef.current = null;
    }
  }, []);

  /** Sends a failed question again, replacing the failed attempt in the list. */
  const retry = useCallback(
    (systemMessage) => {
      const payload = systemMessage?.retry;
      if (!payload) return;
      const ids = [systemMessage.id, payload.userMessageId];
      dispatch({ type: "REMOVE_MESSAGES", ids });
      sendMessage(payload.text, payload.files, payload.label, ids);
    },
    [sendMessage]
  );

  const clearChat = useCallback(() => {
    abortRef.current?.abort();
    activeReplyRef.current = null;
    dispatch({ type: "CLEAR" });
  }, []);

  return {
    messages: state.messages,
    gameState: state.gameState,
    handSettings: state.handSettings,
    isLoading: state.isLoading,
    sendMessage,
    updateHandSetting,
    clearChat,
    stop,
    retry,
  };
}
