import { useOutletContext } from "react-router";
import type { TimerControls } from "./types";

/** The timer, for a page inside `Layout`, which hands it down; null anywhere else. */
export function useTimerControls(): TimerControls | null {
	return useOutletContext<TimerControls | null>() ?? null;
}
