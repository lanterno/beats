import { Bot, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { del, describeError, get, post, type Schemas } from "@/shared/api";
import { APP_NAME, config, isLoopbackUrl, publicApiBase } from "@/shared/config";
import { browserTimeZone, cn, formatDateOnly } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { claudeCodeCommand, mcpServerUrl, tokenEnd } from "./assistantSetup";
import { CodeBlock } from "./CodeBlock";
import { FIELD, HEADING, HEADING_ICON, LABEL, LEAD, LIST, REMOVE, ROW } from "./styles";
import { SignInAgainNote, useFreshSignIn } from "./useFreshSignIn";

type McpToken = Schemas["McpTokenInfo"];
type McpTokenCreated = Schemas["McpTokenCreated"];
type Lifetime = Schemas["McpTokenCreate"]["lifetime_days"];

/** How long a new token works for, the API's three; 90 days unless picked otherwise. */
const LIFETIMES: readonly { days: Lifetime; label: string }[] = [
	{ days: 30, label: "30 days" },
	{ days: 90, label: "90 days" },
	{ days: 365, label: "A year" },
];

/**
 * Tokens for assistants outside LifePete, which read the person's figures
 * through the MCP server (docs/mcp.md). A token is shown once, at its making,
 * beside the two ways to use it; afterwards the list has its name and dates.
 *
 * Making one needs a sign-in from the last ten minutes. An older session is
 * asked to confirm it's the person, with a passkey, and the token is made
 * straight after; an account with no passkey signs in again through its
 * provider, which is all this section can tell it.
 */
export function AssistantsSection() {
	const [tokens, setTokens] = useState<McpToken[]>([]);
	const [name, setName] = useState("");
	const [creating, setCreating] = useState(false);
	const [made, setMade] = useState<McpTokenCreated | null>(null);
	const [revoking, setRevoking] = useState<string | null>(null);
	const [lifetime, setLifetime] = useState<Lifetime>(90);
	const { freshly, providerOnly, setProviderOnly, confirmDialog } = useFreshSignIn(
		"An assistant token can read your hours, so making one needs a recent sign-in. Use your passkey, and the token is made straight after.",
	);

	const load = useCallback(async () => {
		try {
			setTokens(await get<McpToken[]>("/api/account/mcp-tokens"));
		} catch {
			// The list is not critical; the section still offers a new token.
		}
	}, []);

	useEffect(() => {
		load();
	}, [load]);

	const handleCreate = async () => {
		if (!name.trim()) return;
		setCreating(true);
		try {
			const body = { name: name.trim(), lifetime_days: lifetime };
			const created = await freshly(() => post<McpTokenCreated>("/api/account/mcp-tokens", body));
			if (!created) return;
			setMade(created);
			setName("");
			setLifetime(90);
			setProviderOnly(false);
			await load();
		} catch (error) {
			toast.error(describeError(error, "Failed to make a token"));
		} finally {
			setCreating(false);
		}
	};

	const handleRevoke = async (id: string) => {
		setRevoking(id);
		try {
			await del(`/api/account/mcp-tokens/${id}`);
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
					MCP: your projects and sessions, today, your weeks against each goal, contract or plan, a
					day job's timesheets, vacation and days off, flow and focus, and your own requests and
					approvals in an organisation. It reads and never changes anything. What it reads goes to
					that assistant's provider, under your account there.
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
							<Button
								variant="secondary"
								size="sm"
								onClick={handleCreate}
								disabled={!name.trim() || creating}
							>
								<Plus />
								{creating ? "Making..." : "New token"}
							</Button>
						</div>
						<fieldset className="flex flex-wrap items-center gap-2">
							<legend className={cn(LABEL, "float-left mr-1")}>Works for</legend>
							{LIFETIMES.map((l) => (
								<button
									type="button"
									key={l.days}
									onClick={() => setLifetime(l.days)}
									aria-pressed={lifetime === l.days}
									className={cn(
										"px-3 py-1 rounded-full text-xs font-bold transition-colors",
										lifetime === l.days
											? "bg-accent text-accent-foreground"
											: "bg-secondary text-foreground hover:bg-sidebar-accent",
									)}
								>
									{l.label}
								</button>
							))}
						</fieldset>
						{providerOnly && <SignInAgainNote needs="Making a token" act="make the token" />}
					</div>
				)}

				{tokens.length > 0 && (
					<div className={LIST}>
						{tokens.map((t) => (
							<div key={t.id} className={ROW}>
								<span className="text-foreground font-bold truncate min-w-0">{t.name}</span>
								<span className="text-[11.5px] font-medium text-muted-foreground flex-1 truncate">
									{t.last_used_on ? `last used ${formatDateOnly(t.last_used_on)}` : "not used yet"}
									{` · expires ${formatDateOnly(t.expires_on)}`}
								</span>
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
			</Panel>
			{confirmDialog}
		</section>
	);
}
