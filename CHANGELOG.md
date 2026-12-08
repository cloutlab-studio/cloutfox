# Changelog

## [3.5.0] - 2026-12-08

### Added
- The stdio MCP server installs with `uvx --from git+https://github.com/cloutlab-studio/cloutfox cloutfox-mcp`, for clients that start MCP servers as a command. The README shows the config.
- A CloutFox search page: new tabs open it, and so does a profile without start pages and without tabs from the last session. Enter searches with DuckDuckGo by default, Google is a button; Settings → Launch turns the page off or makes Google the default. The page follows the light or dark panel theme, is served on `127.0.0.1` and sends a search through the profile's proxy. The page does not open in tabs created by an agent, a download or the fingerprint check, and not during a warm-up.
- A dark theme for the panel. Settings → Interface offers System, Light and Dark, the rail footer has a quick theme button, and the choice lives in `settings.json`. The window background follows the theme before the page paints. System follows the OS. The night palette is neutral graphite: page structure sits on dim rules, and only buttons, switches and dialogs keep bright bone edges, so what you can press stands out. The live ticker turns black with light type at night instead of a yellow band.
- The theme switch wipes in from the control with the View Transition API; reduced motion, a background window and older engines switch at once.
- The interface in German, Spanish, French, Polish and Ukrainian, next to English and Russian. The Windows setup speaks 14 languages.
- A progress bar above the profile list while the Camoufox browser (about 1.3 GB) or the Chrome engine downloads, with the percentage and megabytes.

### Changed
- CloutFox starts in English on every system until another language is picked in Settings → Interface; the language switch left the rail. The Windows setup follows the Windows display language and falls back to English, not Russian, and no longer reuses the language of an earlier install.
- Browser actions over the API refuse selectors longer than 2,000 characters and URLs longer than 8,000.
- Settings moved to the bottom left of the rail as a wide button, with the theme button next to it and sound and command above, so browser settings and the theme no longer get lost in the navigation.

### Fixed
- Camoufox profiles did not start on Windows where Smart App Control or another application control policy blocks unsigned native modules: fpgen failed to load `indexed_zstd` ("DLL load failed"). A zstandard reader now stands in for it.
- Check Proxy marked working SOCKS proxies as dead (the old check had no SOCKS support), broke on logins with special characters and relied on one often slow service. It now uses the same network stack as Check IP and asks four IP services at once.
- File dialogs opened in the install folder, so saving diagnostics with the suggested name failed with "access denied" on Linux packages. They now open in Downloads.

## [3.4.1] - 2026-12-04

### Added
- A dedicated update window shows the download percentage and size, the checksum check, the install stage and the restart. A failed update stays open with the error, "Try again" and the release page.
- Settings → About shows when updates were last checked.

### Fixed
- The automatic update check did not run after turning it on at the first start, after unlocking with a master password, or when the switch was turned on in Settings. It now starts immediately after that answer and at every app start, and keeps checking hourly while the app stays open.
- On Windows, the setup now shows its own progress window after CloutFox closes instead of installing silently.

## [3.4.0] - 2026-12-04

### Added
- The AI agents page now has Claude Code, Codex, Gemini CLI and OpenCode in the main group, and Cursor, VS Code and Copilot, Claude Desktop, Cline, Roo Code, Kilo Code, Kiro, Zed, Windsurf and Devin, Qwen Code, Amp and LM Studio under Other agents.
- Connect on the AI agents page writes the client's config (Codex TOML, JSON for the rest) or runs its own `mcp add` command (Claude Code, OpenCode, Kilo Code). A confirmation names the file or command, an existing file gets a `.cloutfox.bak` backup, writes are atomic and checked before saving, and nothing is written outside the home folder. The REST API and MCP stay read-only.

### Changed
- The Claude Code snippet uses `--scope user`, so one command connects CloutFox for every project.
- The VS Code snippet moved to `~/.copilot/mcp-config.json` with the `mcpServers` key, shared with Copilot CLI. VS Code 1.146+ reads it; the older `.vscode/mcp.json` with `servers` is deprecated.
- OpenCode uses `mcp.servers` and `oauth: false`, as OpenCode 2.x expects.

