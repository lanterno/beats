import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/theme.css";
import "./options.css";
import { Options } from "./Options.tsx";

const root = document.getElementById("root");
if (root) {
	createRoot(root).render(
		<StrictMode>
			<Options />
		</StrictMode>,
	);
}
