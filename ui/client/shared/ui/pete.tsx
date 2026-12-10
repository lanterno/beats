/**
 * Pete, the assistant, as drawn by `scripts/gen_pete.py` into `public/pete/`
 * (roadmaps/pete.md, *The character*): the whole figure or the head alone, in
 * one of five moods. The mood says what Pete is doing, so a caller picks it
 * from state, never for variety.
 *
 * Decorative unless given a `label`: beside his name or his words, the art
 * adds nothing a screen reader needs.
 */

import { cn } from "@/shared/lib";

export type PeteMood = "happy" | "thinking" | "joy" | "worried" | "sleepy";

/** `figure`: the whole clock, arms and feet. `avatar`: the head, square. */
export type PeteCrop = "figure" | "avatar";

/** The figure's viewBox is 216 × 226; the avatar's is square. */
const FIGURE_HEIGHT_PER_WIDTH = 226 / 216;

interface PeteProps {
	mood?: PeteMood;
	crop?: PeteCrop;
	/** Width in px; the height follows the crop. Left out, `className` sizes it. */
	size?: number;
	/** Alt text, for where Pete's face carries meaning on its own. */
	label?: string;
	/** A gentle bob, for while Pete is working; still under reduced motion. */
	bob?: boolean;
	className?: string;
}

export function Pete({
	mood = "happy",
	crop = "avatar",
	size,
	label,
	bob = false,
	className,
}: PeteProps) {
	const file = crop === "figure" ? "pete" : "avatar";
	const height =
		size === undefined
			? undefined
			: Math.round(crop === "figure" ? size * FIGURE_HEIGHT_PER_WIDTH : size);
	return (
		<img
			src={`/pete/${file}-${mood}.svg`}
			width={size}
			height={height}
			alt={label ?? ""}
			aria-hidden={label ? undefined : true}
			draggable={false}
			className={cn("select-none shrink-0", bob && "pete-bob", className)}
		/>
	);
}
