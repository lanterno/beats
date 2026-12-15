/**
 * ConnectAssistantPage — `/connect-assistant`, where an assistant that wants to
 * sign in sends the person (docs/mcp.md). It says who asks and where the answer
 * goes, takes the same choices as a token made in Settings, and sends the
 * browser back with a yes or a no. Opening the page lets nobody in: that takes
 * the click.
 *
 * The assistant's name is its own claim, so the site it comes from is shown as
 * large. Everything here is the API's reading of the address, never this
 * page's.
 */
import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useRef, useState } from "react";
import { Link, useLocation } from "react-router";
import {
	AccessChoices,
	useAccessChoices,
	WHAT_IT_READS,
	WHERE_IT_GOES,
} from "@/features/assistant-access";
import { SignInAgainNote, useAuth, useFreshSignIn } from "@/features/auth";
import { ApiError, describeError, isUnreachable, waitingFor } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { Button, Panel } from "@/shared/ui";
import {
	approveRequest,
	type CheckedRequest,
	canOpen,
	checkRequest,
	declineRequest,
} from "./authorization";
import { type Answer, answerTo, keepChoice, rememberAnswer, takeChoice } from "./memory";
import { LABEL, LEAD, LINKISH, TITLE } from "./styles";
import { useInView } from "./useInView";

const SETTINGS = "/settings?tab=integrations";

/** Refusals that no second try changes. */
const FINAL = new Set(["OAUTH_REQUEST_INVALID", "OAUTH_REDIRECT_REFUSED", "OAUTH_NOT_SERVED"]);

export default function ConnectAssistantPage() {
	const { search } = useLocation();
	return (
		<div className="max-w-xl mx-auto px-4 sm:px-6 py-10">
			{/* For a crawler that runs the page; the hosting says it in a header. */}
			<meta name="robots" content="noindex" />
			<RequestIn key={search} query={search} />
		</div>
	);
}

function RequestIn({ query }: { query: string }) {
	const [answered, setAnswered] = useState(() => answerTo(query));
	const request = useQuery({
		queryKey: ["connect-assistant", query],
		queryFn: () => checkRequest(query),
		enabled: answered === null,
		staleTime: Number.POSITIVE_INFINITY,
		retry: (count, error) => count < 2 && isUnreachable(error),
	});

	if (answered) return <Answered answer={answered} />;
	const waiting = waitingFor(request);
	if (waiting === "failed") {
		return <Refused error={request.error} onRetry={() => request.refetch()} />;
	}
	if (waiting || !request.data) {
		return (
			<Panel role="status" padding="px-6 py-[22px]">
				<p className="text-sm font-medium text-muted-foreground">
					{waiting === "unreachable" ? "Can't reach the server. Trying again…" : "Loading…"}
				</p>
			</Panel>
		);
	}
	if (request.data.error) return <SentBack request={request.data} error={request.data.error} />;
	return (
		<Consent
			request={request.data}
			query={query}
			onAnswered={(answer, redirectTo) => {
				rememberAnswer(query, answer);
				setAnswered(answer);
				// In place of this page, so that Back goes to where the person came from.
				window.location.replace(redirectTo);
			}}
		/>
	);
}

