import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, ChevronDown, ChevronRight, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { assistantsQuery, WHAT_IT_READS, WHERE_IT_GOES } from "@/features/assistant-access";
import type { ApiMcpToken, ApiMcpTokenCreated } from "@/shared/api";
import { APP_NAME, config } from "@/shared/config";
import { cn, formatDateOnly } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { TokenReach } from "./AssistantReach";
import { fetchSignInAddress } from "./assistantSetup";
import { describeConnection, revokeToken } from "./assistantTokens";
import { NotesLeftBehind } from "./NotesLeftBehind";
import { RecentChanges } from "./RecentChanges";
import { SignInWay } from "./SignInWay";
import { HEADING, HEADING_ICON, LEAD, LINKISH, LIST, REMOVE, ROW } from "./styles";
import { TokenForm } from "./TokenForm";
import { WaitingRequests } from "./WaitingRequests";

/**
 * Assistants outside LifePete, which read the person's figures through the MCP
 * server (docs/mcp.md), and start and stop their timer, leave notes or ask for
 * changes to their hours if they let it. One is connected by signing in, where
 * this deployment offers it, or with a token made here, for a client that
 * cannot. The list has both, with how each is connected, its dates and what it
 * may do. What assistants wait for the person to approve, and what they changed,
 * are listed under it.
 */
export function AssistantsSection() {
	const [made, setMade] = useState<ApiMcpTokenCreated | null>(null);
	const [tokenOpen, setTokenOpen] = useState(false);
	const [revoking, setRevoking] = useState<string | null>(null);
	const cache = useQueryClient();
	const signIn = useQuery({
		queryKey: ["assistant-sign-in"],
		queryFn: fetchSignInAddress,
		staleTime: 5 * 60_000,
	});
	// Read again on coming back to the tab: an assistant that signs in does it
	// on another page, and often from another app. A list that cannot be read is
	// not shown, and the section still connects another.
	const { data: tokens = [], refetch } = useQuery({
		...assistantsQuery(),
		staleTime: 0,
		refetchOnWindowFocus: true,
	});

	const handleRevoke = async (token: ApiMcpToken) => {
		setRevoking(token.id);
		try {
			await revokeToken(token.id);
			cache.setQueryData(assistantsQuery().queryKey, (prev) =>
				prev?.filter((t) => t.id !== token.id),
			);
			if (made?.id === token.id) setMade(null);
			toast.success("Access revoked");
		} catch {
			toast.error("Failed to revoke access");
		} finally {
			setRevoking(null);
		}
	};

	const address = signIn.data ?? null;

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Bot className={HEADING_ICON} />
				Assistants
			</h2>
			<Panel padding="p-5" className="space-y-4">
				<p className={LEAD}>
					Let an assistant you already use, such as Claude, read your {APP_NAME} figures through
					MCP: {WHAT_IT_READS}. It changes nothing, unless you let it start and stop your timer,
					leave notes, or ask to change your hours. {WHERE_IT_GOES}
				</p>

				{config.docsUrl && (
					<a
						href={`${config.docsUrl}/connect-an-assistant.html`}
						target="_blank"
						rel="noreferrer"
						className={LINKISH}
					>
						Step by step, also for other assistants
					</a>
				)}

				{address && <SignInWay address={address} />}
				{/* Nothing until it is known which of the two comes first. */}
				{!signIn.isPending && (
					<div className="space-y-3">
						{address && (
							<button
								type="button"
								onClick={() => setTokenOpen(!tokenOpen)}
								aria-expanded={tokenOpen}
								aria-controls="assistant-token"
								className={cn(LINKISH, "inline-flex items-center gap-1")}
							>
								{tokenOpen ? (
									<ChevronDown className="w-3.5 h-3.5" aria-hidden />
								) : (
									<ChevronRight className="w-3.5 h-3.5" aria-hidden />
								)}
								Use a token, for an assistant that can't sign in
							</button>
						)}
						{/* Hidden, not removed: a token is shown once, and folding this must not lose it. */}
						<div id="assistant-token" hidden={address !== null && !tokenOpen}>
							<TokenForm
								made={made}
								setMade={setMade}
								onAnswered={refetch}
								canSignIn={address !== null}
							/>
						</div>
					</div>
				)}

				{tokens.length > 0 && (
					<ul aria-label="Connected assistants" className={LIST}>
						{tokens.map((t) => (
							<li key={t.id} className={ROW}>
								<div className="min-w-0 flex-1">
									<p className="text-foreground font-bold break-words">{t.name}</p>
									<p className="text-[11.5px] font-medium text-muted-foreground break-words">
										{describeConnection(t)} ·{" "}
										{t.last_used_on
											? `last used ${formatDateOnly(t.last_used_on)}`
											: "not used yet"}
										{t.expires_on && ` · expires ${formatDateOnly(t.expires_on)}`}
									</p>
									<TokenReach token={t} />
								</div>
								<button
									type="button"
									onClick={() => handleRevoke(t)}
									disabled={revoking === t.id}
									className={REMOVE}
									aria-label={`Revoke access for ${t.name}`}
									title="Revoke"
								>
									<Trash2 className="w-3 h-3" aria-hidden />
								</button>
							</li>
						))}
					</ul>
				)}

				<WaitingRequests />
				<RecentChanges />
				<NotesLeftBehind />
			</Panel>
		</section>
	);
}
