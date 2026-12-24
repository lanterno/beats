/**
 * Coach page — AI chat with streaming + tool-use visualization.
 */

import { Brain, Loader2, RotateCcw, Send, Wrench } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
	type ChatMessage,
	MAX_QUESTION_LENGTH,
	useCoachChat,
	useCoachStatus,
} from "@/entities/coach";
import { ASSISTANT_NAME } from "@/shared/config";
import { cn } from "@/shared/lib";
import { Button, Panel, Pete } from "@/shared/ui";
import { CoachMemoryDialog } from "./CoachMemoryDialog";
import { replyMood } from "./replyMood";

export default function Coach() {
	const { configured } = useCoachStatus();
	if (configured === false) return <CoachNotSetUp />;
	return <CoachChat />;
}

/** The page on a server without an Anthropic API key: the coach's routes
 * answer 503 COACH_NOT_CONFIGURED, so nothing here would work. The nav
 * leaves the page out; this is for a bookmark or a typed URL. */
function CoachNotSetUp() {
	return (
		<div className="max-w-3xl mx-auto px-6 py-6">
			<header className="flex items-center gap-2 mb-4">
				<Pete mood="sleepy" size={28} />
				<h1 className="font-heading text-[22px] font-extrabold tracking-[-0.01em] text-foreground">
					{ASSISTANT_NAME}
				</h1>
			</header>
			<Panel role="status" padding="px-6 py-[22px]">
				<p className="font-heading text-lg font-extrabold text-foreground">
					{ASSISTANT_NAME} isn't set up on this server.
				</p>
				<p className="mt-1 text-[12.5px] text-muted-foreground font-medium leading-normal">
					It needs an Anthropic API key (<code className="font-code">ANTHROPIC_API_KEY</code>) on
					the API. Everything else works without it.
				</p>
			</Panel>
		</div>
	);
}

