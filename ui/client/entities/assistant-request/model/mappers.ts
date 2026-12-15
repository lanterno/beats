import type { ApiAssistantRequest } from "@/shared/api";
import { addIsoDays } from "@/shared/lib";
import type { AssistantRequest, ChangeAsked } from "./types";

export function toAssistantRequest(api: ApiAssistantRequest): AssistantRequest {
	return {
		id: api.id,
		assistant: api.assistant,
		clientDomain: api.client_domain ?? undefined,
		change: toChange(api),
		state: api.state,
		written: api.written.length,
		decidedAt: api.decided_at ?? undefined,
		expiresAt: api.expires_at,
	};
}

function toChange({ session, days_off, plan }: ApiAssistantRequest): ChangeAsked {
	if (session) {
		return {
			kind: "session",
			projectIds: [session.project_id],
			start: session.start,
			end: session.end,
			overlaps: (session.overlaps ?? []).map((o) => ({
				id: o.id,
				projectId: o.project_id,
				start: o.start,
				end: o.end ?? undefined,
			})),
		};
	}
	if (days_off) {
		return {
			kind: "days-off",
			projectIds: [days_off.project_id],
			days: days_off.days,
			someLeftOut: addIsoDays(days_off.start, days_off.days.length - 1) !== days_off.end,
			type: days_off.type,
			halfDay: days_off.half_day,
		};
	}
	if (plan) {
		return {
			kind: "plan",
			projectIds: plan.targets.map((t) => t.project_id),
			weekOf: plan.week_of,
			targets: plan.targets.map((t) => ({
				projectId: t.project_id,
				hours: t.hours,
				hoursNow: t.hours_now ?? undefined,
			})),
		};
	}
	return { kind: "unknown", projectIds: [] };
}
