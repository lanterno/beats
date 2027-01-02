# The wall clock over https

The firmware reaches the API at an `http://` address on the home network
(`wall-clock/README.md` § Limitations). lifepete.com, and a copy of one's own behind a
proxy with a certificate, answer at `https://` alone, so the clock works with neither.

## Work

- [ ] `ApiClient` picks the client by the address: `WiFiClientSecure` with the certificate
  bundle that comes with the ESP32 core for `https://`, and the plain one for `http://`.
  Never `setInsecure()`, which takes any certificate.
- [ ] The time has to be set before the first call, since a certificate is checked against
  it: `setup()` waits for NTP, and the display says so.
- [ ] `API_BASE_URL` in `config.h` starts as an `https://` address, and the README says when
  `http://` will do: a network that is one's own.
- [ ] Tried on a real board: the memory a TLS connection takes beside the e-ink buffer, and
  what a poll every ten seconds costs the battery. One connection kept open may be needed.
