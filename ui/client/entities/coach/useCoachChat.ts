/**
 * SSE streaming hook for coach chat. Not a TanStack Query hook — chat is
 * stateful and streaming, which doesn't map to query/mutation semantics.
 *
 * Returns sendMessage + live state (messages, streaming flag, tool activity).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { config } from "@/shared/config";
import { browserTimeZone } from "@/shared/lib";
import { sessionToken } from "@/shared/session";
import { type ChatHistoryMessage, type ChatSSEEvent, fetchChatHistory } from "./api/coachApi";

// The shared resolver, not a second copy of it. The copy that used to live
// here read `VITE_API_URL || "http://localhost:7999"`, and `||` throws away
// the empty string that means "same origin" — so on a same-origin deployment
// the chat stream alone would have dialled the *browser's* port 7999 while
// every other call went to the right place.
const API_URL = config.apiBaseUrl;

/** The longest question the API takes, in characters (`MAX_QUESTION_LENGTH`, coach/chat.py). */
export const MAX_QUESTION_LENGTH = 4000;

export interface ChatMessage {
	id: string;
	role: "user" | "assistant";
	content: string;
	toolCalls?: Array<{ name: string; input: Record<string, unknown>; result?: string }>;
	/** Set on a reply that is a refusal or a failure rather than an answer. */
	failure?: ChatFailure;
}

/**
 * Why a reply is not an answer: the month's budget is spent, the assistant is
 * paused for everyone or not set up on this server, or anything else.
 */
export type ChatFailure = "budget" | "unavailable" | "error";

/**
 * Read a refusal's status and code, from the HTTP response or from the
 * stream's error event (which carries the status as `code`). A 429 is the
 * budget unless its code says otherwise: the stream's says nothing, and the
 * request limiter's is RATE_LIMITED.
 */
export function chatFailure(status: number | undefined, code?: string): ChatFailure {
	if (code === "BUDGET_EXCEEDED" || (status === 429 && code === undefined)) return "budget";
	// 503 COACH_NOT_CONFIGURED, 409 COACH_PAUSED.
	if (status === 503 || status === 409) return "unavailable";
	return "error";
}

/** The `detail` and `code` of the API's error envelope, if the body is one. */
function errorEnvelope(body: string): { detail?: string; code?: string } {
	try {
		const parsed: unknown = JSON.parse(body);
		if (parsed && typeof parsed === "object") {
			const { detail, code } = parsed as Record<string, unknown>;
			return {
				detail: typeof detail === "string" ? detail : undefined,
				code: typeof code === "string" ? code : undefined,
			};
		}
	} catch {
		// Not JSON: a proxy's page, or nothing.
	}
	return {};
}

/**
 * Turn raw chat-history rows into renderable messages, resuming only the most
 * recent conversation (the history endpoint can interleave threads when no
 * conversation_id is given). Tool calls aren't reconstructed for restored
 * history — past messages render as plain text bubbles.
 */
function restoreConversation(history: ChatHistoryMessage[]): {
	messages: ChatMessage[];
	conversationId: string | null;
} {
	if (history.length === 0) return { messages: [], conversationId: null };
	const lastConversationId = history[history.length - 1].conversation_id ?? null;
	const rows = lastConversationId
		? history.filter((m) => m.conversation_id === lastConversationId)
		: history;
	const messages: ChatMessage[] = rows
		.filter((m) => m.role === "user" || m.role === "assistant")
		.map((m, i) => ({
			id: `hist-${i}-${m.created_at}`,
			role: m.role as "user" | "assistant",
			content: m.content,
		}));
	return { messages, conversationId: lastConversationId };
}

interface CoachChatState {
	messages: ChatMessage[];
	streaming: boolean;
	conversationId: string | null;
	currentTool: string | null;
}

