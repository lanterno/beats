import { APP_NAME } from "@/shared/config";
import { AppsNotYet, Beside, Body, GoodToKnow, PRIVACY_WHO, SameAccount } from "./beside";
import { Frame } from "./Frame";
import { Card, DocLink, FinalCta, Hero, Picture, SectionHead, StartPicture } from "./parts";
import goalPicture from "./pictures/goal.webp";
import goalPhone from "./pictures/goal-phone.webp";
import yearPicture from "./pictures/year.webp";
import yearPhone from "./pictures/year-phone.webp";

export function HobbiesPage() {
	return (
		<Frame>
			<Hero
				title="You wanted three hours this week. See how many you have."
				second={{ href: "#year", label: "See a whole year" }}
				picture={
					<Picture
						first
						wide={goalPicture}
						phone={goalPhone}
						size={[1392, 505]}
						phoneSize={[764, 825]}
						alt="Where one guitar stands: 3.1 hours a week on average, the goal met in 3 of the last 4 weeks, and this week a goal of 3 hours, 1.9 hours done and 1.1 hours remaining."
						caption="One guitar, on a Tuesday. The person is made up; the page is the app's."
					/>
				}
			>
				For a guitar, a language, an exam or a project of your own, or because you like to know
				where your time goes. Press start when you begin and stop when you are done. {APP_NAME} adds
				it up.
			</Hero>

			<Beside title="Write what it is, and press one button." picture={<StartPicture />}>
				<Body>
					A guitar, an exam, a garden: whatever is not a job or work for a client is a side project
					here. The next time, it is in your list with a start button beside it.
				</Body>
				<Body>
					Forgot to start? Add the session afterwards, with its start and its end. Hours from
					another tracker can come along as a CSV file.
				</Body>
				<DocLink href="/docs/switching.html">Coming from another tracker</DocLink>
			</Beside>

			<section className="homepage-section" aria-label="A goal, a limit, or neither">
				<SectionHead title="A goal, a limit, or neither." />
				<div className="homepage-cards">
					<Card title="A goal">
						<p>
							The hours you want to reach in a week. The project's page says how many are left, and
							in how many of the last four weeks you got there.
						</p>
					</Card>
					<Card title="A limit">
						<p>
							The hours you want to stay under. The app calls it a cap, and the page says how much
							of it is left, or how far over it you are.
						</p>
					</Card>
					<Card title="Neither">
						<p>It only counts. You owe nobody these hours.</p>
					</Card>
				</div>
			</section>

			<Beside
				wide
				id="year"
				title="See the whole year, day by day."
				picture={
					<Picture
						wide={yearPicture}
						phone={yearPhone}
						size={[1672, 529]}
						phoneSize={[738, 432]}
						alt="The year 2026 of one guitar as a grid of small squares, one for each day, stronger in colour on the days with more time. Above it: 143 active days, 177 hours in total."
						caption="One year of one guitar. On a phone you slide it sideways to see every month. The person is made up; the page is the app's."
					/>
				}
			>
				<Body>
					Every square is a day. Its colour is stronger when you gave it more time, and a short day
					shows too. Look at one project, or at everything together.
				</Body>
				<Body>
					Do you want to do more with your hours? Your sessions download as a CSV file, and your own
					scripts can read them with a key.
				</Body>
				<DocLink href="/docs/api.html">Read your hours from a script</DocLink>
			</Beside>

			<SameAccount>
				A full-time job with its contract can be a project beside your guitar, and so can work for a
				client. Add them when you want, or never.
			</SameAccount>

			<GoodToKnow after={<DocLink href={PRIVACY_WHO}>What is stored, and who can see it</DocLink>}>
				<li>Everything the app does for one person is free, also after the beta.</li>
				<li>
					{APP_NAME} counts hours, not pages, chapters or repetitions. It has no study timer with
					set breaks.
				</li>
				<li>
					When you go over a limit, nothing sends you a message. The project's page says how far
					over it you are.
				</li>
				<li>The app is in English only.</li>
				<AppsNotYet />
			</GoodToKnow>

			<FinalCta title="Start with the next half hour.">
				One name and one button. A goal can wait.
			</FinalCta>
		</Frame>
	);
}
