import type { ChatMessage } from "@/entities/coach";
import type { PeteMood } from "@/shared/ui";

/**
 * Pete's face beside one of his replies (roadmaps/pete.md, the mood table):
 * asleep when the month's budget is spent or he is paused or not set up,
 * worried when the reply failed, thinking while it is still streaming, and
 * happy once it is done.
 */
export function replyMood(message: ChatMessage, streaming: boolean): PeteMood {
	switch (message.failure) {
		case "budget":
		case "unavailable":
			return "sleepy";
		case "error":
			return "worried";
	}
	return streaming ? "thinking" : "happy";
}
