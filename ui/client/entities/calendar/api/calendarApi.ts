import type { CalendarStatus } from "@/shared/api";
import { CalendarStatusSchema, del, get, parseApiResponse, post } from "@/shared/api";

export async function fetchCalendarAuthUrl(): Promise<string> {
	const data = await get<{ url: string }>("/api/calendar/auth-url");
	return data.url;
}

/** `callback` is what Google sent back (`useOAuthCallback`). */
export async function connectCalendar(callback: string): Promise<void> {
	await post<void>(`/api/calendar/connect?${callback}`);
}

export async function disconnectCalendar(): Promise<void> {
	await del<void>("/api/calendar/disconnect");
}

export async function fetchCalendarStatus(): Promise<CalendarStatus> {
	const data = await get<unknown>("/api/calendar/status");
	return parseApiResponse(CalendarStatusSchema, data);
}
