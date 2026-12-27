import { useQueryClient } from "@tanstack/react-query";
import { FileInput } from "lucide-react";
import { useId, useRef, useState } from "react";
import { toast } from "sonner";
import { useCurrencies } from "@/entities/client";
import { describeError } from "@/shared/api";
import { browserTimeZone, cn, formatDateOnly, hoursText } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { FIELD, HEADING, HEADING_ICON, LABEL, LEAD, LIST } from "./styles";
import {
	bothDays,
	brokeOff,
	count,
	type Destination,
	describeLeftOut,
	describePreview,
	describeResult,
	describeTimes,
	importTime,
	isHere,
	keptOr,
	NOTHING_SAID,
	previewTimeImport,
	type Reading,
	type TimeImportPreview,
	type TimeImportProject,
	toBill,
} from "./timeImport";

const NEW: { value: Destination; label: string }[] = [
	{ value: "freelance", label: "New freelance project" },
	{ value: "side_project", label: "New side project" },
	{ value: "day_job", label: "New day job" },
	{ value: "leave_out", label: "Leave out" },
];

const WAITS = "aria-disabled:opacity-50 aria-disabled:cursor-default";

/** Hours tracked somewhere else, from the CSV file that tracker exports
 * (docs/time-import.md). Nothing is written before the person has seen what is in it. */
