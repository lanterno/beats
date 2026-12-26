# LifePete for GrandTotal

A plug-in for [GrandTotal](https://www.mediaatelier.com/en/GrandTotal/), the invoicing app
for the Mac. It puts the billable sessions of freelance projects into *File → Import Time
Entries*, with their client, project, note and price. How somebody sets it up is
[site/docs/grandtotal.md](../../site/docs/grandtotal.md).

- `LifePete.grandtotalplugin/` is the plug-in, a folder that the Mac shows as one file.
  `index.js` is all of the code, and reads `GET /api/v1/billing/sessions` of the
  [public API](../../docs/public-api.md) with a key made in Settings. The text it shows is
  in `en.lproj` and `de.lproj`, by its English.
- `scripts/gen_pages.py` zips it into lifepete.com's `/docs/` at every deploy, where the
  docs page and GrandTotal's own update check find it.

A new release is a higher `CFBundleVersion` in `Info.plist`.

What it holds to:

- **All of the list or none.** When a page fails to load, the plug-in says so and gives
  GrandTotal nothing: a part of a month would be billed as if it were the whole.
- **Only what is billable.** Other sessions are not offered. They are in LifePete.
- **It writes nothing** to LifePete. GrandTotal itself remembers by a session's id which
  ones are on an invoice.
- An amount is a session's exact time at its rate. LifePete rounds the hours of
  each line in its report to 0.01 before it prices them, so the two can differ by up to
  0.005 h at the rate for each line.

```bash
node --test integrations/grandtotal/plugin.test.mjs
```

The tests run the plug-in whole, with GrandTotal's functions made up from its
documentation. It has not been opened in GrandTotal yet, which needs a Mac with the app.
