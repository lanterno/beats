import { APP_NAME } from "@/shared/config";
import { AppsNotYet, Beside, Body, GoodToKnow, PRIVACY_WHO, SameAccount } from "./beside";
import { Frame } from "./Frame";
import {
	Card,
	ClientsPicture,
	DocLink,
	FinalCta,
	GITHUB_URL,
	Hero,
	Picture,
	SectionHead,
} from "./parts";
import reportPicture from "./pictures/report.webp";
import reportPhone from "./pictures/report-phone.webp";

export function FreelancePage() {
	return (
		<Frame>
			<Hero
				title="Know what to bill each client this month."
				second={{ href: "#report", label: "See what your client sees" }}
				picture={
					<ClientsPicture
						first
						caption="One client's month, from two projects. The client is made up; the page is the app's."
					/>
				}
			>
				For freelancers, and for anybody who is paid by the hour. Give a client a rate, choose the
				client on your project, and start a timer when you work. {APP_NAME} adds up the month: the
				hours, the rate and the amount. It doesn't write the invoice. It gives you the figures for
				it.
			</Hero>

			<section className="homepage-section" aria-label="Rates and budgets">
				<SectionHead title="Your rates, and a budget where you agreed on one." />
				<div className="homepage-cards">
					<Card title="A rate for each client">
						<p>
							Each client has a currency and a rate by the hour, and a project can have a rate of
							its own. A new rate counts from the day you choose. The hours before keep the old one.
						</p>
					</Card>
					<Card title="Not every hour is billed">
						<p>One click on Billable takes a session off the bill. Another click puts it back.</p>
					</Card>
					<Card title="A budget">
						<p>
							In hours or in money, for each month or in total. You see what is left of it, and the
							Clients page tells you when 80 % is used, or another share that you choose.
						</p>
					</Card>
				</div>
				<p className="homepage-after">
					<DocLink href={`${GITHUB_URL}/blob/main/docs/billing.md`}>How billing works</DocLink>
				</p>
			</section>

			<Beside
				id="report"
				title="Your client reads the month from a link."
				picture={
					<Picture
						wide={reportPicture}
						phone={reportPhone}
						size={[1424, 1225]}
						phoneSize={[764, 1293]}
						alt="The page a client opens: Studio Kite, November 1 to 30, 21.75 hours billable, 2,066.25 euros. A line for the newsletter, 9.42 hours and 894.90 euros, and one for the website, 12.33 hours and 1,171.35 euros. Under them the first of 9 sessions, each with its day, start, end and hours."
						caption="What Studio Kite sees, with no account. The client is made up; the page is the app's."
					/>
				}
			>
				<Body>
					When the month is over, open it, press Share a report, create the link and send it. A link
					made earlier stops at the day you made it. Your client needs no account. You decide
					whether it shows amounts, whether it lists each session, and whether it says “Made with{" "}
					{APP_NAME}” at the bottom. It shows no other client, no other project and none of your
					notes.
				</Body>
				<Body>
					Anyone who has the link can open it until you revoke it. If you correct a session in that
					month, the link shows the corrected figure.
				</Body>
				<DocLink href={PRIVACY_WHO}>Exactly what a client sees</DocLink>
			</Beside>

			<section className="homepage-section" aria-label="In and out">
				<SectionHead title="Your old hours in, your figures out." />
				<div className="homepage-cards is-two">
					<Card title="From your old tracker">
						<p>
							Your hours, projects and notes come along from its CSV file, and your clients too if
							you choose a currency. You see what is in the file before anything is saved. The
							projects from the file are billed from the 1st of this month, because earlier months
							are usually invoiced already. If you still have to bill an earlier month, change that
							date on the project's page. Your rates don't come along: you set them once, on the
							Clients page.
						</p>
						<DocLink href="/docs/switching.html">Coming from another tracker</DocLink>
					</Card>
					<Card title="To your invoice">
						<p>
							Month as CSV saves one client's month: each session you bill, a line for each project
							and rate, and the total. Amounts are without tax.
						</p>
						<DocLink href={`${GITHUB_URL}/blob/main/docs/billing.md#the-month-as-a-file`}>
							What is in the file
						</DocLink>
					</Card>
				</div>
			</section>

			<SameAccount>
				A job with a contract, a course, a guitar: each one is a project beside your clients, and
				your clients see none of them. You say for each project whether it is freelance work, a day
				job or a side project.
			</SameAccount>

			<GoodToKnow after={null}>
				<li>Rates are by the hour. There is no day rate.</li>
				<li>{APP_NAME} doesn't keep track of what you have invoiced or what was paid.</li>
				<li>
					There are no backups of lifepete.com yet, so save each client's month as a file when you
					bill it.
				</li>
				<li>Budget warnings show in the app. Nothing is mailed to you or to your client.</li>
				<li>
					The projects of a team or a company in {APP_NAME} can't be billed to a client here, also
					when the team is your own.
				</li>
				<li>The app is in English only.</li>
				<AppsNotYet />
			</GoodToKnow>

			<FinalCta title="Start with the project you are working on now.">
				The client and the rate can wait. You can add them later, also for the hours you already
				have. It is free for one person, also after the beta.
			</FinalCta>
		</Frame>
	);
}