export function TimeImportSection() {
	const queryClient = useQueryClient();
	const input = useRef<HTMLInputElement>(null);
	const chooser = useRef<HTMLButtonElement>(null);
	const [file, setFile] = useState<File | null>(null);
	const [reading, setReading] = useState<Reading>(NOTHING_SAID);
	const [preview, setPreview] = useState<TimeImportPreview | null>(null);
	/** The name picked, whose rows are read only once asked for. */
	const [picked, setPicked] = useState("");
	const [chosen, setChosen] = useState<Record<string, Destination>>({});
	const [currency, setCurrency] = useState("");
	const [busy, setBusy] = useState<"reading" | "importing" | null>(null);
	const [error, setError] = useState<string | null>(null);

	const reset = () => {
		setFile(null);
		setPreview(null);
		setPicked("");
		setReading(NOTHING_SAID);
		setChosen({});
		setCurrency("");
		setError(null);
	};

	const read = async (of: File, said: Reading) => {
		setBusy("reading");
		setError(null);
		try {
			const found = await previewTimeImport(of, said);
			setFile(of);
			setReading(said);
			setPreview(found);
			setPicked(found.person ?? "");
			// What was chosen stays where only the dates are read the other way round.
			setChosen((was) =>
				Object.fromEntries(found.projects.map((p) => [p.key, keptOr(p, was[p.key])])),
			);
		} catch (err) {
			setError(describeError(err, "This file couldn't be read."));
		} finally {
			setBusy(null);
		}
	};

	const bring = async () => {
		if (!file) return;
		setBusy("importing");
		setError(null);
		try {
			const billed = currency ? billable : [];
			const result = await importTime(file, {
				...reading,
				projects: {
					...chosen,
					...Object.fromEntries(billed.map((p) => [p.key, "freelance" as const])),
				},
				currency: billed.length > 0 ? currency : null,
			});
			toast.success(describeResult(result, billed.length));
			reset();
			// The button that was pressed is gone.
			chooser.current?.focus();
		} catch (err) {
			const why = describeError(err, "This couldn't be imported.");
			setError(
				brokeOff(err)
					? `${why.replace(/\.?$/, ".")} You can try again: nothing comes in twice.`
					: why,
			);
		} finally {
			// Hours are in nearly every figure, and a try that broke off may have written some.
			void queryClient.invalidateQueries();
			setBusy(null);
		}
	};

	const working = busy !== null;
	const asksWho =
		preview !== null &&
		preview.people.length > 1 &&
		(preview.person === null || picked !== preview.person);
	const asksDay = preview !== null && !asksWho && preview.unclear_date !== null;
	const ready = preview !== null && !asksWho && !asksDay;
	const news = ready ? preview.sessions - preview.already : 0;
	const taken = preview?.projects.filter((p) => chosen[p.key] !== "leave_out") ?? [];
	const coming = taken.reduce((n, p) => n + p.sessions - p.already, 0);
	const billable = taken.filter((p) => toBill(p, chosen[p.key]));
	// With nothing new in the file, only what an earlier import didn't bill is asked about.
	const listed =
		preview?.projects.filter((p) => news > 0 || (isHere(p) && p.existing?.unbilled)) ?? [];
	const onlyBills = coming === 0 && (news === 0 || billable.length > 0);

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<FileInput className={HEADING_ICON} />
				Coming from another tracker
			</h2>
			<Panel padding="p-5" className="space-y-4">
				<p className={LEAD}>
					Bring your hours along from Clockify, Harvest, Toggl Track or another time tracker. Export
					a detailed report there as a CSV file and choose it here. You see what is in it before
					anything is saved, and the file itself is not kept.
				</p>
				<input
					ref={input}
					type="file"
					accept=".csv,text/csv"
					aria-label="CSV file of time entries"
					className="hidden"
					onChange={(e) => {
						const picked = e.target.files?.[0];
						// So that the same file can be chosen again.
						e.target.value = "";
						if (!picked) return;
						reset();
						void read(picked, NOTHING_SAID);
					}}
				/>
				<div className="flex flex-wrap items-center gap-3">
					<Button
						ref={chooser}
						variant="secondary"
						size="sm"
						aria-disabled={working}
						className={WAITS}
						onClick={() => !working && input.current?.click()}
					>
						{file ? "Choose another file" : "Choose CSV file"}
					</Button>
					<p role="status" className="min-w-0 break-words text-[12.5px] text-foreground">
						{busy === "reading" ? "Reading the file…" : file?.name}
					</p>
				</div>
				{error && (
					<p role="alert" className="text-[12.5px] font-bold text-destructive-ink">
						{error}
					</p>
				)}

				{file && preview && preview.people.length > 1 && (
					<Whose
						preview={preview}
						person={picked}
						busy={working}
						onPick={setPicked}
						onRead={(person) => void read(file, { person, day_first: null })}
					/>
				)}
				{file && preview && (asksDay || (ready && reading.day_first !== null)) && (
					<WhichDay
						unclear={preview.unclear_date}
						dayFirst={reading.day_first}
						busy={busy !== null}
						onPick={(day_first) => void read(file, { ...reading, day_first })}
					/>
				)}

				{ready && preview.sessions === 0 && (
					<p className="text-[12.5px] text-foreground">
						There is no finished entry in this file. {describePreview(preview)}
					</p>
				)}
				{ready && preview.sessions > 0 && news === 0 && (
					<p className="text-[12.5px] text-foreground">
						{preview.left_out > 0
							? "Everything that can be taken from this file is here already"
							: "Everything in this file is here already"}
						: {count(preview.sessions, "session")}, from {formatDateOnly(preview.first_day)} to{" "}
						{formatDateOnly(preview.last_day)}. {describeLeftOut(preview)}
						{listed.length > 0 &&
							` ${count(listed.length, "project isn't", "projects aren't")} billed to ${listed.length === 1 ? "its client" : "their clients"} yet.`}
					</p>
				)}
				{ready && listed.length > 0 && (
					<>
						{news > 0 && <Found preview={preview} />}
						<ul className={cn(LIST, "max-h-96 overflow-y-auto")} aria-label="Projects in the file">
							{listed.map((project) => (
								<ProjectRow
									key={project.key}
									project={project}
									to={chosen[project.key]}
									disabled={busy !== null}
									onChange={(to) => setChosen((was) => ({ ...was, [project.key]: to }))}
								/>
							))}
						</ul>
						{billable.length > 0 && (
							<BillIn value={currency} disabled={busy !== null} onChange={setCurrency} />
						)}
						<div className="flex flex-wrap gap-2">
							<Button
								size="sm"
								disabled={onlyBills ? billable.length === 0 || currency === "" : coming === 0}
								aria-disabled={working}
								className={WAITS}
								onClick={() => !working && void bring()}
							>
								{onlyBills
									? busy === "importing"
										? "Billing them…"
										: `Bill ${count(billable.length, "project to its client", "projects to their clients")}`
									: busy === "importing"
										? "Bringing them along…"
										: `Import ${count(coming, "session")}`}
							</Button>
							<Button variant="ghost" size="sm" disabled={busy !== null} onClick={reset}>
								Cancel
							</Button>
						</div>
					</>
				)}
			</Panel>
		</section>
	);
}

function Whose({
	preview,
	person,
	busy,
	onPick,
	onRead,
}: {
	preview: TimeImportPreview;
	person: string;
	busy: boolean;
	onPick: (person: string) => void;
	onRead: (person: string) => void;
}) {
	const id = useId();
	const idle = busy || person === "" || person === preview.person;
	return (
		<div className="space-y-1.5">
			<label htmlFor={id} className="block text-[13px] font-bold text-foreground">
				This file has {preview.people.length} people in it. Which one are you?
			</label>
			<div className="flex flex-wrap items-center gap-2">
				<select
					id={id}
					value={person}
					disabled={busy}
					onChange={(e) => onPick(e.target.value)}
					className={cn(FIELD, "w-full sm:w-auto")}
				>
					{preview.person === null && (
						<option value="" disabled>
							Choose your name
						</option>
					)}
					{preview.people.map((p) => (
						<option key={p.name} value={p.name}>
							{p.name} ({p.entries.toLocaleString("en-US")})
						</option>
					))}
				</select>
				{/* Not disabled, which would take the keyboard's place in the page away. */}
				<Button
					variant="secondary"
					size="sm"
					aria-disabled={idle}
					className={WAITS}
					onClick={() => !idle && onRead(person)}
				>
					Show my hours
				</Button>
			</div>
			<p className={LEAD}>Only your own rows are taken.</p>
		</div>
	);
}

