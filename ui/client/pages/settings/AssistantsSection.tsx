import { Bot, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { useProjects, visibleProjects } from "@/entities/project";
import { ApiError, type ApiMcpToken, type ApiMcpTokenCreated, describeError } from "@/shared/api";
import { APP_NAME, config, isLoopbackUrl, publicApiBase } from "@/shared/config";
import { browserTimeZone, cn, formatDateOnly } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { ChoicePill, ProjectChecklist, TokenReach } from "./AssistantReach";
import { claudeCodeCommand, exampleInstructions, mcpServerUrl, tokenEnd } from "./assistantSetup";
import { type Change, fetchTokens, type Lifetime, makeToken, revokeToken } from "./assistantTokens";
import { CodeBlock } from "./CodeBlock";
import { NotesLeftBehind } from "./NotesLeftBehind";
import { RecentChanges } from "./RecentChanges";
import { FIELD, HEADING, HEADING_ICON, LABEL, LEAD, LIST, REMOVE, ROW } from "./styles";
import { SignInAgainNote, useFreshSignIn } from "./useFreshSignIn";
import { WaitingRequests } from "./WaitingRequests";

/** How long a new token works for, the API's three; 90 days unless picked otherwise. */
const LIFETIMES: readonly { days: Lifetime; label: string }[] = [
	{ days: 30, label: "30 days" },
	{ days: 90, label: "90 days" },
	{ days: 365, label: "A year" },
];

/**
 * Tokens for assistants outside LifePete, which read the person's figures
 * through the MCP server (docs/mcp.md), and start and stop their timer, leave
 * notes or ask for changes to their hours if they let it. A token is shown
 * once, at its making, beside the two ways to use it; afterwards the list has
 * its name, its dates and what it may do: read every project or the ones picked
 * when it was made, and change what it was let. What assistants wait for the
 * person to approve, and what they changed, are listed under it.
 *
 * Making one needs a sign-in from the last ten minutes. An older session is
 * asked to confirm it's the person, with a passkey, and the token is made
 * straight after; an account with no passkey signs in again through its
 * provider, which is all this section can tell it.
 */
export function AssistantsSection() {
	const [tokens, setTokens] = useState<ApiMcpToken[]>([]);
	const [name, setName] = useState("");
	const [creating, setCreating] = useState(false);
	const [made, setMade] = useState<ApiMcpTokenCreated | null>(null);
	const [revoking, setRevoking] = useState<string | null>(null);
	const [lifetime, setLifetime] = useState<Lifetime>(90);
	const [changes, setChanges] = useState<readonly Change[]>([]);
	const [limited, setLimited] = useState(false);
	const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
	const projects = useProjects();
	const { freshly, providerOnly, setProviderOnly, confirmDialog } = useFreshSignIn(
		"An assistant token can read your hours, so making one needs a recent sign-in. Use your passkey, and the token is made straight after.",
	);

	const load = useCallback(async () => {
		try {
			setTokens(await fetchTokens());
		} catch {
			// The list is not critical; the section still offers a new token.
		}
	}, []);

	useEffect(() => {
		load();
	}, [load]);

	// Only what is on the list: a project archived since it was ticked is not sent.
	const chosen = visibleProjects(projects.data).filter((p) => picked.has(p.id));
	const ready = name.trim() !== "" && !creating && (!limited || chosen.length > 0);

	const toggle = (id: string) =>
		setPicked((prev) => {
			const next = new Set(prev);
			if (!next.delete(id)) next.add(id);
			return next;
		});

	const toggleChange = (change: Change) =>
		setChanges((prev) =>
			prev.includes(change) ? prev.filter((c) => c !== change) : [...prev, change],
		);

	const handleCreate = async () => {
		if (!ready) return;
		setCreating(true);
		const projectIds = limited ? chosen.map((p) => p.id) : null;
		try {
			const created = await freshly(() =>
				makeToken({ name: name.trim(), lifetime, projectIds, changes }),
			);
			if (!created) return;
			setMade(created);
			setName("");
			setLifetime(90);
			setChanges([]);
			setLimited(false);
			setPicked(new Set());
			setProviderOnly(false);
			await load();
		} catch (error) {
			toast.error(describeError(error, "Failed to make a token"));
			if (error instanceof ApiError && error.code === "MCP_TOKEN_PROJECT_NOT_FOUND") {
				projects.refetch();
			}
			// A token that is not what was asked for and could not be revoked is on
			// the list, for the person to revoke.
			await load();
		} finally {
			setCreating(false);
		}
	};

	const handleRevoke = async (id: string) => {
		setRevoking(id);
		try {
			await revokeToken(id);
			setTokens((prev) => prev.filter((t) => t.id !== id));
			if (made?.id === id) setMade(null);
			toast.success("Token revoked");
		} catch {
			toast.error("Failed to revoke token");
		} finally {
			setRevoking(null);
		}
	};

	const ends = made && tokenEnd(made);
	const example = made && exampleInstructions(made);
	const api = publicApiBase(config.apiBaseUrl, window.location.origin);
	const url = mcpServerUrl(api, browserTimeZone());
	// claude.ai calls the server from Anthropic's cloud, which cannot reach a
	// loopback API; Claude Code on this machine can.
	const cloudCanReach = !isLoopbackUrl(api);

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Bot className={HEADING_ICON} />
				Assistants
			</h2>
			<Panel padding="p-5" className="space-y-4">
				<p className={LEAD}>
					Let an assistant you already use, such as Claude, read your {APP_NAME} figures through
					MCP: your projects and sessions, the notes assistants left on them, today, your weeks
					against each goal, contract or plan, a day job's timesheets, vacation and days off, flow
					and focus, and your own requests and approvals in an organisation. It changes nothing,
					unless you let it start and stop your timer, leave notes, or ask to change your hours.
					What it reads goes to that assistant's provider, under your account there.
				</p>

				{made ? (
					<div className="space-y-3">
						<p className="text-[12.5px] font-bold text-foreground">
							Copy the token for {made.name} now. It is not shown again.
						</p>
						<p className={LEAD}>
							{ends &&
								`It stops working on ${formatDateOnly(ends.day)}${ends.orIdle ? ", or once unused for 90 days" : ""}. `}
							Revoke it here whenever you like.
						</p>
						<TokenReach token={made} />
						<CodeBlock label="Token" code={made.token} />
						<CodeBlock label="Server URL" code={url} />
						<CodeBlock label="Claude Code" code={claudeCodeCommand(url, made.token)} />
						<div className={LEAD}>
							<p className={cn(LABEL, "mb-1")}>Claude (web and desktop)</p>
							{cloudCanReach ? (
								<p>
									In Claude, open Customize → Connectors, choose Add custom connector, paste the
									server URL, pick <span className="font-bold text-foreground">API key</span> as the
									sign-in, send it as{" "}
									<span className="font-bold text-foreground">Authorization: Bearer</span>, and
									paste the token. Add it for yourself, not for a whole organisation: the token
									reads your hours.
								</p>
							) : (
								<p>
									Claude's connectors call from Anthropic's cloud, which can't reach{" "}
									{new URL(api).host}. Use Claude Code on this machine, or {APP_NAME} at a public
									address.
								</p>
							)}
						</div>
						{example && (
							<div className="space-y-1.5">
								<CodeBlock
									label="For its own instructions, such as Claude Code's CLAUDE.md"
									code={example}
									prose
								/>
								<p className={LEAD}>Only an example: what it does, and when, is yours to decide.</p>
							</div>
						)}
						<Button variant="secondary" size="sm" onClick={() => setMade(null)}>
							Done
						</Button>
					</div>
				) : (
					<div className="space-y-3">
						<div className="flex gap-2">
							<input
								type="text"
								value={name}
								maxLength={60}
								onChange={(e) => setName(e.target.value)}
								onKeyDown={(e) => e.key === "Enter" && handleCreate()}
								placeholder="Which assistant? e.g. Claude Code"
								aria-label="Assistant name"
								className={`${FIELD} flex-1`}
							/>
							<Button variant="secondary" size="sm" onClick={handleCreate} disabled={!ready}>
								<Plus />
								{creating ? "Making..." : "New token"}
							</Button>
						</div>
						<fieldset className="flex flex-wrap items-center gap-2">
							<legend className={cn(LABEL, "float-left mr-1")}>Works for</legend>
							{LIFETIMES.map((l) => (
								<ChoicePill
									key={l.days}
									label={l.label}
									chosen={lifetime === l.days}
									onChoose={() => setLifetime(l.days)}
								/>
							))}
						</fieldset>
						<fieldset className="flex flex-wrap items-center gap-2">
							<legend className={cn(LABEL, "float-left mr-1")}>Also let it</legend>
							<ChoicePill
								label="Start and stop my timer"
								chosen={changes.includes("write:timer")}
								onChoose={() => toggleChange("write:timer")}
							/>
							<ChoicePill
								label="Leave notes"
								chosen={changes.includes("write:notes")}
								onChoose={() => toggleChange("write:notes")}
							/>
							<ChoicePill
								label="Ask to change my hours"
								chosen={changes.includes("write:time")}
								onChoose={() => toggleChange("write:time")}
							/>
							<div className={cn(LEAD, "basis-full space-y-1")}>
								{changes.length === 0 && <p>With all three off, it only reads.</p>}
								{changes.includes("write:notes") && (
									<p>
										Its notes are for you and for the assistant that works there next. You can
										delete any of them.
									</p>
								)}
								{changes.includes("write:time") && (
									<p>
										It can ask to add a past session, a day off or a week's targets. Nothing is
										written until you approve it here.
									</p>
								)}
								{changes.length === 1 && changes[0] === "write:timer" && (
									<p>It can't change anything else.</p>
								)}
							</div>
						</fieldset>
						<fieldset className="flex flex-wrap items-center gap-2">
							<legend className={cn(LABEL, "float-left mr-1")}>On</legend>
							<ChoicePill
								label="Every project"
								chosen={!limited}
								onChoose={() => setLimited(false)}
							/>
							<ChoicePill label="Only some" chosen={limited} onChoose={() => setLimited(true)} />
						</fieldset>
						{limited && (
							<div className="space-y-2">
								<p className={LEAD}>
									It can't see your focus, score, patterns or nudges, which take in all your work.
								</p>
								<ProjectChecklist
									projects={projects.data}
									failed={projects.isError}
									picked={picked}
									onToggle={toggle}
								/>
							</div>
						)}
						{providerOnly && <SignInAgainNote needs="Making a token" act="make the token" />}
					</div>
				)}

				{tokens.length > 0 && (
					<div className={LIST}>
						{tokens.map((t) => (
							<div key={t.id} className={ROW}>
								<div className="min-w-0 flex-1">
									<div className="flex items-center gap-2">
										<span className="text-foreground font-bold truncate min-w-0">{t.name}</span>
										<span className="text-[11.5px] font-medium text-muted-foreground flex-1 truncate">
											{t.last_used_on
												? `last used ${formatDateOnly(t.last_used_on)}`
												: "not used yet"}
											{t.expires_on && ` · expires ${formatDateOnly(t.expires_on)}`}
										</span>
									</div>
									<TokenReach token={t} />
								</div>
								<button
									type="button"
									onClick={() => handleRevoke(t.id)}
									disabled={revoking === t.id}
									className={REMOVE}
									aria-label={`Revoke the token for ${t.name}`}
									title="Revoke"
								>
									<Trash2 className="w-3 h-3" aria-hidden />
								</button>
							</div>
						))}
					</div>
				)}

				<WaitingRequests />
				<RecentChanges />
				<NotesLeftBehind />
			</Panel>
			{confirmDialog}
		</section>
	);
}
