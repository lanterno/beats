/** The app's mark, the day ring (`shared/brand/mark.svg`). The name beside it is the label. */
export function BrandMark({ size = 26 }: { size?: number }) {
	return (
		<svg viewBox="0 0 120 120" width={size} height={size} aria-hidden="true">
			<rect width="120" height="120" rx="27" fill="#1A2446" />
			<circle cx="60" cy="60" r="34" fill="none" stroke="#2E3E6E" strokeWidth="8" />
			<path
				d="M60 26A34 34 0 1 1 30.56 77"
				fill="none"
				stroke="#F5C35E"
				strokeWidth="8"
				strokeLinecap="round"
			/>
			<circle cx="30.56" cy="77" r="9" fill="#F5C35E" />
		</svg>
	);
}

const PATHS = {
	play: <path d="M5 3.2v9.6a.8.8 0 0 0 1.2.7l7.7-4.8a.8.8 0 0 0 0-1.4L6.2 2.5A.8.8 0 0 0 5 3.2Z" />,
	stop: <rect x="3.5" y="3.5" width="9" height="9" rx="2" />,
	pause: <path d="M4 3h2.8v10H4zM9.2 3H12v10H9.2z" />,
	close: <path d="m4.5 4.5 7 7m0-7-7 7" fill="none" stroke="currentColor" strokeWidth="1.8" />,
	edit: (
		<path
			d="m3 13 .6-2.8 7.2-7.2a1.4 1.4 0 0 1 2 0l.2.2a1.4 1.4 0 0 1 0 2L5.8 12.4Z"
			fill="none"
			stroke="currentColor"
			strokeWidth="1.5"
			strokeLinejoin="round"
		/>
	),
	plus: <path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" strokeWidth="1.8" />,
	settings: (
		<path
			d="M2 5h6m4 0h2M2 11h2m4 0h6M10 3.2a1.8 1.8 0 1 1 0 3.6 1.8 1.8 0 0 1 0-3.6ZM6 9.2a1.8 1.8 0 1 1 0 3.6 1.8 1.8 0 0 1 0-3.6Z"
			fill="none"
			stroke="currentColor"
			strokeWidth="1.5"
		/>
	),
};

export function Icon({ name, size = 15 }: { name: keyof typeof PATHS; size?: number }) {
	return (
		<svg
			viewBox="0 0 16 16"
			width={size}
			height={size}
			fill="currentColor"
			strokeLinecap="round"
			aria-hidden="true"
		>
			{PATHS[name]}
		</svg>
	);
}

/** The painting behind a page: the sun, and two hills at its foot. */
export function Sky() {
	return (
		<div className="sky" aria-hidden="true">
			<svg viewBox="0 0 360 40" preserveAspectRatio="none" aria-hidden="true">
				<path d="M0 22C60 8 120 26 190 16S300 6 360 18V40H0Z" fill="var(--hill-far)" />
				<path d="M0 32C80 18 140 36 220 26S320 24 360 32V40H0Z" fill="var(--hill-near)" />
			</svg>
		</div>
	);
}
