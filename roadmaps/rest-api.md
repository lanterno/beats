# The public API, what may come next

**Blocks:** nothing. **Blocked by:** somebody asking for it.

The API that a person's own scripts read is built, with its key and its page
([docs/public-api.md](../docs/public-api.md)). The owner decided on 2026-12-25 that it only reads *at first*.

## Work

- [ ] **Start and stop the timer with a key** (M). A button on the desk, or a script that starts the clock as a
  laptop opens. A key would need the choice an assistant has (`write:timer`), through the same path
  (`api/timer_actions.py`), and PRIVACY.md would have to say so first. Wait until somebody wants it: a key that
  only reads can lose nobody their hours.

## Left out

- **A documentation library** such as Swagger UI, Redoc or Scalar. They draw the schema with a script of up to
  several megabytes, and one with a "Try it" button would have people paste a key into a web page.
- **Webhooks as part of it.** They exist (Settings → Integrations), and are the answer for a script that would
  rather be told than ask every minute.