### Security
- The panel window pins the origin of its own page: a page on another local port can no longer load next to the bridge. The token-less API rejects cross-site requests (`Sec-Fetch-Site`), so a website cannot start browsers or export cookies through a GET.
- A profile's IP change link is called only on public hosts, without redirects and without a proxy from the environment: it can no longer reach this machine or the local network.
- Encrypted streams bound every chunk, Argon2id parameters are bounded, and a damaged `vault.json` or `profile_keys.json` no longer crashes unlocking. Downloads and logs are created owner-only; downloads check free space and refuse files over 256 MB after saving.
- Profile ZIP import bounds `profile.json`, skips symlinks when exporting, and extension folders with symlinks are refused. Self-destruct deletes symlinks instead of shredding their targets. Wireproxy, Chrome engine and update downloads have size limits.

### Fixed
- `request_human` keeps at most 50 pending requests and 200 answers, and the per-profile agent log is capped at 2 MB with old entries dropped. Daily app logs are pruned after 14 days.
- Cookie import, export/import paths, human request reasons and localStorage writes have size limits.

## [3.3.1] - 2026-12-03

### Fixed
- The studio cursor did not appear on Windows. The panel turned it on only when the browser reported a fine pointer, and Qt WebEngine on Windows reports a coarse or touch pointer on many machines, reduced motion included. The cursor now appears with the first mouse move after it is turned on, and reduced motion keeps the pointer while dropping the lagging ring.

### Changed
- The studio cursor is off by default. This version turns it off once on existing installs too; Settings → Interface turns it back on.

## [3.3.0] - 2026-12-03

