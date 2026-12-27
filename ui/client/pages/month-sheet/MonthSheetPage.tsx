/**
 * A month to print (docs/work-contracts.md, "The month, printed"), on three
 * routes outside `Layout`: `/project/:projectId/month`, a day job's own sheet,
 * and `/organisations/:id/record/month` and `/visible/month`, a sheet per
 * project and person of what the record shows its reader, each on a page of
 * its own. The month is the URL's `?month=`; the bar on top is not printed.
 */
import "./print.css";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Printer } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router";
import { type MonthSheet, useOrganisationSheets, useOwnSheet } from "@/entities/month-sheet";
import { displayNameQuery, personNameQuery } from "@/features/auth";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { useMadeWith } from "@/shared/lib";
import { Button, Panel, SkyBackdrop } from "@/shared/ui";
import { Paper } from "./Paper";

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;

function useMonth(): string {
	const month = useSearchParams()[0].get("month") ?? "";
	return MONTH.test(month) ? month : "";
}

function Page({
	back,
	month,
	sheets,
	person,
	nameless = false,
	error,
}: {
	back: string;
	month: string;
	sheets?: MonthSheet[];
	person?: string;
	/** The account has no name, so the sheet goes out under its address. */
	nameless?: boolean;
	error: unknown;
}) {
	const [madeWith, setMadeWith] = useMadeWith();
	let said: string | null = null;
	if (!month) said = "This address names no month.";
	else if (error) said = describeError(error, "The month could not be read.");
	else if (!sheets) said = "Loading…";
	else if (sheets.length === 0) said = "There is no finished day to print in this month.";
	return (
		<>
			<div className="print:hidden">
				<SkyBackdrop />
			</div>
			<main className="mx-auto max-w-4xl space-y-6 px-4 py-6 print:max-w-none print:space-y-0 print:p-0">
				<Panel padding="px-5 py-3" className="flex flex-wrap items-center gap-3 print:hidden">
					<Button asChild variant="secondary" size="sm">
						<Link to={back}>
							<ArrowLeft aria-hidden="true" />
							Back
						</Link>
					</Button>
					<h1 className="font-heading text-[19px] font-extrabold text-foreground">
						A month to print
					</h1>
					<label className="ml-auto inline-flex items-center gap-1.5 text-[12.5px] font-medium">
						<input
							type="checkbox"
							checked={madeWith}
							onChange={(event) => setMadeWith(event.target.checked)}
							className="h-3.5 w-3.5 rounded accent-accent"
						/>
						Say "Made with {APP_NAME}"
					</label>
					<Button type="button" size="sm" disabled={said !== null} onClick={() => window.print()}>
						<Printer aria-hidden="true" />
						Print
					</Button>
					{nameless && said === null && (
						<p className="w-full text-[12.5px] font-medium text-muted-foreground">
							This goes out under your email address.{" "}
							<Link
								to="/settings?tab=security"
								className="font-bold text-accent-ink hover:underline"
							>
								Add your name
							</Link>
						</p>
					)}
				</Panel>
				{said !== null && (
					<Panel role={error ? "alert" : "status"} className="text-[13px] font-medium">
						{said}
					</Panel>
				)}
				{said === null &&
					sheets?.map((sheet) => (
						<Paper
							key={`${sheet.project_id} ${sheet.user_id}`}
							sheet={sheet}
							person={sheet.person ?? person ?? ""}
							madeWith={madeWith}
						/>
					))}
			</main>
		</>
	);
}

/** The caller's own sheet of a day job: the figures of its CSV, with each day's clock. */
export function OwnMonthSheet() {
	const { projectId = "" } = useParams<{ projectId: string }>();
	const month = useMonth();
	const sheet = useOwnSheet(projectId, month, month !== "");
	const person = useQuery(personNameQuery());
	const { data: name } = useQuery(displayNameQuery());
	return (
		<Page
			back={`/project/${projectId}`}
			month={month}
			// A sheet without its person's name is not one to hand in.
			sheets={person.data === undefined ? undefined : sheet.data}
			person={person.data}
			nameless={name === ""}
			error={sheet.error ?? person.error}
		/>
	);
}

/** Every sheet of an organisation's month that its record shows this reader. */
export function OrganisationMonthSheets({ of }: { of: "record" | "visible" }) {
	const { id = "" } = useParams<{ id: string }>();
	const month = useMonth();
	const sheets = useOrganisationSheets(id, of, month, month !== "");
	return (
		<Page
			back={`/organisations/${id}/${of}?month=${month}`}
			month={month}
			sheets={sheets.data}
			error={sheets.error}
		/>
	);
}
