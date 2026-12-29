/**
 * A typed name as part of a file's name: "Acme AG" → "acme-ag". Letters and
 * digits of any script stay; a name with none of either reads as `fallback`.
 */
export function fileSlug(name: string, fallback: string): string {
	const kept = name
		.toLowerCase()
		.replace(/[^\p{L}\p{N}]+/gu, "-")
		.replace(/^-+|-+$/g, "");
	return kept || fallback;
}
