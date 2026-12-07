# UnvBloc

One Android app (Python + Kivy) for your social accounts. Your feed reads like a **group chat**, with
separate tabs for **friend requests**, **chats**, **reels**, and a **composer** that posts to one or all
connected accounts.

Version 0.1: Mastodon and Bluesky work for real; a Demo account lets you explore everything offline.

---

## Read this first: what is and isn't possible

UnvBloc only uses **official, documented APIs** and **never asks for your main password**.
Most large platforms do not offer third-party apps access to a personal feed, friend requests or chats,
and tools that get around that (scraping, reusing session cookies, unofficial APIs) break the platforms'
terms, get accounts banned, and put your credentials at risk. UnvBloc does not do this.

| Platform | Feed | Requests | Chats | Post | Status |
|---|---|---|---|---|---|
| **Mastodon** | yes | follow requests (accept/decline) + new followers | yes (direct messages) | yes | **Working** |
| **Bluesky** | yes | new followers | yes (needs an app password that allows DMs) | yes | **Working** |
| **Demo** | sample | sample | sample | fake | Working (offline) |
| Telegram, Reddit, YouTube, Snapchat | | | | | Planned / limited (official APIs exist) |
| Facebook, Instagram, WhatsApp | | | | | Only Pages / Business accounts via Meta APIs; personal use not available |
| X, LinkedIn, TikTok | | | | | Very limited or paid APIs |

The app shows this list under **Accounts > Not available yet**.

## The tabs

- **Feed**: all posts from all accounts in one stream, oldest at the top, newest at the bottom, with day
  dividers and a coloured platform tag on every message. The chips at the top filter by platform.
  **+ Post** opens the composer.
- **Requests**: separate from the feed. "Waiting for your answer" (accept / decline) and "New followers".
  The tab shows a count.
- **Chats**: conversations from every platform in one list (unread count shown). Tap one to read and reply.
- **Reels**: video posts collected from your feeds. A master switch turns the whole tab on/off, and a chip
  per platform includes/excludes that platform. Tap a reel to play it in your browser or the platform app.
- **Accounts**: connect, disable (keeps the account but hides it everywhere) or remove accounts.
- **Composer**: choose any or all accounts, write once, post. The counter uses the strictest limit among the
  selected platforms (Bluesky 300, Mastodon 500), and you get a per-account success/failure report.

## Run on your computer (VS Code)

Requires **Python 3.10 - 3.13** (3.12 recommended).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt
pytest -v            # core logic tests (no window)
python main.py       # phone-shaped preview window
```

In VS Code: open the folder, **Python: Select Interpreter** -> `.venv`, press **F5**.

**Try it without accounts:** Accounts tab -> **Add Demo**.

### Connecting real accounts
- **Mastodon:** Accounts -> Add Mastodon -> enter your server (e.g. `mastodon.social`) -> **Open page** ->
  approve -> copy the code shown -> paste -> Next. You never type your password into UnvBloc.
- **Bluesky:** create an **App Password** at bsky.app -> Settings -> Privacy and security -> App passwords
  (tick *Allow access to your direct messages* if you want chats). Use handle + app password. You can revoke
  it any time without changing your real password.

## Build the Android app (APK)

Buildozer builds Android apps from Python, but it only runs on **Linux** (macOS works only with manual
setup). Easiest options:

**A. Docker (works on your Mac):**
```bash
# install Docker Desktop first, then from the project folder:
docker run --rm -v "$PWD":/home/user/hostcwd -v "$HOME/.buildozer":/home/user/.buildozer \
  kivy/buildozer android debug
# result: bin/unvbloc-0.1.0-arm64-v8a_armeabi-v7a-debug.apk
```
The first build downloads the Android SDK/NDK and takes 20 - 40 minutes; later builds are much faster.

**B. GitHub Actions (no local setup):** push this project to GitHub, then Actions -> *Build Android APK* ->
Run workflow, and download the APK from the run's artifacts (`.github/workflows/android.yml`).

**Install on a phone:** copy the APK over, allow "install unknown apps" for your file manager, open it.
Or with USB debugging: `adb install bin/*.apk`.

Debug APKs are for testing. For the Play Store you need a signed release build
(`buildozer android release`), a keystore, and a current target API level.

## Security design

- Official OAuth / app-password sign-in only; **no scraping, no unofficial APIs**.
- HTTPS enforced for every request; timeouts and a 10 MB response cap; only `https` media URLs are loaded;
  only `http(s)` links are opened.
- Tokens are stored in the OS keychain on desktop, or in a `0600` file in the app's private storage
  (sandboxed per app by Android). They are never logged and never shown in error messages.
- Remote text is displayed as plain text (HTML is stripped; Kivy markup is not enabled for user content).
- A failing account never blocks the others; errors are shown per account.
- Mastodon app registration is created per server at login with minimal scopes (`read write follow`).

## Project layout

```
main.py                       entry point
buildozer.spec                Android build config
unvbloc/core/                 no Kivy here: testable logic
  models.py  http.py  storage.py  textutil.py  service.py
  providers/ base.py mastodon.py bluesky.py demo.py planned.py
unvbloc/ui/                   Kivy UI
  app.py (controller)  widgets.py  layout.kv  theme.py
tests/                        pytest suite for the core
```

### Adding a platform
Create `unvbloc/core/providers/<name>.py` with a class extending `Provider` (set `key`, `label`, `color`,
`capabilities`, implement `login_start/login_next` and the `fetch_*`/`publish` methods you support), then add it
to `PROVIDER_CLASSES` in `providers/__init__.py`. The UI picks it up automatically.

## Known limitations (v0.1)

- Updates arrive by refreshing (button, and automatically every 2 minutes **while the app is open**).
  Push-style notifications while the app is closed need an Android foreground service. Roadmap.
- Text-only posting (no image/video upload yet); links in Bluesky posts are plain text.
- Avatars are letter badges; only the first image/preview of a post is shown.
- Reels open in the browser / platform app instead of an in-app player.
- The Kivy UI and Android build were written without access to a device in the authoring environment: expect
  some layout tuning on first run. The core logic is covered by automated tests.
- Token storage on Android uses app-private storage; the Android Keystore is a planned hardening step.

## Roadmap
1. Foreground-service notifications for new chats and requests.
2. Telegram and Reddit providers.
3. Media upload, avatars, in-app video, link facets for Bluesky.
4. Android Keystore-backed secrets, biometric app lock.
5. Per-platform mute / keyword filters and scheduled posts.
