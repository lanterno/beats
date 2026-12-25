import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileCode, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { apiKeysQuery, makeApiKey, revokeApiKey } from "@/features/api-keys";
import { LifetimeChoice, ProjectsChoice, useAccessChoices } from "@/features/assistant-access";
import { rememberOwn, useFreshSignIn } from "@/features/auth";
import { ApiError, type ApiKey, type ApiKeyCreated, describeError } from "@/shared/api";
import { APP_NAME, config, publicApiBase } from "@/shared/config";
import { browserTimeZone, formatDateOnly } from "@/shared/lib";
import { Button, CodeBlock, Panel } from "@/shared/ui";
import { ProjectsReach } from "./AssistantReach";
import { tokenEnd } from "./assistantSetup";
import { FIELD, HEADING, HEADING_ICON, LEAD, LINKISH, LIST, REMOVE, ROW } from "./styles";

/**
 * Keys for scripts of the person's own, which read their figures through the
 * public API and change nothing (docs/public-api.md). One is shown once, as it
 * is made. An API older than keys shows no section.
 */
export function ApiKeysSection() {
	const [made, setMade] = useState<ApiKeyCreated | null>(null);
	const [revoking, setRevoking] = useState<string | null>(null);
	const cache = useQueryClient();
	const { data: keys, refetch } = useQuery({ ...apiKeysQuery(), staleTime: 0 });

	if (keys === null) return null;

	const handleRevoke = async (key: ApiKey) => {
		setRevoking(key.id);
		try {
			await revokeApiKey(key.id);
			cache.setQueryData(apiKeysQuery().queryKey, (prev) => prev?.filter((k) => k.id !== key.id));
			if (made?.id === key.id) setMade(null);
			toast.success("Key revoked");
		} catch {
			toast.error("Failed to revoke the key");
		} finally {
			setRevoking(null);
		}
	};

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<FileCode className={HEADING_ICON} />
				API keys
			</h2>
			<Panel padding="p-5" className="space-y-4">
				<p className={LEAD}>
					Let a script, a spreadsheet or a display of your own read your {APP_NAME} figures: your
					projects and sessions with their notes, whether a timer runs, your weeks, plans, vacation
					and days off, a day job's timesheets, what each client owes, your rates and billing
					budgets. A key changes nothing. Whoever has it can read what you give it.
				</p>
				{config.docsUrl && (
					<p>
						<a
							href={`${config.docsUrl}/api.html`}
							target="_blank"
							rel="noreferrer"
							className={LINKISH}
						>
							What a script can ask for
						</a>
					</p>
				)}

				{made ? (
					<MadeKey made={made} onDone={() => setMade(null)} />
				) : (
					<KeyForm onMade={setMade} onAnswered={refetch} />
				)}

				{keys && keys.length > 0 && (
					<ul aria-label="Your API keys" className={LIST}>
						{keys.map((k) => (
							<li key={k.id} className={ROW}>
								<div className="min-w-0 flex-1">
									<p className="text-foreground font-bold break-words">{k.name}</p>
									<p className="text-[11.5px] font-medium text-muted-foreground break-words">
										{k.last_used_on
											? `Last used ${formatDateOnly(k.last_used_on)}`
											: "Not used yet"}
										{` · expires ${formatDateOnly(k.expires_on)}`}
									</p>
									<p className="text-[11.5px] font-medium text-muted-foreground break-words">
										<ProjectsReach projectIds={k.project_ids} />
									</p>
								</div>
								<button
									type="button"
									onClick={() => handleRevoke(k)}
									disabled={revoking === k.id}
									className={REMOVE}
									aria-label={`Revoke the key ${k.name}`}
									title="Revoke"
								>
									<Trash2 className="w-3 h-3" aria-hidden />
								</button>
							</li>
						))}
					</ul>
				)}
			</Panel>
		</section>
	);
}

/** Its name, its projects and how long: a key has nothing else to choose. */
function KeyForm({
	onMade,
	onAnswered,
}: {
	onMade: (made: ApiKeyCreated) => void;
	onAnswered: () => Promise<unknown>;
}) {
	const [name, setName] = useState("");
	const [creating, setCreating] = useState(false);
	const choices = useAccessChoices();
	const { freshly, confirmDialog } = useFreshSignIn(
		"An API key can read your hours, so making one needs a recent sign-in.",
	);
	const ready = name.trim() !== "" && !creating && choices.access !== null;

	const handleCreate = async () => {
		const { access } = choices;
		if (!ready || !access) return;
		setCreating(true);
		try {
			const made = await freshly(() =>
				makeApiKey({
					name: name.trim(),
					lifetime_days: access.lifetime,
					project_ids: access.projectIds,
					tz: browserTimeZone(),
				}),
			);
			if (!made) return;
			rememberOwn("key", made.id);
			onMade(made);
			await onAnswered();
		} catch (error) {
			toast.error(describeError(error, "Failed to make a key"));
			if (error instanceof ApiError && error.code === "MCP_TOKEN_PROJECT_NOT_FOUND") {
				choices.projects.refetch();
			}
		} finally {
			setCreating(false);
		}
	};

	return (
		<div className="space-y-3">
			<div className="flex gap-2">
				<input
					type="text"
					value={name}
					maxLength={60}
					onChange={(e) => setName(e.target.value)}
					onKeyDown={(e) => e.key === "Enter" && handleCreate()}
					placeholder="What for? e.g. Spreadsheet"
					aria-label="Key name"
					className={`${FIELD} flex-1`}
				/>
				<Button variant="secondary" size="sm" onClick={handleCreate} disabled={!ready}>
					<Plus />
					{creating ? "Making..." : "New key"}
				</Button>
			</div>
			<ProjectsChoice choices={choices} />
			<LifetimeChoice choices={choices} />
			{confirmDialog}
		</div>
	);
}

/** The key, this once, and a first call to try it with. */
function MadeKey({ made, onDone }: { made: ApiKeyCreated; onDone: () => void }) {
	const ends = tokenEnd(made);
	const api = publicApiBase(config.apiBaseUrl, window.location.origin).replace(/\/+$/, "");
	return (
		<div className="space-y-3">
			<p className="text-[12.5px] font-bold text-foreground">
				Copy the key for {made.name} now. It is not shown again.
			</p>
			<p className={LEAD}>
				{ends &&
					`It stops working on ${formatDateOnly(ends.day)}${ends.orIdle ? ", or once unused for 90 days" : ""}. `}
				Revoke it here whenever you like.
			</p>
			<CodeBlock label="Key" code={made.key} />
			<CodeBlock
				label="Your week, in a terminal"
				code={`curl "${api}/api/v1/week" -H "Authorization: Bearer ${made.key}"`}
			/>
			<Button variant="secondary" size="sm" onClick={onDone}>
				Done
			</Button>
		</div>
	);
}
