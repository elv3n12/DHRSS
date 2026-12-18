# Build and test DHRSS

For installation and listening, start with the [user guide](../README.md#quick-start). These notes cover local development and packaging.

## Run the tests

On Linux or macOS, run this from the repository root. Tests use synthetic audio, simulated players and local loopback servers. They require neither a Spotify account nor a physical player.

```sh
PYTHONPATH=bridge python3 -m unittest discover -s tests
```

The accelerated six-hour test uses a simulated clock and counts 5,715,360,000 bytes of PCM without writing an audio file. See [hardware results](COMPATIBILITE.md) for what has actually been heard on a player.

## Keep a release in sync

Use the repository's `VERSION` file as the source for the version shown in the menu and included in all three ZIPs. Before packaging, update the README, both setup sheets, the platform guides, app screenshots if controls have changed, and the download links and structured data in `site/index.html`. Keep experimental features separate from what listeners can use.

Run this check from a full source checkout.

```sh
python3 installer/check_release_docs.py --tag "v$(cat VERSION)"
```

The check covers download targets, version references, local links and setup labels. The desktop builds and Pages deployment both run it. Build on a release branch, publish the archives and SHA256SUMS for the tested commit, then fast-forward main. Pages checks all four public download URLs before replacing the live site. After deployment, compare fresh downloads with the checksums and test the setup guide from the ZIP.

## Build a desktop app

Build on the target operating system with Python 3.12 and Tk. Start in a clean checkout with no existing `dist` directory. The GUI self-test needs a graphical desktop session. It checks Preferences, player options, the menu and Live Monitor without starting Soloist or enabling Launch at Login.

### Mac with Apple silicon

Install Apple's command-line tools and a Python distribution with Tk.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r installer/desktop-requirements.txt
.venv/bin/python bridge/desktop.py --self-test
.venv/bin/python installer/build_desktop.py
```

### Windows x64

Run the following in PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r installer/desktop-requirements.txt
.\.venv\Scripts\python.exe bridge\desktop.py --self-test
.\.venv\Scripts\python.exe installer\build_desktop.py
```

Run the desktop script without `--self-test` to open the app from source. **Launch at Login** is available in packaged builds only. On Mac it creates the user LaunchAgent `io.github.elv3n12.dhrss.plist`. On Windows it creates a shortcut in the user's Startup folder. Turning the option off removes that item.

The builder runs the packaged self-test and writes the app and ZIP to `dist/`. Check that the ZIP contains `START_HERE.txt` and third-party notices. Never include a Soloist archive, executable, account data, personal settings or logs in a release.

## Desktop components

- `bridge/desktop.py` coordinates Preferences and `tray.py` provides the native menu. Mac controls in `mac_preferences.py` queue edits for the controller to avoid blocking the interface. Activation commits the current field before starting the service. `monitor.py` computes channel peaks after HTTP writes and keeps counters and six recent messages in memory.
- `profiles.py` reads player capabilities separately from current availability. The Pioneer profile requires a matching model, WAV support and eISCP confirmation of the Network selector. Settings store the selected profile and effective mode separately. Before taking control, DHRSS checks an identity derived from manufacturer, model and UPnP identifier where available.
- `client_setup.py` reuses a local Soloist copy, migrates an older selection or downloads the client directly from Spotify. Windows checks the Spotify AB Authenticode signature and required commands. The Mac automatic download must match the pinned SHA-256. A user-selected Mac import checks the archive layout and Linux ARM64 executable type. Only use files from [Spotify's official downloads](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates).
- `mac_engine.py` prepares a temporary ARM64 Linux guest with [vfkit](https://github.com/crc-org/vfkit), a Debian kernel and private PipeWire instance. The guest has 640 MiB of memory. Separate serial channels carry control and PCM. Only the private `etat` folder is shared over virtiofs. The offline check runs without that share or networking and looks for 11,025 reference stereo frames. The Mac package excludes the Windows capture module and PortAudio.
- `mac_pairing.py` advertises initial Spotify Connect discovery on the Mac's route to the player. It accepts peers in the Mac interface's IPv4 /24 and forwards to the guest discovery endpoint. A valid Soloist playback response closes the temporary forwarding service. The WebSocket control endpoint stays inside the guest.
- `desktop_audio.py` selects the dedicated Windows VB-CABLE endpoints. The [WSL 2 audio experiment](https://github.com/elv3n12/DHRSS/blob/main/docs/WINDOWS-AUDIO.md) runs separately from the desktop app. The desktop app saves settings in `reglages.json`. Builds that support `setup-api-key` receive the Spotify Soloist Key through standard input. Keep keys out of process arguments and settings.

## Linux and shared streaming components

- `install.py` builds a private [Linux installation](LINUX.md). The manifests in `installer/*.json` record Debian 13 package paths and SHA-256 hashes. If versions leave the mirror, refresh the manifests from official indexes and repeat the PCM test on both architectures. Retain digest verification.
- `audio_engine.py` runs a private PipeWire instance on Linux and outputs S24LE stereo. `service.py` manages the process. The relay rotates two 1 MiB log files and sets a 100 MB Soloist playback cache.
- `relay.py` manages sessions. `upnp.py` controls the selected MediaRenderer. `pioneer.py` adds eISCP checks. `serveur_musique.py` publishes a one-track catalog.
- `wav_stream.py` serves a live WAV without Content-Length. RIFF size fields use `0xffffffff`. Seeking is unavailable. `infos_piste.py` collects track details and caches cover JPEGs from `i.scdn.co` in memory. DHRSS sends metadata as DIDL-Lite.

## Network boundaries

The computer and player must be reachable over a trusted private IPv4 network. Discovery uses SSDP multicast on UDP 1900 and Spotify's local discovery service. The operating system assigns separate HTTP ports to the catalog and WAV stream. The Pioneer profile also uses TCP 60128. UPnP control URLs must point to the selected player. Soloist WebSocket control listens on loopback.

HTTP requests are filtered by player IP. Audio and artwork travel unencrypted. Keep these ports off the public internet. Use simulated players and synthetic signals for contributions.
