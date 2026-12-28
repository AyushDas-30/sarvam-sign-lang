import type { TokenItem } from "../types/api";

export interface ClientBufferState {
  tokens: TokenItem[];
  seenEventIds: string[];
  revision: number;
  targetLang: string;
}

export function createInitialBuffer(defaultTargetLang = "od-IN"): ClientBufferState {
  return {
    tokens: [],
    seenEventIds: [],
    revision: 0,
    targetLang: defaultTargetLang,
  };
}

export function appendToken(
  state: ClientBufferState,
  gloss: string,
  options: { eventId?: string; source?: "manual" | "camera"; uncertain?: boolean } = {},
): ClientBufferState {
  const cleaned = gloss.trim();
  if (!cleaned || state.tokens.length >= 50) return state;

  const source = options.source ?? "manual";
  if (options.eventId && state.seenEventIds.includes(options.eventId)) {
    return state;
  }

  const nextRev = state.revision + 1;
  const eventId = options.eventId ?? `${source}-${nextRev}-${state.tokens.length + 1}-${Date.now()}`;
  const token: TokenItem = { event_id: eventId, gloss: cleaned, source };
  if (source === "camera" && options.uncertain) token.uncertain = true;
  return {
    ...state,
    tokens: [...state.tokens, token],
    seenEventIds: options.eventId ? [...state.seenEventIds, options.eventId] : state.seenEventIds,
    revision: nextRev,
  };
}

export function removeTokenAt(state: ClientBufferState, index: number): ClientBufferState {
  if (index < 0 || index >= state.tokens.length) return state;
  return {
    ...state,
    tokens: state.tokens.filter((_, i) => i !== index),
    revision: state.revision + 1,
  };
}

export function replaceTokenAt(
  state: ClientBufferState,
  index: number,
  gloss: string,
): ClientBufferState {
  const cleaned = gloss.trim();
  if (index < 0 || index >= state.tokens.length || !cleaned) return state;
  if (state.tokens[index].gloss === cleaned) return state;
  const nextTokens = state.tokens.map((item, i) =>
    i === index ? { ...item, gloss: cleaned, source: "manual" as const, uncertain: false } : item,
  );
  return {
    ...state,
    tokens: nextTokens,
    revision: state.revision + 1,
  };
}

export function confirmToken(state: ClientBufferState, eventId: string): ClientBufferState {
  if (!state.tokens.some((item) => item.event_id === eventId && item.uncertain)) return state;
  return {
    ...state,
    tokens: state.tokens.map((item) => item.event_id === eventId ? { ...item, uncertain: false } : item),
    revision: state.revision + 1,
  };
}

// Only event IDs actually delivered to this browser and explicitly resolved
// (confirmed, replaced, or removed) may clear pending server review state.
export function resolvedCameraEventIds(state: ClientBufferState): string[] {
  const pending = new Set(state.tokens.filter((token) => token.uncertain).map((token) => token.event_id));
  return state.seenEventIds.filter((id) => !pending.has(id));
}

export function moveToken(
  state: ClientBufferState,
  fromIndex: number,
  toIndex: number,
): ClientBufferState {
  if (
    fromIndex < 0 ||
    fromIndex >= state.tokens.length ||
    toIndex < 0 ||
    toIndex >= state.tokens.length ||
    fromIndex === toIndex
  ) {
    return state;
  }
  const nextTokens = [...state.tokens];
  const [moved] = nextTokens.splice(fromIndex, 1);
  nextTokens.splice(toIndex, 0, moved);
  return {
    ...state,
    tokens: nextTokens,
    revision: state.revision + 1,
  };
}

export function undoLastToken(state: ClientBufferState): ClientBufferState {
  if (state.tokens.length === 0) return state;
  return {
    ...state,
    tokens: state.tokens.slice(0, -1),
    revision: state.revision + 1,
  };
}

export function clearTokens(state: ClientBufferState): ClientBufferState {
  if (state.tokens.length === 0) return state;
  return {
    ...state,
    tokens: [],
    revision: state.revision + 1,
  };
}

export function setBufferTargetLang(
  state: ClientBufferState,
  targetLang: string,
): ClientBufferState {
  if (targetLang === state.targetLang) return state;
  return {
    ...state,
    targetLang,
    revision: state.revision + 1,
  };
}

export function setTokensFromGlosses(
  state: ClientBufferState,
  glosses: string[],
  targetLang?: string,
): ClientBufferState {
  const nextLang = targetLang ?? state.targetLang;
  const nextRev = state.revision + 1;
  const cleaned = glosses.map((g) => g.trim()).filter(Boolean);
  return {
    ...state,
    targetLang: nextLang,
    revision: nextRev,
    tokens: cleaned.map((gloss, idx) => ({
      event_id: `manual-${nextRev}-${idx}`,
      gloss,
      source: "manual" as const,
    })),
  };
}
