# Where a webhook may be sent

Found on 2026-12-15, while giving assistants a way to sign in. Nothing here is
built.

A webhook is posted to whatever URL an account holder registered
(`api/src/beats/api/routers/webhooks.py`). The address is not checked when it is
registered or when it is called, so on lifepete.com anybody with an account can
have the API post to an address only the API can reach: its own machine, its
network, the cloud's metadata server.

What limits it today: it is a POST with a body of ours, redirects are not
followed, and neither the answer nor whether there was one is told to anyone.
Google's metadata server wants a header no webhook sends. So nothing is known to
be readable this way. It can still make something inside act on a POST.

The document of an assistant that signs in is fetched with such a check
(`is_public` and the pinned connection in `auth/client_metadata.py`), and a
webhook could use the same.

## Work

- **Decide what a self-hosted instance does.** Posting to a machine on the home
  network is a fair use of a webhook there, and the check would end it. Either
  the check is for lifepete.com alone, by a setting, or a self-hosted instance
  names the private networks it may post to.
- **Then check at delivery**, not only when the webhook is registered: a name can
  be made to point elsewhere afterwards. Say so on registering too, as a refusal
  the person can read.
