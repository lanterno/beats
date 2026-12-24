/**
 * Timer Feature - public API
 *
 * This feature handles timer functionality for tracking work sessions.
 * Following FSD conventions, this module exports:
 * - Model: state management hook and types
 * - API: timer API functions
 * - UI: a project's play button; the clock itself is the sidebar's
 *   (`widgets/sidebar/SidebarTimer.tsx`)
 */

// API layer
export { fetchTimerStatus } from "./api";
// Model layer
export type { TimerControls, TimerState, TimerStatus } from "./model";
export { timerStatusKey, useTimer, useTimerControls } from "./model";
// UI layer
export { ProjectTimerButton } from "./ui/ProjectTimerButton";
