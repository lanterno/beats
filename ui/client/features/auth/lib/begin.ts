import { takeReturnTo } from "@/shared/lib";
import { getCurrentUser } from "../api/authApi";
import { setSessionToken, setUser } from "../stores/authStore";
import { forgetConfirm } from "./confirmWaiting";
import { forgetEmailSignIn } from "./emailSignIn";
import { firstSignInWaiting, forgetFirstSignIn } from "./firstSignIn";
import { forgetSecondStep } from "./secondStepWaiting";
import { forgetSignUp } from "./signUpWaiting";

/**
 * Signed in, however that was. What this tab still waited for is over, but for an
 * identity or an address to be linked to the account they are in now.
 */
export function begin(token: string): void {
	forgetSignUp();
	forgetSecondStep();
	forgetEmailSignIn();
	forgetConfirm();
	if (!firstSignInWaiting()?.claiming) forgetFirstSignIn();
	setSessionToken(token);
	getCurrentUser()
		.then((u) => setUser({ email: u.email, displayName: u.display_name }))
		.catch(() => {});
}

/** Where somebody just signed in goes: the page they came for, once nothing is left to ask. */
export function whereNext(): string {
	return firstSignInWaiting()?.claiming ? "/sign-in" : (takeReturnTo() ?? "/app");
}
