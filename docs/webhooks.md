# Webhooks

An account may register URLs that are told when its timer starts and stops
(Settings → Webhooks, `/api/webhooks`). Each is a POST of
`{event, timestamp, data}` as JSON, sent from a background task after the
request that started or stopped the timer has answered, with 10 seconds to
answer, no redirect followed and the body of the answer not read, since it could
be of any length. Neither the answer nor whether there was one is
told to anybody; a failure is a line in the log, which names the host and not the
rest of the URL, often the key to somebody's channel.

The operator can turn one account's webhooks off (`webhooks_disabled`,
[account-controls.md](account-controls.md)) or pause them everywhere
([backoffice.md](backoffice.md) § Controls). Both are checked at each delivery
as well as when one is registered.

## Where a webhook may be sent

The address is the account holder's, and the API is what calls it. Called as
written, it could be the API's own machine, its network or the cloud's metadata
server, which nobody outside can reach and the API can: on lifepete.com, anybody
with an account could have the API post to them. So a webhook goes to the public
internet and nowhere else (`beats/infrastructure/public_internet.py`, shared with
the fetch of an assistant's document, [mcp.md](mcp.md) § Signing in):

- **When it is registered**, its host is looked up and every address it has must
  be public. A refusal is a 422 the person can act on:
  `WEBHOOK_URL_INVALID` (not an http or https address of a host),
  `WEBHOOK_HOST_UNKNOWN` (the name has no address) or
  `WEBHOOK_ADDRESS_NOT_PUBLIC` (one of its addresses is on a private network or
  this machine). What a name's addresses are is no secret, so saying which
  refusal it was tells nobody anything DNS would not.
- **At each delivery**, the host is looked up again, since a name can be pointed
  elsewhere after it was registered, and the connection goes to an address that
  was checked, never to a second look-up (DNS rebinding). The name is in `Host`,
  and over https the certificate still has to be for it. No proxy is taken from
  the environment, since it would look the name up for itself. A refusal there
  is a `Webhook delivery refused` line in the log, naming the host and not the
  account.

"Public" is the address's own: global unicast, not multicast or reserved, and
for IPv6 inside `2000::/3`, not 6to4 or Teredo, with an IPv4 address carried in
a mapped or NAT64 address judged as that address.

### Self-hosted

Posting to a machine on the home network is a fair use of a webhook on an
instance somebody runs for themselves, and the check would end it. So it is a
setting, `WEBHOOKS_TO_PRIVATE_ADDRESSES`, off unless set: on, a webhook is
registered with its URL's shape checked alone and delivered as written. It is
for an instance whose accounts are people the owner trusts with the network it
runs on, never one strangers can sign up to, and lifepete.com does not set it.
Deciding which private networks may be called, rather than all or none, was
weighed and not built: the networks a home uses are the ones the API's own
machine is on.
