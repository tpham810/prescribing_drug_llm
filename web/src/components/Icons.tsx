const base = {
	viewBox: "0 0 20 20",
	width: 20,
	height: 20,
	fill: "none",
	stroke: "currentColor",
	strokeWidth: 2,
	"aria-hidden": true,
} as const;

export const WarningIcon = () => (
	<svg {...base} className="icon">
		<title>Warning</title>
		<path d="M10 2.5 18.5 17h-17Z" />
		<path d="M10 8v4M10 13.5V15" />
	</svg>
);

export const SendIcon = () => (
	<svg {...base} className="icon">
		<title>Send</title>
		<path d="M10 17V4M4 10l6-6 6 6" />
	</svg>
);

export const CloseIcon = () => (
	<svg {...base} className="icon">
		<title>Remove</title>
		<path d="M5 5l10 10M15 5L5 15" />
	</svg>
);
