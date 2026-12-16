/**
 * What this tab remembers of one request, told apart by its query string, which
 * is never the same twice (docs/mcp.md): how the person answered it, so that a
 * reload or the back button does not offer to answer it again, which the
 * assistant would refuse; and the choices they had made, when they leave for
 * a provider to confirm it's them.
 */
import type { AccessChoice } from "@/features/assistant-access";
import { sessionAccountId } from "@/shared/session";

export type Answer = "connect" | "cancel";

const ANSWERED = "beats_connect_answered";
const CHOICE = "beats_connect_choice";

export function rememberAnswer(query: string, answer: Answer): void {
	write(ANSWERED, { query, answer });
}

export function answerTo(query: string): Answer | null {
	const kept = read<{ query: string; answer: Answer }>(ANSWERED);
	return kept?.query === query ? kept.answer : null;
}

export function keepChoice(query: string, choice: AccessChoice): void {
	write(CHOICE, { query, choice, account: sessionAccountId() });
}

/** The choices kept for this request, once, and only for who made them. */
export function takeChoice(query: string): AccessChoice | null {
	const kept = read<{ query: string; choice: AccessChoice; account: string | null }>(CHOICE);
	sessionStorage.removeItem(CHOICE);
	return kept?.query === query && kept.account === sessionAccountId() ? kept.choice : null;
}

function write(key: string, value: unknown): void {
	sessionStorage.setItem(key, JSON.stringify(value));
}

function read<T>(key: string): T | null {
	try {
		return JSON.parse(sessionStorage.getItem(key) ?? "null");
	} catch {
		return null;
	}
}