function Consent({
	request,
	query,
	onAnswered,
}: {
	request: CheckedRequest;
	query: string;
	onAnswered: (answer: Answer, redirectTo: string) => void;
}) {
	const { user } = useAuth();
	const [kept] = useState(() => takeChoice(query));
	const choices = useAccessChoices(kept);
	const { freshly, providerOnly, confirmDialog } = useFreshSignIn(
		"A connected assistant can read your hours, so connecting one needs a recent sign-in. Use your passkey, and it's connected straight after.",
	);
	const inView = useInView();
	const sent = useRef(false);
	const [sending, setSending] = useState<Answer | null>(null);
	const [failure, setFailure] = useState<unknown>(null);

	// Held by the ref and not by `sending`, which a second click can come before.
	// Once answered it stays held: the browser is on its way out.
	const send = async (answer: Answer, call: () => Promise<string | null>) => {
		if (sent.current) return;
		sent.current = true;
		setSending(answer);
		setFailure(null);
		try {
			const redirectTo = await call();
			if (redirectTo) {
				onAnswered(answer, redirectTo);
				return;
			}
		} catch (error) {
			setFailure(error);
			if (error instanceof ApiError && error.code === "MCP_TOKEN_PROJECT_NOT_FOUND") {
				choices.projects.refetch();
			}
		}
		sent.current = false;
		setSending(null);
	};

	const { access } = choices;
	const connect = () => {
		if (access) send("connect", () => freshly(() => approveRequest(query, access)));
	};
	const cancel = () => send("cancel", () => declineRequest(query));

	return (
		<Panel padding="px-6 py-[22px]" className="space-y-5">
			<div className="space-y-1">
				<h1 className={TITLE}>
					{request.client_name} wants to connect to your {APP_NAME}
				</h1>
				{user && <p className={LEAD}>You're signed in as {user.email}.</p>}
			</div>

			<div className="space-y-2">
				<dl className="grid gap-4 sm:grid-cols-2">
					<Fact label="It calls itself" value={request.client_name} />
					<Fact label="It comes from" value={request.client_domain} />
				</dl>
				<p className={LEAD}>
					Any assistant can take any name. Where it comes from is what to go by.
				</p>
			</div>

			<div className={LEAD}>
				<p>
					When you've answered, you go{" "}
					<span className="font-bold text-foreground">
						{request.redirect_is_local
							? "to an app on this computer"
							: `${request.redirect_host === request.client_domain ? "back to" : "on to"} ${request.redirect_host}`}
					</span>
					.
				</p>
				{request.redirect_is_local && (
					<p className="mt-1 font-bold text-foreground">
						Only an app you just started should be asking. If you didn't start one, cancel.
					</p>
				)}
			</div>

			<p className={LEAD}>
				It will read {WHAT_IT_READS}. {WHERE_IT_GOES}
			</p>

			<div className="space-y-3">
				<AccessChoices choices={choices} asked={request.scopes} />
			</div>

			{providerOnly && (
				<SignInAgainNote
					needs="Connecting an assistant"
					act="connect the assistant"
					beforeLeaving={() => keepChoice(query, choices.choice)}
				/>
			)}
			{failure !== null && (
				<div role="alert" className="space-y-1">
					<p className="text-[13px] font-bold text-destructive-ink">
						{isUnreachable(failure)
							? "The server couldn't be reached. Try again."
							: describeError(failure, "That did not work. Try again.")}
					</p>
					{failure instanceof ApiError && failure.code === "MCP_TOKEN_LIMIT" && (
						<Link to={SETTINGS} className={LINKISH}>
							Your assistants
						</Link>
					)}
				</div>
			)}
			<div className="space-y-2">
				<div className="flex flex-wrap gap-2">
					<Button onClick={connect} disabled={sending !== null || !access || !inView}>
						{sending === "connect" ? "Connecting…" : "Connect"}
					</Button>
					<Button variant="secondary" onClick={cancel} disabled={sending !== null}>
						{sending === "cancel" ? "Cancelling…" : "Cancel"}
					</Button>
				</div>
				<p className={LEAD}>You can end it in Settings whenever you like.</p>
			</div>
			{confirmDialog}
		</Panel>
	);
}

function Fact({ label, value }: { label: string; value: string }) {
	return (
		<div className="min-w-0">
			<dt className={LABEL}>{label}</dt>
			<dd className="font-heading text-[17px] font-extrabold text-foreground break-words">
				{value}
			</dd>
		</div>
	);
}

/** Nothing to go back to: who asks, or where the answer would go, is what is wrong. */
function Refused({ error, onRetry }: { error: unknown; onRetry: () => void }) {
	const code = error instanceof ApiError ? error.code : undefined;
	// An API older than signing in has no such route, and no words for it.
	const older = error instanceof ApiError && error.isNotFound() && code !== "OAUTH_NOT_SERVED";
	return (
		<Message
			title="This assistant can't be connected"
			detail={
				older
					? "Connecting by signing in isn't available here yet. Use a token from Settings."
					: describeError(error, "The server refused it.")
			}
		>
			{!older && !(code && FINAL.has(code)) && (
				<Button variant="outline" size="sm" onClick={onRetry}>
					Try again
				</Button>
			)}
			<Home />
		</Message>
	);
}

/** The request is wrong in a way its assistant has to be told, and only it can put right. */
function SentBack({ request, error }: { request: CheckedRequest; error: string }) {
	const to = request.redirect_to;
	return (
		<Message
			title={`${request.client_name} can't be connected`}
			detail={`Its request is one ${APP_NAME} can't answer: ${error}. It comes from ${request.client_domain}.`}
		>
			{to && canOpen(to) && (
				<Button variant="outline" size="sm" onClick={() => window.location.replace(to)}>
					{request.redirect_is_local ? "Tell the app" : `Go back to ${request.redirect_host}`}
				</Button>
			)}
			<Home />
		</Message>
	);
}

/** Answered, in this tab: what is left to see if the assistant's page did not take its place. */
function Answered({ answer }: { answer: Answer }) {
	return answer === "connect" ? (
		<Message
			role="status"
			title="Go back to the assistant"
			detail="You said yes, and it finishes connecting on its side. Settings lists it once it has. If it says it isn't connected, start again from there."
		>
			<Link to={SETTINGS} className={LINKISH}>
				Your assistants
			</Link>
		</Message>
	) : (
		<Message
			role="status"
			title="Not connected"
			detail="You said no, so the assistant reads nothing. To connect it after all, start again from there."
		>
			<Home />
		</Message>
	);
}

function Message({
	role = "alert",
	title,
	detail,
	children,
}: {
	role?: "alert" | "status";
	title: string;
	detail: string;
	children: ReactNode;
}) {
	return (
		<Panel role={role} padding="px-6 py-[22px]" className="space-y-3">
			<h1 className={TITLE}>{title}</h1>
			<p className={LEAD}>{detail}</p>
			<div className="flex flex-wrap items-center gap-3">{children}</div>
		</Panel>
	);
}

function Home() {
	return (
		<Link to="/app" className={LINKISH}>
			Go to Today
		</Link>
	);
}
