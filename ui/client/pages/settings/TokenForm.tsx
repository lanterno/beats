import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { AccessChoices, rememberOwnAssistant, useAccessChoices } from "@/features/assistant-access";
import { SignInAgainNote, useFreshSignIn } from "@/features/auth";
import { ApiError, type ApiMcpTokenCreated, describeError } from "@/shared/api";
import { config, isLoopbackUrl, publicApiBase } from "@/shared/config";
import { browserTimeZone, cn, formatDateOnly } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { TokenReach } from "./AssistantReach";
import { claudeCodeCommand, exampleInstructions, mcpServerUrl, tokenEnd } from "./assistantSetup";
import { makeToken } from "./assistantTokens";
import { CodeBlock } from "./CodeBlock";
import { CloudCannotReach } from "./SignInWay";
import { FIELD, LABEL, LEAD } from "./styles";

/**
 * Making a token for an assistant that cannot sign in. It is shown once, at its
 * making, beside the two ways to use it; `made` is the one on show.
 *
 * Making one needs a sign-in from the last ten minutes. An older session is
 * asked to confirm it's the person, with a passkey, and the token is made
 * straight after; an account with no passkey signs in again through its
 * provider, which is all this form can tell it.
 */
export function TokenForm({
	made,
	setMade,
	onAnswered,
	canSignIn,
}: {
	made: ApiMcpTokenCreated | null;
	setMade: (made: ApiMcpTokenCreated | null) => void;
	/** Once the API has answered, made or not: the list may have one more. */
	onAnswered: () => Promise<unknown>;
	canSignIn: boolean;
}) {
	const [name, setName] = useState("");
	const [creating, setCreating] = useState(false);
	const choices = useAccessChoices();
	const { freshly, providerOnly, setProviderOnly, confirmDialog } = useFreshSignIn(
		"An assistant token can read your hours, so making one needs a recent sign-in. Use your passkey, and the token is made straight after.",
	);
	const ready = name.trim() !== "" && !creating && choices.access !== null;

	const handleCreate = async () => {
		const { access } = choices;
		if (!ready || !access) return;
		setCreating(true);
		try {
			const created = await freshly(() => makeToken({ name: name.trim(), ...access }));
			if (!created) return;
			rememberOwnAssistant(created.id);
			setMade(created);
			setName("");
			choices.reset();
			setProviderOnly(false);
			await onAnswered();
		} catch (error) {
			toast.error(describeError(error, "Failed to make a token"));
			if (error instanceof ApiError && error.code === "MCP_TOKEN_PROJECT_NOT_FOUND") {
				choices.projects.refetch();
			}
			// A token that is not what was asked for and could not be revoked is on
			// the list, for the person to revoke.
			await onAnswered();
		} finally {
			setCreating(false);
		}
	};

	if (made) return <MadeToken made={made} onDone={() => setMade(null)} canSignIn={canSignIn} />;

	return (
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
			<AccessChoices choices={choices} />
			{providerOnly && <SignInAgainNote needs="Making a token" act="make the token" />}
			{confirmDialog}
		</div>
	);
}

/** The token, this once, and how to hand it over. */
function MadeToken({
	made,
	onDone,
	canSignIn,
}: {
	made: ApiMcpTokenCreated;
	onDone: () => void;
	canSignIn: boolean;
}) {
	const ends = tokenEnd(made);
	const example = exampleInstructions(made);
	const api = publicApiBase(config.apiBaseUrl, window.location.origin);
	const url = mcpServerUrl(api, browserTimeZone());
	return (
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
				{isLoopbackUrl(api) ? (
					<CloudCannotReach address={api} />
				) : (
					<p>
						In Claude, open Customize → Connectors, choose Add custom connector, paste the server
						URL, pick <span className="font-bold text-foreground">API key</span> as the sign-in,
						send it as <span className="font-bold text-foreground">Authorization: Bearer</span>, and
						paste the token. Add it for yourself only: whoever shares that connector would read your
						hours.
						{canSignIn &&
							" For an organisation, connect by signing in, where each member is asked."}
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
			<Button variant="secondary" size="sm" onClick={onDone}>
				Done
			</Button>
		</div>
	);
}
