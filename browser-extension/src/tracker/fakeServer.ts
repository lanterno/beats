/**
 * A small LifePete for the tests: the routes a connected browser uses, with the
 * API's rules that the extension leans on. What the real API answers is checked
 * against the real API, in e2e/account.spec.ts.
 */
import { API_URL } from "../config.ts";

interface Row {
	id: string;
	project_id: string;
	start: string;
	end: string | null;
}

export function fakeServer() {
	const projects = [
		{ id: "p1", name: "Writing", color: "#111111", organisation: null as { name: string } | null },
		{ id: "org", name: "Acme", color: null, organisation: { name: "Acme GmbH" } },
	];
	const beats: Row[] = [];
	const seen = new Set<string>();
	const calls: string[] = [];
	const server = {
		projects,
		beats,
		calls,
		/** Answers before the routes do, once each: a status, or "offline", or
		 * "lost": the request lands and its answer does not. */
		next: [] as ("offline" | "lost" | { status: number; code: string; retryAfter?: number })[],
		revoked: false,
		fetch: (async (input: string | URL | Request, init?: RequestInit) => {
			const url = new URL(String(input));
			const line = `${init?.method} ${url.pathname}`;
			if (url.origin !== API_URL) throw new Error(`asked ${url.origin}`);
			calls.push(line);
			const upset = server.next.shift();
			if (upset === "offline") throw new TypeError("Failed to fetch");
			if (upset && upset !== "lost") {
				return Response.json(
					{ detail: upset.code, code: upset.code },
					{ status: upset.status, headers: { "Retry-After": String(upset.retryAfter ?? "") } },
				);
			}
			const answer = route(line, JSON.parse(String(init?.body ?? "null")), init);
			if (upset === "lost") throw new TypeError("Failed to fetch");
			return answer;
		}) as typeof fetch,
	};

	const no = (status: number, code: string) =>
		Response.json({ detail: `refused: ${code}`, code }, { status });

	function route(line: string, body: Record<string, unknown>, init?: RequestInit): Response {
		if (server.revoked) return no(403, "DEVICE_REVOKED");
		const running = beats.find((b) => b.end === null);
		const started = line.match(/^POST \/api\/projects\/(.+)\/start$/);
		if (started?.[1]) {
			if (running) return no(409, "TIMER_ALREADY_RUNNING");
			const row = {
				id: `b${beats.length}`,
				project_id: started[1],
				start: String(body.time),
				end: null,
			};
			beats.push(row);
			return Response.json(row);
		}
		switch (line) {
			case "GET /api/projects/":
				return Response.json(projects);
			case "POST /api/projects/": {
				const made = {
					id: `made${projects.length}`,
					name: String(body.name),
					color: (body.color as string) ?? null,
					organisation: null,
				};
				projects.push(made as (typeof projects)[number]);
				return Response.json(made, { status: 201 });
			}
			case "GET /api/timer/status":
				return Response.json(
					running
						? {
								isBeating: true,
								project: projects.find((p) => p.id === running.project_id),
								since: running.start,
							}
						: { isBeating: false, last_beat: beats.at(-1) },
				);
			case "POST /api/projects/stop": {
				const expected = body.expected as Row;
				if (!running) return no(400, "NO_ACTIVE_TIMER");
				if (expected.project_id !== running.project_id || expected.start !== running.start) {
					return no(409, "TIMER_CHANGED");
				}
				running.end = String(body.time);
				return Response.json(running);
			}
			case "POST /api/beats/": {
				const id = new Headers(init?.headers).get("X-Client-Id") ?? "";
				if (!seen.has(id)) beats.push({ id, ...(body as Omit<Row, "id">) });
				seen.add(id);
				return Response.json({}, { status: 201 });
			}
			case "GET /api/beats/":
				return Response.json(beats);
			case "GET /api/analytics/heatmap":
				return Response.json([]);
		}
		return no(404, "NOT_FOUND");
	}

	return server;
}
