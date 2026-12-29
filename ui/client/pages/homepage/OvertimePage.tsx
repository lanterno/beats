import { APP_NAME } from "@/shared/config";
import { AppsNotYet, Beside, Body, GoodToKnow, PRIVACY_WHO, SameAccount } from "./beside";
import { Frame } from "./Frame";
import { PaperPicture } from "./PaperPicture";
import {
	BalancePicture,
	Card,
	DocLink,
	EmployerPicture,
	FinalCta,
	Hero,
	SectionHead,
} from "./parts";

export function OvertimePage() {
	return (
		<Frame>
			<Hero
				title="Know your overtime, and keep your own record of it."
				second={{ href: "/month.html", label: "Fill in a month with no account" }}
				picture={<BalancePicture first />}
			>
				Start a timer when you begin work, and stop it for lunch and at the end of the day.{" "}
				{APP_NAME} holds your hours against your contract and says every day how far over or under
				you are. Your employer doesn't have to use it.
			</Hero>

			<section className="homepage-section" aria-label="Your contract">
				<SectionHead title="Give it your contract, and it counts from there." />
				<div className="homepage-cards">
					<Card title="The overtime you already have">
						<p>
							Enter the hours you owe a week: full time, a percentage or a number of hours. The
							balance starts at zero. Overtime from before goes in as your opening balance, on the
							project's page.
						</p>
					</Card>
					<Card title="Holidays and days off">
						<p>
							Pick the country and region of your job, and its public holidays are taken off. On a
							vacation day or a sick day you owe no hours, and on half a day off you owe half. Enter
							your vacation days for the year, and you see how many are left.
						</p>
					</Card>
					<Card title="When something changes">
						<p>
							New hours count from the day you give, and the days before keep the old ones. If
							overtime is paid out, enter it with its date.
						</p>
					</Card>
				</div>
				<p className="homepage-after">
					<DocLink href="/overtime-balance.html">How an overtime balance is counted</DocLink>
				</p>
			</section>

			<Beside
				id="paper"
				title="A month on paper, with or without an account."
				picture={<PaperPicture />}
			>
				<Body>
					Any month of your job prints as a page. Each day has its start, end and breaks, the hours
					you had to work, the hours you worked, and the balance. There is a line for your signature
					and one for your employer's. The month's hours and balance also download as a CSV file. As
					long as the job is only in your own account, neither goes to anybody unless you hand it
					over.
				</Body>
				<Body>
					Do you only need a sheet? For Switzerland and Germany there is a simpler month sheet with
					no account, in English and in German. It has one line for a signature. It stays in your
					browser, where it can be lost, so save a backup now and then.
				</Body>
				<DocLink href="/month.html">The month sheet</DocLink>
				<span lang="de">
					<DocLink href="/monat.html">Das Monatsblatt, auf Deutsch</DocLink>
				</span>
			</Beside>

			<Beside
				id="employer"
				title="Your employer sees nothing, unless you accept its invitation."
				picture={
					<EmployerPicture caption="What an employer sees of one person. Every member can open this page about themselves." />
				}
			>
				<Body>
					If your employer uses {APP_NAME} too, it can invite you, and you keep the same account. On
					its own projects it then sees your name and an email address, each session with its note,
					your days off, your contract and the balance. You can open the page it sees about you at
					any time. It never sees your other projects, not even that you have any.
				</Body>
				<Body>
					It can enter time for you. It can also approve a month that you submit, which locks its
					days. And it can take over your contract, and then it decides your days off. When you
					leave, it keeps the hours on its projects, and you can download a copy.
				</Body>
				<Body>
					Sign in with an email address, a Google account or a GitHub account of your own, not one
					from work. Whoever runs that account could sign in as you.
				</Body>
				<DocLink href={PRIVACY_WHO}>Everyone who can see your data</DocLink>
			</Beside>

			<SameAccount>
				Two jobs are two projects, each with its own contract and balance. A course, a guitar or a
				side project is a project without a contract, and its hours never touch the balance of your
				job.
			</SameAccount>

			<GoodToKnow after={null}>
				<li>
					Breaks are not taken off by themselves. If you forgot to stop the timer, correct the
					session afterwards.
				</li>
				<li>
					A day off is always a fifth of your week, also if you work four days. So a week of
					vacation is five days: if you work four days a week and have 20 days of vacation, enter
					25. A public holiday on your free day still takes a fifth off. Your employer may count
					this differently.
				</li>
				<li>
					{APP_NAME} counts hours. It doesn't work out overtime pay, and it doesn't tell you what
					the law or your contract allows.
				</li>
				<li>
					The month sheet holds one contract. If your hours change, you start a new sheet and take
					the balance with you. The sheet can't be moved into an account yet.
				</li>
				<li>
					There are no backups of lifepete.com yet, so print or download each month when it is over,
					and keep the file.
				</li>
				<li>The app itself is in English only.</li>
				<AppsNotYet />
			</GoodToKnow>

			<FinalCta title="Start with today's hours.">
				Name your job, pick “Day job”, and enter the hours you owe a week and where you work. Then
				start the clock. It is free for one person, also after the beta.
			</FinalCta>
		</Frame>
	);
}