function WhichDay({
	unclear,
	dayFirst,
	busy,
	onPick,
}: {
	/** Null once it is said, when the answer can still be changed. */
	unclear: string | null;
	dayFirst: boolean | null;
	busy: boolean;
	onPick: (dayFirst: boolean) => void;
}) {
	const days = unclear ? bothDays(unclear) : null;
	return (
		<fieldset className="space-y-1.5">
			<legend className="text-[13px] font-bold text-foreground">
				{unclear ? `Which day is ${unclear} in this file?` : "How are the dates written?"}
			</legend>
			<div className="flex flex-wrap gap-2">
				{[true, false].map((first) => (
					<Button
						key={String(first)}
						variant={dayFirst === first ? "default" : "secondary"}
						size="sm"
						aria-pressed={dayFirst === first}
						aria-disabled={busy}
						className={WAITS}
						onClick={() => !busy && dayFirst !== first && onPick(first)}
					>
						{(first ? days?.dayFirst : days?.monthFirst) ??
							(first ? "Day, then month" : "Month, then day")}
					</Button>
				))}
			</div>
		</fieldset>
	);
}

function Found({ preview }: { preview: TimeImportPreview }) {
	const more = describePreview(preview);
	return (
		<div className="space-y-1.5 text-[12.5px] leading-normal text-foreground">
			<p>
				<span className="font-bold">
					{count(preview.sessions, "session")}, {hoursText(preview.hours)}
				</span>
				, from {formatDateOnly(preview.first_day)} to {formatDateOnly(preview.last_day)}. {more}
			</p>
			<p className={LEAD}>{describeTimes(preview, browserTimeZone())}</p>
		</div>
	);
}

function ProjectRow({
	project,
	to,
	disabled,
	onChange,
}: {
	project: TimeImportProject;
	to: Destination;
	disabled: boolean;
	onChange: (to: Destination) => void;
}) {
	const id = useId();
	// What an earlier import made goes on where it is.
	const places = project.existing?.imported ? NEW.filter((o) => o.value === "leave_out") : NEW;
	// Nothing is left to choose, unless it can still be billed.
	const settled = isHere(project) && !project.existing?.unbilled;
	return (
		<li className="flex flex-col gap-2 py-2.5 sm:flex-row sm:items-center">
			<label htmlFor={settled ? undefined : id} className="min-w-0 flex-1">
				<span className="block break-words text-[13px] font-bold text-foreground">
					{project.name}
				</span>
				<span className="block break-words text-xs text-muted-foreground">
					{project.client && `${project.client} · `}
					{hoursText(project.hours)}
				</span>
			</label>
			{settled ? (
				<p className="text-[12.5px] text-muted-foreground sm:w-60 sm:px-3">Here already</p>
			) : (
				<select
					id={id}
					value={to}
					disabled={disabled}
					onChange={(e) => onChange(e.target.value as Destination)}
					className={cn(FIELD, "w-full sm:w-60")}
				>
					{project.existing && (
						<option value="existing">Your project {project.existing.name}</option>
					)}
					{places.map((o) => (
						<option key={o.value} value={o.value}>
							{o.label}
						</option>
					))}
				</select>
			)}
		</li>
	);
}

function BillIn({
	value,
	disabled,
	onChange,
}: {
	value: string;
	disabled: boolean;
	onChange: (currency: string) => void;
}) {
	const id = useId();
	const { data: currencies } = useCurrencies();
	return (
		<div className="space-y-1.5">
			<label htmlFor={id} className={cn(LABEL, "block")}>
				Bill the freelance projects
			</label>
			<select
				id={id}
				value={value}
				disabled={disabled}
				onChange={(e) => onChange(e.target.value)}
				className={cn(FIELD, "w-full sm:w-60")}
			>
				<option value="">Not now</option>
				{(currencies ?? []).map((c) => (
					<option key={c.code} value={c.code}>
						In {c.code}
					</option>
				))}
			</select>
			<p className={LEAD}>
				Bills the projects that come from this file to their clients from the 1st of this month, so
				past months stay as you invoiced them. A client you don't have yet is made in this currency,
				and one you have keeps its own. If the file has both billable entries and others, the others
				stay not billable. Set your rates on the Clients page afterwards.
			</p>
		</div>
	);
}