function CoachChat() {
	const { messages, streaming, currentTool, loadingHistory, sendMessage, stop, reset } =
		useCoachChat();
	const [input, setInput] = useState("");
	const [memoryOpen, setMemoryOpen] = useState(false);
	const bottomRef = useRef<HTMLDivElement>(null);
	const inputRef = useRef<HTMLTextAreaElement>(null);
	const lastRole = messages[messages.length - 1]?.role;
	// Characters over what a question may have, if any, an emoji counted as one like the API does.
	// Such a question is kept, not cut.
	const tooMany = Math.max(0, [...input.trim()].length - MAX_QUESTION_LENGTH);

	const handleSend = useCallback(() => {
		const text = input.trim();
		if (!text || tooMany || streaming) return;
		setInput("");
		sendMessage(text);
	}, [input, tooMany, streaming, sendMessage]);

	const handleKeyDown = useCallback(
		(e: React.KeyboardEvent) => {
			// The Enter that takes a word from an input method is not one that sends. Safari has
			// ended the composition by then, and marks the key with 229 alone.
			const composing = e.nativeEvent.isComposing || e.keyCode === 229;
			if (e.key === "Enter" && !e.shiftKey && !composing) {
				e.preventDefault();
				handleSend();
			}
		},
		[handleSend],
	);

	// messages.length and currentTool are *trigger* deps: they drive when the
	// scroll-to-bottom fires but aren't read inside the effect body. Removing
	// them breaks auto-scroll on a new message or tool.
	// biome-ignore lint/correctness/useExhaustiveDependencies: trigger deps, as above
	useEffect(() => {
		bottomRef.current?.scrollIntoView({ behavior: "smooth" });
	}, [messages.length, currentTool]);

	useEffect(() => {
		inputRef.current?.focus();
	}, []);

	return (
		<div className="max-w-3xl mx-auto px-6 py-6 flex flex-col h-[calc(100vh-3rem)]">
			{/* Header */}
			<header className="flex items-center gap-2 mb-4">
				<Pete size={28} />
				<h1 className="font-heading text-[22px] font-extrabold tracking-[-0.01em] text-foreground">
					{ASSISTANT_NAME}
				</h1>
				<div className="ml-auto flex items-center gap-2">
					<button
						type="button"
						onClick={() => setMemoryOpen(true)}
						className={HEADER_BUTTON}
						title={`${ASSISTANT_NAME}'s memory`}
					>
						<Brain className="w-4 h-4" />
					</button>
					{messages.length > 0 && (
						<button
							type="button"
							onClick={reset}
							className={HEADER_BUTTON}
							title="New conversation"
						>
							<RotateCcw className="w-4 h-4" />
						</button>
					)}
				</div>
			</header>

			{/* Messages — one panel, so the conversation reads on either hour's sky. */}
			<Panel padding="p-4 sm:p-5" className="flex-1 min-h-0 overflow-y-auto space-y-3">
				{loadingHistory && messages.length === 0 && (
					<div className="flex justify-center mt-20 text-muted-foreground">
						<Loader2 className="w-5 h-5 animate-spin" />
					</div>
				)}

				{!loadingHistory && messages.length === 0 && !streaming && (
					<div className="text-center text-muted-foreground mt-12 space-y-2">
						<Pete crop="figure" size={112} className="mx-auto mb-4" />
						<p className="text-sm font-medium text-foreground">
							Hi, I'm {ASSISTANT_NAME}, an AI. Ask me anything about your work.
						</p>
						<p className="text-xs text-muted-foreground">
							I can look up your sessions, projects, patterns, and scores. I can be wrong.
						</p>
					</div>
				)}

				{messages.map((msg, i) => (
					<MessageBubble
						key={msg.id}
						message={msg}
						streaming={streaming && i === messages.length - 1}
					/>
				))}

				{/* Before the reply's first word Pete is already at it: his face, thinking,
				    where the reply will appear. */}
				{streaming && lastRole !== "assistant" && (
					<div className="flex items-center gap-2.5">
						<Pete mood="thinking" size={AVATAR} bob />
						<span className="text-[12.5px] font-medium text-muted-foreground">
							{currentTool ? `Looking up ${currentTool}…` : "Thinking…"}
						</span>
					</div>
				)}

				{currentTool && lastRole === "assistant" && (
					// pl-10: under the reply, past Pete's face (AVATAR and the gap).
					<div className="flex items-center gap-2 text-[12.5px] font-medium text-muted-foreground py-1 pl-10">
						<Wrench className="w-3 h-3 animate-pulse" />
						Looking up {currentTool}…
					</div>
				)}

				<div ref={bottomRef} />
			</Panel>

			{/* Input */}
			<Panel padding="p-2" className="mt-3">
				<div className="flex items-end gap-2">
					<textarea
						ref={inputRef}
						value={input}
						onChange={(e) => setInput(e.target.value)}
						onKeyDown={handleKeyDown}
						placeholder={`Ask ${ASSISTANT_NAME}…`}
						aria-invalid={tooMany ? true : undefined}
						aria-describedby={tooMany ? "question-too-long" : "assistant-is-ai"}
						rows={1}
						className={cn(
							"flex-1 min-w-0 resize-none rounded-[1.25rem] bg-secondary px-3.5 py-2.5",
							// Five lines, or it could only be shortened through a slit of one.
							tooMany > 0 && "field-sizing-content max-h-32",
							"text-sm text-foreground placeholder:text-muted-foreground",
							"focus:outline-hidden focus:ring-[3px] focus:ring-accent",
						)}
					/>
					{streaming ? (
						<Button
							size="icon"
							variant="secondary"
							onClick={stop}
							className="shrink-0"
							title="Stop"
						>
							<Loader2 className="w-4 h-4 animate-spin" />
						</Button>
					) : (
						<Button
							size="icon"
							onClick={handleSend}
							disabled={!input.trim() || tooMany > 0}
							className="shrink-0"
							title="Send"
						>
							<Send className="w-4 h-4" />
						</Button>
					)}
				</div>
				{tooMany > 0 && (
					<p id="question-too-long" className="px-3.5 pt-1.5 text-xs text-destructive-ink">
						{/* Said once when it appears; the count beside it moves with every key. */}
						<span role="alert">
							At most {MAX_QUESTION_LENGTH.toLocaleString("en-US")} characters.
						</span>{" "}
						This is {tooMany.toLocaleString("en-US")} too many.
					</p>
				)}
				<p id="assistant-is-ai" className="px-3.5 pt-1.5 pb-0.5 text-xs text-muted-foreground">
					{ASSISTANT_NAME} is an AI and can be wrong. Check what matters.
				</p>
			</Panel>
			<CoachMemoryDialog
				open={memoryOpen}
				onClose={() => setMemoryOpen(false)}
				onAllDeleted={reset}
			/>
		</div>
	);
}

/** A round control on the sky: the panel with ink on it (the mockup's `.hdr .chip`). */
const HEADER_BUTTON =
	"grid place-items-center w-9 h-9 rounded-full bg-card text-muted-foreground shadow-soft hover:text-foreground transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

/** Pete's face beside his replies, in px. */
const AVATAR = 30;

/** `streaming`: this is the reply still being written. */
function MessageBubble({ message, streaming }: { message: ChatMessage; streaming: boolean }) {
	const isUser = message.role === "user";
	const live = streaming && !isUser;

	return (
		<div className={cn("flex items-start gap-2.5", isUser ? "justify-end" : "justify-start")}>
			{/* mt-1.5: his face level with the reply's first line. */}
			{!isUser && (
				<Pete mood={replyMood(message, live)} size={AVATAR} bob={live} className="mt-1.5" />
			)}
			<div
				className={cn(
					"max-w-[85%] rounded-[1.25rem] px-4 py-2.5 text-sm leading-relaxed text-foreground",
					// Yours on the heavier wash, the coach's on the lighter one.
					isUser ? "bg-sidebar-accent" : "bg-secondary",
				)}
			>
				<div className="whitespace-pre-wrap wrap-anywhere">{message.content}</div>

				{message.toolCalls && message.toolCalls.length > 0 && (
					<div className="mt-2 space-y-1 border-t border-border pt-2">
						{message.toolCalls.map((tc, i) => (
							<div
								key={`${tc.name}-${i}`}
								className="flex items-center gap-1.5 text-[11.5px] font-medium text-muted-foreground"
							>
								<Wrench className="w-3 h-3" />
								<span>{tc.name}</span>
								{tc.result && <span className="truncate max-w-[200px]">→ {tc.result}</span>}
							</div>
						))}
					</div>
				)}
			</div>
		</div>
	);
}
