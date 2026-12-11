# gvoice-cleanup

**Clear out years of old Google Voice voicemails, texts and spam, automatically.**

Google Voice has no "select all" button. If you have hundreds or thousands of
old voicemails and spam messages, the only way to delete them is one at a
time: open it, click the menu, click Delete, confirm. Again and again.

gvoice-cleanup does those clicks for you. You tell it how many days to keep
(31 by default). It deletes everything older than that and leaves everything
newer alone. You can run it once to clear the backlog, then let it run every
month to keep things tidy.

It was built for one person's account, where it deleted about 3,800 old items
(930 voicemails, about 390 text conversations and about 2,450 spam items) in
one evening.

---

> ## ⚠️ Deleting is permanent
>
> Google Voice has no trash can. Anything this tool deletes is gone for good.
> Google's own delete box says so: *"It's permanent and cannot be undone."*
>
> - **Always do a practice run first** (step 6 below). It deletes nothing and
>   shows you exactly what would go.
> - **Save anything you care about first.** [Google Takeout](https://takeout.google.com/)
>   can download a copy of all your Voice data. Choose only "Voice".

---

## What it does, in plain words

- It opens Google Chrome and goes to [voice.google.com](https://voice.google.com),
  just like you would.
- It looks through **Voicemail**, **Messages** (whole text conversations) and
  **Spam**. You can choose which of the three.
- For each item older than your cutoff, it clicks the item, chooses
  **Delete**, and confirms. You can watch it happen.
- If it can't read an item's date, it leaves that item alone. Today's items
  (which show only a time) are always left alone.
- It writes a log file listing every item it deleted.

It does **not** need a Claude account, an API key, or any paid service. It
runs entirely on your own computer.

## What you need

- A Windows, Mac or Linux computer
- [Google Chrome](https://www.google.com/chrome/)
- [Python](https://www.python.org/downloads/) 3.9 or newer. On Windows, tick
  **"Add python.exe to PATH"** when you install it.
- Your Google Voice set to **English**. The tool reads dates like "Nov 18,
  2:21 PM", which only works in English.

## About passwords ("credentials")

**The tool never asks for, stores or types your Google password.** Google
blocks sign-ins from programs like this one, so a saved password wouldn't
work anyway.

Instead, you sign in yourself, once, in a Chrome window that the tool opens
(step 4). Chrome remembers that sign-in in a folder called `chrome-profile`.
From then on, the tool uses that saved sign-in.

**That folder is your credential.** Anyone who has a copy of it could open
your Google account. Keep it on your own computer, and never upload, email or
share it. If you ever lose track of it, sign out of that session from your
Google account's security page.

## Setup, step by step

You'll type a few commands into a terminal. On Windows, open **PowerShell**
(search for it in the Start menu). On a Mac, open **Terminal**.

**1. Download the tool.**
Click the green **Code** button at the top of this page, choose
**Download ZIP**, and unzip it somewhere easy to find, such as your Documents
folder. (If you use git, you can `git clone` it instead.)

**2. Go into that folder in the terminal.** For example:

```
cd Documents\gvoice-cleanup
```

(On a Mac: `cd ~/Documents/gvoice-cleanup`)

**3. Install it.** Copy and paste these lines, one at a time:

Windows:
```
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

Mac or Linux:
```
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

This sets up a private copy of Python just for this tool, and adds a
`gvoice-cleanup` command. Whenever you open a new terminal later, go to the
folder and run the `activate` line again before using the tool.

**4. Create your settings file.**

```
gvoice-cleanup init
```

This makes a file called `gvoice-cleanup.toml`. You can open it in Notepad
(or TextEdit) to change the settings, which are explained
[below](#settings). The defaults are fine to start with.

**5. Sign in to Google, once.**

```
gvoice-cleanup login
```

A Chrome window opens. Sign in to the Google account that has your Voice
number, check that you can see your Voice inbox, then **close that Chrome
window**. You won't need to do this again unless Google signs you out.

**6. Do a practice run. Nothing is deleted.**

```
gvoice-cleanup run --dry-run
```

Chrome opens and scrolls through your lists. At the end you'll see how many
items in each section would be deleted. A file in the `logs` folder lists each
one. Open it in Excel or Notepad and check that it looks right.

The real number can be a bit higher than the practice count, because Google
Voice only shows older items as newer ones are cleared away.

**7. Try a small real run.** This deletes just 25 items, so you can see it
working:

```
gvoice-cleanup run --max 25
```

You'll be asked to type `DELETE` to confirm.

**8. Run the full cleanup.**

```
gvoice-cleanup run
```

Type `DELETE` to confirm, then let it work. **Keep the Chrome window open and
visible**, and keep the computer awake. It deletes roughly 10 items a minute,
so a big backlog can take a few hours. You can stop at any time with
**Ctrl+C**. Anything already deleted stays deleted, and running it again picks
up where it left off.

When it finishes, it reloads each list one more time and tells you whether
anything older than your cutoff is left.

## Settings

All settings live in `gvoice-cleanup.toml`. Open it in any text editor.

| Setting | Default | What it means |
|---|---|---|
| `days_to_keep` | `31` | Keep this many days. Anything older is deleted. |
| `sections` | all three | Which lists to clean: `"voicemail"`, `"messages"`, `"spam"`. Remove any you want left alone. |
| `account_email` | empty | Optional safety check. Put your Google address here and the tool will refuse to delete anything if a different account is signed in. |
| `account_index` | `0` | Only matters if you're signed in to several Google accounts. It's the number in `voice.google.com/u/0/`. |
| `max_deletes` | `0` | Stop after this many deletions. `0` means no limit. |
| `profile_dir` | `./chrome-profile` | Where your saved sign-in is kept. |
| `log_dir` | `./logs` | Where the log files go. |
| `max_passes` | `6` | How many times to reload a list and look for more old items. |
| `delay_seconds` | `0.3` | A short pause between deletions. |
| `browser` | `"chrome"` | Leave as is. `"chromium"` is for advanced users. |
| `chrome_path` | empty | Only needed if the tool can't find Chrome by itself. |
| `headless` | `false` | `true` hides the Chrome window, but Google often blocks that. |

You can also change a setting for a single run from the command line.
For example:

```
gvoice-cleanup run --dry-run --days 90         # what's older than 3 months?
gvoice-cleanup run --sections spam --days 7    # empty spam older than a week
gvoice-cleanup show-config                     # see the settings a run would use
```

Run `gvoice-cleanup run --help` for the full list.

## Running it every month

Once the backlog is cleared, a monthly run keeps things tidy. The computer
must be on, and you must be signed in to it, at the scheduled time, because
Chrome needs your screen to open its window on. If it's off, the run happens
the next time you sign in (Windows) or is skipped until next month (cron).

**Windows.** In PowerShell, from the tool's folder:

```
.\scripts\register_task.ps1
```

That runs the cleanup at 3:00 AM on the 1st of each month. To choose another
day and time, or to schedule a practice run first:

```
.\scripts\register_task.ps1 -DayOfMonth 15 -Time "02:30"
.\scripts\register_task.ps1 -DryRun
```

If Windows says scripts are disabled, run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

What each run did is written to `logs\scheduled.txt`.

**Mac or Linux.** Use cron. Run `crontab -e` and add a line like this one,
with your own folder paths (there's a copy in `scripts/crontab.example`):

```
0 3 1 * * /path/to/gvoice-cleanup/scripts/run_scheduled.sh --config /path/to/gvoice-cleanup/gvoice-cleanup.toml
```

## Tips from real use

- **Keep the Chrome window visible.** Chrome slows down windows that are
  minimized or hidden behind others. The tool asks Chrome not to, but
  leaving the window in view (a second monitor is fine) keeps it fast.
- **It takes several passes.** Google Voice only shows older items after the
  page is reloaded. The tool reloads and goes around again by itself, up to
  `max_passes` times. If it says older items may remain, just run it again.
- **One stubborn item is normal.** If an item won't delete after 3 tries, the
  tool skips it and keeps going. It's listed as `failed` in the log.
- **It checks it's in the right list.** Before every deletion it makes sure
  Chrome is really showing the list it meant to clean. If not, it stops that
  list rather than delete in the wrong place.

## If something goes wrong

- **"This profile isn't signed in"**: run `gvoice-cleanup login` again. Google
  signs sessions out now and then.
- **The practice run finds items but nothing gets deleted**: check that
  Google Voice is set to English.
- **"5 errors in a row"**: Google has probably changed the Voice website. See
  the next section, or open an issue on this page.
- **"Wrong account"**: if you're signed in to several Google accounts, set
  `account_index` to 1, 2 and so on, or set `account_email`.

## Privacy

- Everything runs on your own computer. Nothing is sent anywhere except to
  Google, by Chrome, exactly as when you use Voice yourself.
- `chrome-profile/` holds your sign-in. `logs/` holds the names and numbers
  of the people whose messages were deleted. `gvoice-cleanup.toml` may hold
  your email address. All three are kept out of git by `.gitignore`. **Never
  share them.**

## For developers

### When Google changes the Voice website

Everything that depends on the page layout is in one block at the top of
`gvoice_cleanup/browser.py`:

```python
SEL = {
    "viewport": "cdk-virtual-scroll-viewport",
    "item": "li.list-item",
    ...
}
```

Open voice.google.com, use Chrome's **Inspect** on a list row and on the ⋮
menu, and update those selectors. Pull requests are welcome.

### How the code is laid out

| File | What's in it |
|---|---|
| `gvoice_cleanup/cli.py` | The commands: `init`, `login`, `run`, `show-config` |
| `gvoice_cleanup/config.py` | Settings: defaults, then the settings file, then command-line options |
| `gvoice_cleanup/cleaner.py` | The delete loop: passes, retries, the right-list check, logging |
| `gvoice_cleanup/browser.py` | The only part that knows about the Voice web page (Playwright) |
| `gvoice_cleanup/dates.py` | Reading the dates Voice shows |

### Tests

```
pip install -e ".[dev]"
python -m playwright install chromium   # only for tests/test_browser.py
pytest
```

`tests/test_cleaner.py` runs the delete loop against a pretend Voice written
in Python. `tests/test_browser.py` runs the real browser code against a
pretend Voice web page (`tests/fake_voice.html`). Neither uses a Google
account.

Exit codes: `0` done, `1` cancelled, `2` setup or settings problem,
`3` not signed in or wrong account, `4` some items skipped,
`5` stopped because Chrome was on the wrong list.

## Disclaimer

This project is not affiliated with or endorsed by Google. "Google Voice" is
a trademark of Google LLC. Use it on your own account, at your own risk.
Automating a website may conflict with that site's terms of service, so make
sure you're comfortable with that before you use it. The authors are not
responsible for anything you delete.

## License

[MIT](LICENSE). Free to use, change and share.
