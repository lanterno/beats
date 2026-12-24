import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./month.css";
import { Page } from "./Page";

createRoot(document.getElementById("root")!).render(
	<StrictMode>
		<Page language={document.documentElement.lang === "de" ? "de" : "en"} />
	</StrictMode>,
);
