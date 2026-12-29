import { Picture } from "./parts";
import paperPicture from "./pictures/paper.webp";
import paperPhone from "./pictures/paper-phone.webp";

/** Apart from `parts.tsx`, which the app reads: no copy somebody runs carries this picture. */
export function PaperPicture() {
	return (
		<div className="homepage-paper">
			<Picture
				wide={paperPicture}
				phone={paperPhone}
				size={[1576, 730]}
				phoneSize={[736, 730]}
				alt="The top of a month to print, from the 1st to the 13th: a row for each day with its start, end and breaks. The wide picture also shows the days off, the hours owed and worked, what was adjusted, and the balance at the end of each day."
				caption="The top of one person's month, ready to print. On a phone, only its first columns fit here. The person is made up; the sheet is the app's."
			/>
		</div>
	);
}
