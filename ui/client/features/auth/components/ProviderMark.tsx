/**
 * The mark of a provider somebody signs in with, beside its name on the button: people
 * find the one they use by its logo before they read. Decorative, since the button says
 * the name. A provider a deployment adds that has no mark here gets none.
 *
 * Google's "G" is `google-g.png` beside this file, Google's own drawing and not a copy of
 * it: the icon of their sign-in assets (signin-assets.zip, Light, no text, pill), its circle
 * taken out, rendered by Chromium at 80 px on nothing. Their file paints the gradient with
 * HTML inside the SVG, which not every browser draws in an image, so a picture of it goes
 * everywhere. Their guidelines ask for it unchanged, at 20 px. It is imported, so the build
 * names it by its contents: a CDN that kept an older answer for a fixed address can't serve
 * that one.
 * GitHub's is Primer's `mark-github-16`, in black by day and white at dusk, as GitHub asks.
 * Microsoft's is its four squares.
 */
import googleG from "./google-g.png";

export function ProviderMark({ id }: { id: string }) {
	if (id === "google") {
		return <img src={googleG} alt="" width={20} height={20} className="size-5 shrink-0" />;
	}
	if (id === "github") {
		return (
			<svg
				viewBox="0 0 16 16"
				aria-hidden="true"
				focusable="false"
				className="text-black in-data-[theme=dusk]:text-white"
				fill="currentColor"
			>
				<path d="M6.766 11.328c-2.063-.25-3.516-1.734-3.516-3.656 0-.781.281-1.625.75-2.188-.203-.515-.172-1.609.063-2.062.625-.078 1.468.25 1.968.703.594-.187 1.219-.281 1.985-.281.765 0 1.39.094 1.953.265.484-.437 1.344-.765 1.969-.687.218.422.25 1.515.046 2.047.5.593.766 1.39.766 2.203 0 1.922-1.453 3.375-3.547 3.64.531.344.89 1.094.89 1.954v1.625c0 .468.391.734.86.547C13.781 14.359 16 11.53 16 8.03 16 3.61 12.406 0 7.984 0 3.563 0 0 3.61 0 8.031a7.88 7.88 0 0 0 5.172 7.422c.422.156.828-.125.828-.547v-1.25c-.219.094-.5.156-.75.156-1.031 0-1.64-.562-2.078-1.609-.172-.422-.36-.672-.719-.719-.187-.015-.25-.093-.25-.187 0-.188.313-.328.625-.328.453 0 .844.281 1.25.86.313.452.64.655 1.031.655s.641-.14 1-.5c.266-.265.47-.5.657-.656" />
			</svg>
		);
	}
	if (id === "microsoft") {
		return (
			<svg viewBox="0 0 21 21" aria-hidden="true" focusable="false">
				<rect x="1" y="1" width="9" height="9" fill="#F25022" />
				<rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
				<rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
				<rect x="11" y="11" width="9" height="9" fill="#FFB900" />
			</svg>
		);
	}
	return null;
}
