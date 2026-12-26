# Body data: what is left

Reading sleep, HRV and the resting heart rate from Google Health is built
([docs/body-data.md](../docs/body-data.md)) and off on lifepete.com.

## Work

- **Turn it on**: terraform/README.md § *Google Health*. The Google Cloud project, its
  consent screen and its client are the owner's to make. No answer of the real API
  has been seen yet, only its reference: connect one account first and compare a
  week with the app.
- **Say so once it is on**: PRIVACY.md's bullet and README.md's *Body data* say it is
  not offered on lifepete.com yet, and the Play listing
  (`companion/store/android/en-US/full_description.txt`) and
  its health declaration (`companion/store/README.md`) leave it out.
- **Before it is on**: decide whether erasing an account should end its access at Google
  by itself. It deletes the tokens and says so in PRIVACY.md; revoking them first would
  take giving the operator's job runner `GOOGLE_HEALTH_KEY`.
- **Past 100 people**, Google verifies the app and asks for a security assessment
  every year, which costs money. The 100 are counted over the project's life. Not
  known: whether Google counts a time tracker among the uses it approves.
- **Oura**: only if its agreement changes, or for a version that never gives the
  figures to Pete, and then with its limit of ten people before approval.
- **HealthKit and Health Connect** in the phone apps would need no Google consent.
  Nothing reads them.
- The tokens still stored from the old Fitbit and Oura connections open nothing.
  Whether to delete them is a question for the operator.
