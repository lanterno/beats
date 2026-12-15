import { APP_NAME, isLoopbackUrl } from "@/shared/config";
import { cn } from "@/shared/lib";
import { claudeCodeSignInCommand } from "./assistantSetup";
import { CodeBlock } from "./CodeBlock";
import { LABEL, LEAD } from "./styles";

/**
 * How an assistant is connected by signing in: it is given an address and no
 * secret, and sends the person to the page where they choose what it may do
 * (`pages/connect-assistant`).
 */
export function SignInWay({ address }: { address: string }) {
	return (
		<div className="space-y-3">
			<p className={LEAD}>
				Give the assistant this address. It then opens {APP_NAME} in your browser to ask, and you
				choose there what it may read and do. There is no token to copy.
			</p>
			<CodeBlock label="Address" code={address} />
			<div className={LEAD}>
				<p className={cn(LABEL, "mb-1")}>Claude (web and desktop)</p>
				{isLoopbackUrl(address) ? (
					<CloudCannotReach address={address} />
				) : (
					<>
						<p>
							In Claude, open Customize → Connectors, choose Add, then{" "}
							<Name>Add custom connector</Name>, and paste the address. Keep the sign-in it detects,
							add it, and choose <Name>Connect</Name>.
						</p>
						<p className="mt-1.5">
							On a Team or Enterprise plan an owner adds it once, in the organisation's settings.
							Each member then connects and signs in as themselves, so nobody reads anybody else's
							hours.
						</p>
					</>
				)}
			</div>
			<CodeBlock label="Claude Code" code={claudeCodeSignInCommand(address)} />
			<p className={LEAD}>
				Then type <span className="font-code text-foreground">/mcp</span> in Claude Code, choose
				lifepete, and sign in.
			</p>
		</div>
	);
}

function Name({ children }: { children: string }) {
	return <span className="font-bold text-foreground">{children}</span>;
}

/**
 * claude.ai calls the server from Anthropic's cloud, which cannot reach a
 * loopback API; Claude Code on this machine can.
 */
export function CloudCannotReach({ address }: { address: string }) {
	return (
		<p>
			Claude's connectors call from Anthropic's cloud, which can't reach {new URL(address).host}.
			Use Claude Code on this machine, or {APP_NAME} at a public address.
		</p>
	);
}
