/**
 * The pages beside the home page, which only lifepete.com has. `pnpm build:home` writes each as
 * plain HTML (scripts/prerender-home.mjs), and no script runs on them: nothing here may need
 * one, so no button and no state. The app never imports this file or a page in it, or everybody's
 * own copy would carry them.
 */
import type { ComponentType } from "react";
import { APP_NAME } from "@/shared/config";
import { FREELANCE, HOBBIES, OVERTIME, TEAMS } from "./addresses";
import { FreelancePage } from "./FreelancePage";
import { HobbiesPage } from "./HobbiesPage";
import { OvertimePage } from "./OvertimePage";
import { TeamsPage } from "./TeamsPage";

type BesidePage = {
	address: string;
	/** In the tab and in a search engine's list. */
	title: string;
	/** Under the title there, and in a shared link. */
	description: string;
	Page: ComponentType;
};

export const BESIDE_PAGES: BesidePage[] = [
	{
		address: HOBBIES,
		title: `Time tracker for hobbies, studying and side projects — ${APP_NAME}`,
		description:
			"Track the hours you give a hobby, a language, an exam or a side project. Set a goal or a limit for the week, and see your year day by day. Free for one person.",
		Page: HobbiesPage,
	},
	{
		address: OVERTIME,
		title: `Your overtime, holidays and days off, counted — ${APP_NAME}`,
		description:
			"Give it your contract and start a timer. Public holidays and days off are counted, and you see every day how far over or under you are. Free for one person.",
		Page: OvertimePage,
	},
	{
		address: FREELANCE,
		title: `Freelance time tracking, with each client's month — ${APP_NAME}`,
		description:
			"Track your hours for each client, with rates, budgets and a report your client opens without an account. Free for one person. It writes no invoice.",
		Page: FreelancePage,
	},
	{
		address: TEAMS,
		title: `Team hours by project, with months to approve — ${APP_NAME}`,
		description:
			"Give your team its projects. See the hours, days off and balances, approve the month, and print it or save it as CSV. Free for up to five people.",
		Page: TeamsPage,
	},
];
