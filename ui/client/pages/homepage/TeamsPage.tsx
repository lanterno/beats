import { APP_NAME, ASSISTANT_NAME, SEAT_PRICE } from "@/shared/config";
import { AppsNotYet, Beside, Body, GoodToKnow } from "./beside";
import { Frame } from "./Frame";
import { PaperPicture } from "./PaperPicture";
import {
	Card,
	DocLink,
	EmployerPicture,
	FinalCta,
	GITHUB_URL,
	Hero,
	Picture,
	SectionHead,
	WriteTo,
} from "./parts";
import approvalsPicture from "./pictures/approvals.webp";
import approvalsPhone from "./pictures/approvals-phone.webp";

export function TeamsPage() {
	return (
		<Frame>
			<Hero
				title="Your team's hours on your projects, approved month by month."
				second={{ href: "#price", label: "See the price" }}
				price="Free for up to five people"
				picture={
					<Picture
						first
						wide={approvalsPicture}
						phone={approvalsPhone}
						size={[1392, 1216]}
						phoneSize={[764, 1176]}
						alt="A firm's page of things to decide. Lena asks for five days of vacation in January, with the buttons Approve and Decline. Under it, people's timesheets for November wait, with the buttons Approve and Ask for changes."
						caption="Days off to decide and months to approve. The firm is made up; the page is the app's."
					/>
				}
			>
				For a small firm or a team. People start a timer on the projects you give them. You see the
				hours, the days off and each person's overtime, and you approve the month.
			</Hero>

			<section className="homepage-section" aria-label="Contracts, days off and months">
				<SectionHead title="From the contract to the approved month." />
				<div className="homepage-cards">
					<Card title="A contract for each person">
						<p>
							Full time, part time or a number of hours. Public holidays, your company's own
							holidays and the person's days off are taken off, and you see how far over or under
							they are.
						</p>
					</Card>
					<Card title="Days off">
						<p>
							When you manage the contract, the person asks for time off in the app, and you approve
							it or decline it. You can then also enter overtime that you pay out, and it comes off
							the balance.
						</p>
					</Card>
					<Card title="The month">
						<p>
							Each person submits a month when it is over, once for each project. You approve it or
							ask for changes. Approval locks its days. Whoever opens them again has to give a
							reason, and it is recorded.
						</p>
					</Card>
				</div>
				<p className="homepage-stop-body is-centred">
					Put people in teams, and a manager decides for their own teams only. Somebody who keeps
					your books can read the record and change nothing.
				</p>
				<p className="homepage-after">
					<DocLink href={`${GITHUB_URL}/blob/main/docs/work-contracts.md`}>
						How it is counted
					</DocLink>
				</p>
			</section>

			<Beside id="paper" title="Print the month, or save it as a file." picture={<PaperPicture />}>
				<Body>
					You get a sheet for each person and project: start, end and breaks of each day, the hours,
					the days off, and a place for two signatures. Or save one CSV file, with a row for each
					session and each day off.
				</Body>
				<Body>
					Do you bill your hours to clients? Your organisation's projects have no client and no
					rate, and {APP_NAME} writes no invoice. A spreadsheet turns the CSV file into lines for a
					bill. You type the rates into it.
				</Body>
				<DocLink href={`${GITHUB_URL}/blob/main/docs/files/month-to-bill.xlsx`}>
					The spreadsheet
				</DocLink>
			</Beside>

			<section id="employer" className="homepage-section" aria-label="Who sees what">
				<SectionHead title="You see your own projects, and none of theirs." />
				<div className="homepage-stop is-inside">
					<div className="homepage-cards is-one">
						<Card title="You see, on your own projects">
							<ul className="homepage-list">
								<li>each person's name and an email address</li>
								<li>when each session started and ended, and its note</li>
								<li>days off: the date and the kind, and the note in a request for time off</li>
								<li>the contract, and the balance it comes to</li>
							</ul>
						</Card>
						<Card title="You never see">
							<ul className="homepage-list">
								<li>their own projects, not even that they have any</li>
								<li>which apps they use, or how focused they were</li>
								<li>their calendar, or what they ask an assistant</li>
							</ul>
						</Card>
					</div>
					<EmployerPicture caption="What each person can open: your own view, narrowed to them." />
				</div>
				<p className="homepage-stop-body is-centred">
					Show this page to your people before you invite them. They use the same app and the same
					account as for a guitar, a course or a side project, and everybody signs up the same way.
					Somebody who leaves keeps the account. You keep the hours on your projects.
				</p>
				<p className="homepage-after">
					<DocLink href={`${GITHUB_URL}/blob/main/docs/organisations.md`}>The four rules</DocLink>
				</p>
			</section>

			<section id="price" className="homepage-section" aria-label="The price">
				<SectionHead title="Free for up to five people. This is the price after that." />
				<div className="homepage-cards is-two">
					<Card title="The price">
						<p>
							Free for up to five people; from the sixth on, €{SEAT_PRICE.yearly} a month for each
							person, the first five too.
						</p>
						<p>
							That is with a yearly bill; with a monthly one it is €{SEAT_PRICE.monthly}. Both are
							plus VAT where it applies. Everything is free during the beta. Nobody pays before the
							beta ends, and you are told in advance. Everybody who has joined counts, whatever they
							do in it.
						</p>
						<p>
							A question about the price, or about using {APP_NAME} in your firm? Write to{" "}
							<WriteTo />.
						</p>
						<p>You can also run all of it on a server of your own, for nothing.</p>
						<DocLink href={`${GITHUB_URL}/blob/main/docs/self-hosting.md`}>
							The guide to a server of your own
						</DocLink>
					</Card>
					<Card title="How to begin">
						<ol className="homepage-list">
							<li>
								Sign up. Your first page asks “Here for a team?” Choose Make an organisation. If you
								have an account already, open Organisations: on a computer the building at the
								bottom left, on a phone in the menu.
							</li>
							<li>Press New organisation. Give it a name and a holiday region.</li>
							<li>Under People, press New invite, copy the link and send it yourself.</li>
							<li>
								When they have joined, open the Projects tab beside People. Press New project, then
								Assign members. Choose the kind Day job where people have a contract.
							</li>
							<li>
								To write somebody's contract and decide their days off, press Contract beside their
								name on that project. Tick Managed by the organisation, press Save, then Set up the
								contract. Without a contract there is no balance.
							</li>
						</ol>
					</Card>
				</div>
			</section>

			<GoodToKnow after={<DocLink href="/">{`Everything ${APP_NAME} does`}</DocLink>}>
				<li>People can correct their own hours until you approve the month.</li>
				<li>
					{APP_NAME} mails no invitations and no reminders. What waits for you is counted in the
					app.
				</li>
				<li>You can't bring a whole team's old hours along, and nothing connects to payroll.</li>
				<li>
					People can let an AI read their hours, those on your projects too: an assistant of their
					own, or {ASSISTANT_NAME}, the AI in the app. The names of your firm and its projects, and
					the notes on sessions, then go to that AI's provider. You can't switch this off.
				</li>
				<li>{APP_NAME} gives no legal advice. Ask somebody who knows the law where you are.</li>
				<li>
					One person makes and runs {APP_NAME}. There are no backups of lifepete.com yet, so save
					each month you approve, and keep the file.
				</li>
				<li>The app is in English only.</li>
				<AppsNotYet />
			</GoodToKnow>

			<FinalCta title="Start with one project and one colleague.">
				What you track for yourself stays private, on the same account.
			</FinalCta>
		</Frame>
	);
}