export function useCoachChat() {
	const [state, setState] = useState<CoachChatState>({
		messages: [],
		streaming: false,
		conversationId: null,
		currentTool: null,
	});
	const [loadingHistory, setLoadingHistory] = useState(true);
	const abortRef = useRef<AbortController | null>(null);
	const historyLoadedRef = useRef(false);
	// The person started over: a history still on its way is not put back.
	const startedOverRef = useRef(false);

	// Restore the most recent conversation once on mount so the thread survives
	// a reload/navigation instead of starting empty every time.
	useEffect(() => {
		if (historyLoadedRef.current) return;
		historyLoadedRef.current = true;
		let cancelled = false;
		(async () => {
			try {
				const history = await fetchChatHistory();
				if (cancelled || startedOverRef.current) return;
				const { messages, conversationId } = restoreConversation(history);
				if (messages.length > 0) {
					setState((prev) =>
						// Don't clobber a conversation the user already started before
						// history arrived.
						prev.messages.length > 0 ? prev : { ...prev, messages, conversationId },
					);
				}
			} catch {
				// Start fresh if history can't be loaded.
			} finally {
				if (!cancelled) setLoadingHistory(false);
			}
		})();
		return () => {
			cancelled = true;
		};
	}, []);

	const sendMessage = useCallback(
		async (text: string) => {
			const userMsg: ChatMessage = {
				id: `user-${Date.now()}`,
				role: "user",
				content: text,
			};

			setState((prev) => ({
				...prev,
				messages: [...prev.messages, userMsg],
				streaming: true,
				currentTool: null,
			}));

			const controller = new AbortController();
			abortRef.current = controller;

			const token = sessionToken();
			const body = JSON.stringify({
				message: text,
				conversation_id: state.conversationId,
			});

			try {
				// The coach's "today" and each day job's contract week are
				// the browser's day, as on the brief and the project page.
				const tz = encodeURIComponent(browserTimeZone());
				const res = await fetch(`${API_URL}/api/coach/chat?tz=${tz}`, {
					method: "POST",
					headers: {
						"Content-Type": "application/json",
						...(token ? { Authorization: `Bearer ${token}` } : {}),
					},
					body,
					signal: controller.signal,
				});

				if (!res.ok || !res.body) {
					const errText = await res.text().catch(() => "Chat failed");
					const { detail, code } = errorEnvelope(errText);
					setState((prev) => ({
						...prev,
						streaming: false,
						messages: [
							...prev.messages,
							{
								id: `err-${Date.now()}`,
								role: "assistant",
								// The API's sentence when it sent one, not its JSON.
								content: detail ?? `Error: ${errText}`,
								failure: chatFailure(res.status, code),
							},
						],
					}));
					return;
				}

				const reader = res.body.getReader();
				const decoder = new TextDecoder();
				let buffer = "";
				let assistantText = "";
				const toolCalls: ChatMessage["toolCalls"] = [];

				const assistantId = `asst-${Date.now()}`;

				while (true) {
					const { done, value } = await reader.read();
					if (done) break;

					buffer += decoder.decode(value, { stream: true });
					const lines = buffer.split("\n");
					buffer = lines.pop() ?? "";

					for (const line of lines) {
						if (!line.startsWith("data: ")) continue;
						const payload = line.slice(6).trim();
						if (payload === "[DONE]") continue;

						try {
							const event: ChatSSEEvent = JSON.parse(payload);

							if (event.type === "text" && event.text) {
								assistantText += event.text;
								setState((prev) => {
									const msgs = [...prev.messages];
									const existing = msgs.findIndex((m) => m.id === assistantId);
									const msg: ChatMessage = {
										id: assistantId,
										role: "assistant",
										content: assistantText,
										toolCalls: toolCalls.length > 0 ? [...toolCalls] : undefined,
									};
									if (existing >= 0) {
										msgs[existing] = msg;
									} else {
										msgs.push(msg);
									}
									return { ...prev, messages: msgs, currentTool: null };
								});
							}

							if (event.type === "tool_use" && event.name) {
								toolCalls.push({ name: event.name, input: event.input ?? {} });
								setState((prev) => ({ ...prev, currentTool: event.name ?? null }));
							}

							if (event.type === "tool_result" && event.name) {
								const tc = toolCalls.find((t) => t.name === event.name && !t.result);
								if (tc) tc.result = event.result;
								setState((prev) => ({ ...prev, currentTool: null }));
							}

							if (event.type === "error") {
								// A paragraph after what was already written; alone, no gap above it.
								const error = event.error ?? "Something went wrong.";
								assistantText = assistantText ? `${assistantText}\n\n${error}` : error;
								setState((prev) => {
									const msgs = [...prev.messages];
									const existing = msgs.findIndex((m) => m.id === assistantId);
									const msg: ChatMessage = {
										id: assistantId,
										role: "assistant",
										content: assistantText,
										failure: chatFailure(event.code),
									};
									if (existing >= 0) {
										msgs[existing] = msg;
									} else {
										msgs.push(msg);
									}
									return { ...prev, messages: msgs, streaming: false };
								});
							}

							if (event.type === "done" && event.conversation_id) {
								setState((prev) => ({
									...prev,
									conversationId: event.conversation_id ?? null,
									streaming: false,
								}));
							}
						} catch {
							// skip malformed events
						}
					}
				}

				setState((prev) => ({ ...prev, streaming: false }));
			} catch (err) {
				if ((err as Error).name !== "AbortError") {
					setState((prev) => ({
						...prev,
						streaming: false,
						messages: [
							...prev.messages,
							{
								id: `err-${Date.now()}`,
								role: "assistant",
								content: "Connection lost. Try again.",
								failure: "error",
							},
						],
					}));
				}
			}
		},
		[state.conversationId],
	);

	const stop = useCallback(() => {
		abortRef.current?.abort();
		setState((prev) => ({ ...prev, streaming: false, currentTool: null }));
	}, []);

	const reset = useCallback(() => {
		startedOverRef.current = true;
		abortRef.current?.abort();
		setState({
			messages: [],
			streaming: false,
			conversationId: null,
			currentTool: null,
		});
	}, []);

	return {
		messages: state.messages,
		streaming: state.streaming,
		conversationId: state.conversationId,
		currentTool: state.currentTool,
		loadingHistory,
		sendMessage,
		stop,
		reset,
	};
}
