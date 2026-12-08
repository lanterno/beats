"""The product's name, as people see it.

The API mostly speaks to programs, but a few of its strings reach a person:
the WebAuthn relying-party name the browser prints in the passkey prompt, and
error messages the SPA shows as they are. Those read this constant.

Stamped from `shared/brand.json` by `scripts/gen_brand.py`, which also writes it
into the SPA and the companion — edit the JSON and rerun the script, not this
line.
"""

APP_NAME = "LifePete"

# The AI assistant's name, as people see it: who the coach's prompts say the
# model is, and who the coach's refusals are about. Code still says coach.
ASSISTANT_NAME = "Pete"

# Where a person writes to reach the operator: the address PRIVACY.md gives
# for deletion, and what a suspension's refusal tells the person to write to.
CONTACT_EMAIL = "ahmed.elghareeb@proton.me"
