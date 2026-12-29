import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./month.css";
import { Page } from "./Page";

// On lifepete.com the root comes with the page's words in it (scripts/prerender-month.mjs).
// It is drawn anew and never hydrated: the sheet's first render is the browser's own, from
// its storage and its clock.
createRoot(document.getElementById("root")!).render(
	<StrictMode>
		<Page language={document.documentElement.lang === "de" ? "de" : "en"} />
	</StrictMode>,
);
