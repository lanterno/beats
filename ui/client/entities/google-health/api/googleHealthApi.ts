import { del, get, post, put, type Schemas } from "@/shared/api";

export type GoogleHealthStatus = Schemas["GoogleHealthStatus"];
export type BodyDay = Schemas["BiometricDayResponse"];

export async function fetchGoogleHealthAuthUrl(assistantReads: boolean): Promise<string> {
	const data = await get<{ url: string }>(
		`/api/google-health/auth-url?assistant_reads=${assistantReads}`,
	);
	return data.url;
}

export function fetchGoogleHealthStatus(): Promise<GoogleHealthStatus> {
	return get("/api/google-health/status");
}

/** `callback` is what Google sent back (`useOAuthCallback`). */
export async function connectGoogleHealth(callback: string): Promise<void> {
	await post(`/api/google-health/connect?${callback}`);
}

export async function setAssistantReads(allowed: boolean): Promise<void> {
	await put("/api/google-health/assistant", { allowed });
}

export function disconnectGoogleHealth(
	figures: "keep" | "delete",
): Promise<Schemas["Disconnected"]> {
	return del(`/api/google-health?figures=${figures}`);
}

/** The days from Google Health between two dates, oldest first. */
export async function fetchBodyDays(start: string, end: string): Promise<BodyDay[]> {
	const days = await get<BodyDay[]>(`/api/biometrics/?start=${start}&end=${end}`);
	return days.filter((day) => day.source === "google_health");
}