### Added
- Row menu ⋮ → "Check fingerprint" on a running profile: user agent, platform, engine, system fonts, WebGL, the automation flag, screen, CPU cores, and the timezone and language against the exit IP, each marked OK, Note or Leak. The browser is read in a background `about:blank` tab no site sees; CreepJS and BrowserLeaks open from the same dialog for a deeper look. REST `GET /browser/{name}/fingerprint-check`, MCP `check_fingerprint`.
- "Many profiles" → "From a file" moves profiles from AdsPower, Dolphin Anty, GoLogin, Multilogin and similar tools: CSV, a text table, Excel `.xlsx` or JSON. Tiles with each tool's name and a monogram in its colour show how to export from it. It shows the recognized columns, a sample and the rows it had to change before creating anything, brings over names, proxies, cookies, tags, groups as folders, notes, OS and start pages, and adds the cookies in the background. Fingerprint settings and account passwords stay behind. REST: `POST /profiles/import-file`.
- `browser_fill_form` fills several fields in one call: text into inputs and text areas, `true` or `false` for checkboxes and radios, an option value or label for selects. It stops at the first field that fails and says how many were filled.
- `browser_wait_for` waits for the tab's URL to contain a text (`url`, for a redirect after a login) and for a network response (`response`, returns its status). A response that arrived after the agent's last action counts, so the wait right after a click does not miss a fast reply.
- `browser_screenshot` takes a `selector` to capture one element, such as a captcha or a chart.
- Page actions (`browser_navigate`, `browser_click`, `browser_type`, `browser_press`, `browser_fill_form` and the rest) take `changes: true` and return what they changed on the page as `+` and `-` lines of the compact snapshot, or the whole compact snapshot when they opened another page. An agent no longer needs a separate snapshot call after each step.
- `export_cookies` and `import_cookies` work on a running profile through its browser, so an agent no longer stops the profile for them; the panel's cookie dialog too. `export_cookies` takes `domain` to keep one site's cookies and its subdomains'.
- `browser_storage` reads the localStorage of the sites open in tabs, and `browser_set_storage` sets, removes or clears keys on the active tab's site.
- Page actions report a human check: when the tab shows a Cloudflare page, Turnstile, reCAPTCHA, hCaptcha, DataDome, PerimeterX, Arkose or an AWS WAF captcha, the reply carries `challenge` with its kind, read from the title and the frame addresses, so an agent knows to call `request_human` instead of clicking at it.
- `browser_snapshot` takes `find` (only the lines with a text, under their sections), `selector` (one element's subtree), `changes` (only what differs from the previous snapshot) and `offset` (the next part of a long page, from `next_offset`).

### Changed
- `browser_snapshot` returns a compact view by default: layout wrappers, URLs and text repeated inside buttons and links are left out, a paragraph with its links is one line, links read `[text](e12)`. On the pages we measured it is 4 to 7 times shorter than the full tree with the same refs and text. `mode: "interactive"` keeps only what can be clicked or typed into, under its headings, and alerts; `mode: "full"` gives the previous output. Every view is built in CloutFox from the same tree Playwright reads in its isolated world, so a site sees nothing new.
- The window runs on PySide6 (LGPLv3) in place of PyQt6 (GPLv3), with Qt 6.12. The builds as a whole are no longer bound by the GPL; CloutFox's own code stays MIT. Profiles, settings and the panel stay as they were.

### Fixed
- Imported cookies that expire more than 400 days ahead (common in exports from other tools, often 2038) were silently dropped: Firefox refuses them instead of shortening them. Their expiry is now cut to 399 days on import, which is as long as browsers keep a cookie anyway.

## [3.2.0] - 2026-12-03

### Added
- `browser_snapshot` marks every element with a ref (`e12`, or `f1e3` inside an iframe) and now includes iframes, so captcha and payment frames are visible. Every tool that takes a selector accepts the ref, so agents no longer need to guess CSS or role selectors.
- `browser_download` saves a file through the profile's own browser: click a link, or open a URL in a background tab with the profile's proxy, cookies and TLS fingerprint. It returns the saved path and, for logs, JSON and CSV, the text. `browser_downloads` lists what the browser downloaded.
- `browser_console` and `browser_network` show the console messages, uncaught page errors and requests of the active tab (or all tabs), for debugging a page without opening its developer tools. The Chrome engine keeps page console calls hidden from DevTools, as sites check for that, so there the console shows only the browser's own messages.
- ⋮ → "Open downloads" opens the folder where the profile's browser keeps its downloads.
- `browser_wait_for` waits for an element to disappear (`state: hidden`) or for the page to go quiet (`load_state: networkidle`).

### Fixed
- With a few folders, the filter list in the side rail was cut off in a window of the default height. The folder tree and the filters now scroll on their own, and in a window lower than 760 px the two counters at the top give way (the page header shows the same numbers).
- `npm run dev` stopped on the start screen: the mock bridge answered every property, `then` included, so the page waited for it forever.
- Files downloaded in a profile were deleted when the browser closed: Playwright kept them in its temporary folder under random names. Every download now lands in `~/Downloads/CloutFox/<profile>` under its own name (`CLOUTFOX_DOWNLOAD_DIR` moves it).

### Changed
- The timezone and locale column says "Timezone by IP" and "Language by IP" instead of "Follows IP" twice.
- The folder and filter lists in the side rail share one row height, one counter size and one heading style.
- The AI agents page shows where to paste the command in the interface language, and the example prompt is no longer in italics.
- The automatic update hint names the server it asks (`software.cloutlab.studio`, GitHub as the fallback) and the checksum check.

### Security
- Importing a profile ZIP, installing an extension and restoring a backup check the archive before unpacking: an archive that unpacks to more than its limit, or would leave less than 1 GB free on the disk, is refused with nothing written. A small crafted archive could fill the disk before.
- The panel window refuses to navigate anywhere but its own local server before the page loads. Before, a foreign page was sent back only after it had loaded and run its scripts next to the panel's bridge.

## [3.1.3] - 2026-11-21

### Upgrading
From 3.1.2 or earlier, update once in the way that fits your copy; after that the button and the system update do the rest.

- **Windows, setup exe for your user** (the default): **Install update** works. The setup closes CloutFox and its browsers, installs 3.1.3 and opens it again. This one time the profiles close without saving their tabs, so stop them first.
- **Windows, setup exe for all users, or the MSI**: the button in 3.1.2 cannot update these copies and does nothing. Download `CloutFox-3.1.3-setup-x64.exe` or `CloutFox-3.1.3-x64.msi` and run it once.
- **Windows zip**: close CloutFox, unpack the new zip in place of the old folder. The button in 3.1.2 would install the setup version in a separate folder instead.
- **Fedora** with the CloutFox repository already added: `sudo dnf upgrade --refresh`. The 3.1.2 packages in it were unsigned and `dnf` refused them; 3.1.3 is signed. Without the repository: **Install update** in the app, or `sudo dnf install ./cloutfox-3.1.3-1.x86_64.rpm`. Then close CloutFox and open it again: 3.1.2 does not restart itself. **openSUSE**: `sudo zypper install ./cloutfox-3.1.3-1.x86_64.rpm`, the button in 3.1.2 needs `dnf`.
- **Ubuntu, Debian**: `sudo apt update && sudo apt upgrade` if the repository is added; otherwise **Install update** or `sudo apt install ./cloutfox_3.1.3_amd64.deb`. Then close CloutFox and open it again.
- **AppImage**: **Install update** replaces the file; close CloutFox and open it again.
- **tar.gz**: download the new archive and unpack it in place of the old folder.

### Added
- "Install update" finishes the job: after a confirmation CloutFox stops the running profiles (they keep their tabs), installs the new version and opens again. On Windows the setup runs once the app has closed, for the same user or all users as the first install, and an MSI install updates through the MSI; a deb or rpm goes through `apt` or `dnf` behind the password prompt; an AppImage replaces its file. A zip or tar.gz copy gets the release page.
- Installing the .deb or .rpm adds the CloutFox repository (`software.cloutlab.studio`), so the system update and the software center bring new versions. `repo=no` in `/etc/default/cloutfox` skips it; a deleted repository file stays deleted; removing the package removes the repository.
- When the system updated CloutFox while it was open, the bar above the list says so and offers "Restart".
- The update check reads `software.cloutlab.studio/latest.json`, which carries the version and the SHA-256 of every file. The GitHub API is the fallback: it allows 60 requests an hour per address, which a provider's shared address runs out of.

### Fixed
- The rpm repository served unsigned packages, so `dnf` with `gpgcheck=1` (the command on the repository page) refused to install them, and zypper refused the repository without signed metadata. Packages and `repomd.xml` are signed now, and the workflow fails if they are not.
- The Windows setup, started from an update in 3.1.2 while CloutFox was open, now stops CloutFox and its browsers first and starts it again afterwards, instead of failing on files in use. On a copy installed for all users (the setup or the MSI) that silent per-user setup stops without installing, so no second copy appears; install 3.1.3 there by hand once.
- A panel whose renderer crashed stayed blank until the app was restarted. Since 3.1.0 the crash handler and the start watchdog were never attached to the window, so the window looked frozen while profiles kept running behind it. The panel now reloads after a crash again, and the reload limit starts over after ten quiet minutes.
- Starting CloutFox a second time (a double click on the shortcut, the menu entry while the window is still coming up) opened a second window on the same profiles. That window had no API, both wrote the same profile list, and it removed the first window's one-time profiles. Now the second start brings the open window forward and exits.
- The window now runs with the CloutFox app id, so on Wayland it groups with its menu entry and shows its own icon.
- If the API port is taken by another program, the log and the panel say so; before, the log said the API was available.
- Logging out or `kill` closes CloutFox like the window's close button on Linux: browsers stop and save their tabs, encrypted profiles are packed.
- The proxy bridge (SOCKS5 with a password, WireGuard, the Chrome engine) checks who owns a connection off its network loop, so pages no longer wait on that check, and Windows remembers the answer per browser process for 30 seconds.
- The activity log no longer shows Camoufox's warning about a custom fingerprint on every launch.

## [3.1.2] - 2026-11-16

### Added
- Updates in the app: after the first-start question, CloutFox asks GitHub once a day for a newer version and shows a bar above the profile list with "Install update". The button downloads the release file, checks its SHA-256 against `SHA256SUMS` and starts the installer: the Inno setup on Windows, `apt` or `dnf` through the polkit password prompt on Linux, and a running AppImage is replaced in place. Settings → About keeps the manual check; Settings → Interface holds the switch for the automatic one. Nothing about the computer is sent, and CloutFox never replaces itself silently.
- apt and dnf repositories on GitHub Pages at `software.cloutlab.studio`: on a published release a new workflow builds the indexes, signs them with the packages key and deploys the site, so Debian, Ubuntu, Fedora and openSUSE users get new versions with `apt upgrade` and `dnf upgrade`.

### Fixed
- A failed stop or a killed app could leave a browser holding the profile, and every later launch then failed with an unreadable error. On Linux the launcher now kills the runner's whole process tree, the browser included.

## [3.1.1] - 2026-11-15

Nothing changes in the app since 3.1.0.

### Fixed
- The Arch install check in the release workflow upgrades the whole container (`pacman -Syu`) instead of single packages. A rolling Arch refuses a partial upgrade now that openssl 4.1 breaks the image's own libarchive and pacman, which stopped the 3.1.0 draft release.

## [3.1.0] - 2026-11-15

### Added
- Folders: put profiles into folders up to three levels deep, drag a row onto a folder in the rail, or use "Move to folder" in the row menu and in the bulk bar. An empty folder stays until you delete it; deleting one moves its profiles one level up. Folders travel with a ZIP export, and the API filters with `GET /profiles?folder=`.
- Settings → About: save a diagnostics archive (version, logs, process list, settings, the panel's own numbers) with one button and open the data folder. No passwords, proxies, cookies, WireGuard configs or tokens go into it.
- The panel now says how heavy it is: the renderer's heap, node count and scaling go into the log, a window that never comes up is reloaded twice and logged, and after a renderer crash the panel says so instead of starting silently over.

### Fixed
- Windows: deleting a tree clears the read-only attribute and retries a file another process holds, so a deleted or replaced profile no longer leaves files behind.
- Windows: packing an encrypted profile retries after a stop, and a failed pack keeps the newer unpacked copy instead of deleting it.
- Windows: stopping a profile waits 15 seconds for a clean close instead of 2, so a heavy profile saves its tabs.
- Windows: the cookie tool and the browser runner no longer flash a console window from the installed app.
- Windows: the proxy bridge refuses connections from another OS account, as it already did on Linux.
- Panel: a renderer that keeps dying reloads with a growing delay, at most five times.
- Security: profile data folders and the files with proxies and keys are read-only for their owner (0700 and 0600), not for every user of the machine.

### Changed
- The checks run on every pushed branch, not only on `main`.
- The committed panel is rendered in a browser on every push: the profile list, the folder tree, the command palette, screenshots at two window sizes.
- Windows CI launches an encrypted profile with a Cyrillic name twice through a real browser and checks that its container is repacked, its tabs are kept and no process or unpacked folder is left.

## [3.0.0] - 2026-10-30

The first release: https://github.com/cloutlab-studio/cloutfox

### Added
- Ready-made builds: exe and msi installers and a zip for Windows; deb and rpm packages, an AppImage, a tar.gz and an AUR recipe for Linux. Python and every dependency are bundled, so there is nothing to install first. Data lives in `%LOCALAPPDATA%\CloutFox` on Windows and in `~/.local/share/cloutfox` on Linux.
- Camoufox downloads on first launch, with progress in the log; a Camoufox profile waits for the download and then starts on its own. Only one process downloads at a time.
- `cloutfox_app.py`: starts the app from any folder on any OS with data in `CLOUTFOX_HOME`; the builds, `run.sh` and `run_cloutfox.bat` call it. `CLOUTFOX_HOME` can also be set in `.env`.
- Errors that stop the app from starting go to `logs/crash.log` in the data folder (the Windows app has no console to show them).
- English and Russian interface. It follows the system language (Russian on a Russian system, English everywhere else); `CLOUTFOX_LANG` and the switch in the panel override it.
- GitHub Actions checks on Linux and Windows: ruff, pytest, the panel and the browser stop on Windows. A release tag builds every package, installs each one on a clean system (Debian, Ubuntu, Fedora, openSUSE, Arch, Windows) and opens a draft release with `SHA256SUMS`.
- A panel in the Brutal style of the Cloutlab studio: a Qt WebEngine window (pywebview) with a Svelte interface. Pages for Profiles, Activity Log, AI agents and Settings, the profile editor next to the list, a `Ctrl+K` command palette and the `/`, `N` and Space keys, a ticker with running profiles, toasts with results, and the whole profile list without paging.
- Panel sounds (launch, stop, error, end of a warm-up or backup, an agent's request) and animations; Settings → Interface holds sound, volume, animation, cursor and language. The chosen language is remembered.
- Confirmation before removing a WireGuard tunnel, decrypting a profile, clearing the self-destruct password and removing an extension.
- Cookie warm-up: a profile visits a random part of the shared site list (or its own list) like a person, then closes. Row menu ⋮ → "Warm up cookies", a "Warm up" button for selected profiles, the site list in Settings, a counter in the profile's row, `POST`/`GET /browser/{name}/warmup`, MCP `warm_up_profile` and `warmup_status`.
- WireGuard for a profile in place of a proxy (through wireproxy 1.1.3, downloaded on first use and checked by SHA-256): row menu ⋮ → "WireGuard", "Check IP" through the tunnel, `PUT`/`DELETE /profiles/{name}/wireguard`, a `wireguard` field on the profile.
- Launching through a WireGuard tunnel into a private network with no internet exit: CloutFox recognizes such a tunnel by `AllowedIPs`, does not look for an exit IP, switches WebRTC off and skips the geo check. The timezone and language must be pinned.
- Browser extensions: a shared folder, a choice per profile, `GET /extensions`, MCP `list_extensions`, an `extensions` field on the profile. An extension belongs to an engine (Camoufox or Chrome): a profile sees and loads only its own, and the API refuses the others.
- The "Refuse a launch on geo mismatch" setting: before a launch the exit IP is checked against Cloudflare, ipinfo and ip-api.
- Scheduled backups to a chosen folder, encrypted with a master password; restore with `python -m src.services.backup restore`. The self-destruct password deletes them too.
- For agents: one-time profiles (`POST /browser/temp`, MCP `launch_temp_profile`), a per-profile log of agent actions, a request for human help (`request_human`) with a card in the app, one action in several profiles (`browser_broadcast`).
- Optional encryption: a master password with a sign-in screen and a recovery key (encrypts `profiles.json`, backups and profile keys), profile data encryption with the master password and/or a profile password, a self-destruct password.
- Settings in the side panel.
- Tags, status, notes, start pages and an IP change link per profile; filters by tag and status, search by tags and notes.
- The profile's row shows the time of the last launch, the exit IP and the country.
- "Many profiles": from a name template with a proxy pool, or from a list of `name;proxy;tags;note`.
- "Edit selected": proxies, status and tags in bulk. Cloning a profile from the row menu.
- REST: `POST /profiles/bulk`, `/profiles/import-list`, `/profiles/proxies`, `/profiles/{name}/clone`, `/profiles/{name}/rotate-ip`, `?tag=` and `?status=` filters. MCP: `create_profiles_bulk`, `clone_profile`, `set_proxies`, `rotate_proxy_ip`.
- An agent's request for help brings the CloutFox window to the front and keeps it on top until you answer, covers the panel with a card holding the request and plays a chime.
- On Linux the local proxy bridge accepts only programs of your own OS user. The WireGuard tunnel's proxy has a password, and the browser reaches it through the bridge. Proxy passwords never appear on the browser's command line, which every user of the computer can see.
- Camoufox profiles with a password-protected SOCKS5 proxy: the browser connects to a local bridge without a password, and the bridge signs in to the proxy.
- Windows: stopping a profile closes the browser cleanly, saves the tabs and packs an encrypted profile after the browser has closed.
