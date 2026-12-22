/** The web app's ten, in its order (`ui/client/entities/project/model/colors.ts`). */
export const PROJECT_COLORS = [
	"#4E93E3", // Blue
	"#48B48C", // Jade
	"#D98B5F", // Terracotta
	"#DE6C78", // Rose
	"#9A7BDD", // Violet
	"#C97BC4", // Orchid
	"#46B3C7", // Teal
	"#7A8CA0", // Slate
	"#6E7FCF", // Indigo
	"#8FB04A", // Olive
] as const;

/** The colour the web app gives a project that has none of its own. */
export function assignColor(projectId: string): string {
	let hash = 0;
	for (const char of projectId) hash += char.charCodeAt(0);
	return PROJECT_COLORS[hash % PROJECT_COLORS.length] ?? PROJECT_COLORS[0];
}

/** The first colour used least often, so new projects look different. */
export function nextColor(used: string[]): string {
	const count = (color: string) => used.filter((c) => c === color).length;
	return PROJECT_COLORS.reduce((best, color) => (count(color) < count(best) ? color : best));
}
