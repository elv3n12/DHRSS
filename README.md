# DHRSS · DLNA Hi-Res Streaming Server

**Stream Spotify Lossless to your DLNA music player.**

Your network player can play 24-bit music, but its built-in Spotify Connect still lacks a Lossless option. That happened to us with a Pioneer N-50AE. We built DHRSS so we could keep the player, its DAC and its original firmware.

DHRSS adds a new destination to Spotify Connect. Pick a song on your phone. Spotify Soloist plays it on your computer or NAS, and DHRSS sends the music to your hi-fi over your home network. Keep the computer or NAS awake while you listen.

## Downloads

**[Download for Mac](https://github.com/elv3n12/DHRSS/releases/download/v0.1.0-beta.6/DHRSS-macOS-Apple-Silicon.zip)** · **[Download for Windows](https://github.com/elv3n12/DHRSS/releases/download/v0.1.0-beta.6/DHRSS-Windows-x64.zip)** · **[Download for Synology & Linux](https://github.com/elv3n12/DHRSS/releases/download/v0.1.0-beta.6/DHRSS-Synology-Linux.zip)**

Open **START_HERE.txt** in your ZIP. On Mac and Windows, follow [Quick start](#quick-start). For a Synology NAS, Raspberry Pi or Linux computer, follow the [terminal setup guide](docs/LINUX.md). The x64 and ARM64 kit runs outside DSM Package Center.

[Project website](https://elv3n12.github.io/DHRSS/) · [Beta 6 release notes and checksums](https://github.com/elv3n12/DHRSS/releases/tag/v0.1.0-beta.6) · [Build from source](docs/DEVELOPPEMENT.md)

DHRSS is free and open source, with no daily listening limit. You need **Spotify Premium**, your own [Spotify Soloist Key](https://developer.spotify.com/dashboard/soloist) and a compatible player.

## Compatibility

Look for **Music Server**, **UPnP** or **DLNA** on your player. It needs to play a live stereo WAV stream at **24-bit / 44.1 kHz** with no fixed duration. Some devices play downloaded WAV or FLAC files but reject live streams.

| Your player | How to start playback |
| --- | --- |
| Pioneer N-50AE | Select **Network** and leave the queue empty. On Mac and Windows, DHRSS enables automatic playback and display updates when it recognizes this model on first setup. |
| Player that browses a music server | Open the live track on the player, then press play in Spotify. |
| Receiver with UPnP playback controls | Try the live track first. If DHRSS detects the right controls and WAV support, you can enable automatic playback. This may switch the receiver away from another input, including TV. |
| AirPlay, Bluetooth or Chromecast only | DHRSS requires a compatible DLNA or UPnP input. |

We heard music and saw track information and cover art on a **Pioneer N-50AE** using a Mac and a Synology NAS. Generic UPnP control has been tested with a simulator. Listening tests on a physical Windows PC and other player models are still pending. [See the test results or report your model](docs/COMPATIBILITE.md).

## Quick start

### 1. Install DHRSS

**Mac with Apple silicon** · Unzip the download and move DHRSS to Applications. The Mac app uses an isolated audio engine. It needs neither microphone permission nor BlackHole. Intel Macs are unsupported.

**Windows x64** · Extract the entire ZIP and keep the folder together. **Beta 6 requires [VB-CABLE](https://vb-audio.com/Cable/)**, even if you have WSL 2. Install the standard version. In Windows sound settings, set both **CABLE Input** under Playback and **CABLE Output** under Recording to **stereo, 24-bit, 44,100 Hz**. Keep your usual speakers as the default output. Reserve this cable for DHRSS because other audio sent to it can reach your hi-fi. Windows may request input permission for the virtual cable. DHRSS refuses to use a physical microphone as a fallback. Open `DHRSS.exe` inside the extracted DHRSS folder.

This is a beta. The Mac build has no Apple notarization and the Windows app has no publisher signature. If your system blocks the app, keep its protections enabled. You can [build DHRSS locally](docs/DEVELOPPEMENT.md).

### 2. Connect your player

1. Turn on the player. Open DHRSS on the same home network and allow local network access.
2. Choose your **Network player**. DHRSS scans automatically. If yours is missing, click the refresh arrow on Mac or **Scan again** on Windows. You can also choose **Enter IP address…** on Mac or type the player's local IPv4 address in the Windows player box.
3. Set **Device name in Spotify** to something recognizable, such as **Living Room**.
4. If your key is already **Saved**, skip to step 5. Otherwise, click **Get key** and follow [Spotify's instructions](https://developer.spotify.com/personal/documentation/soloist/concepts/authentication). Paste your key into the masked **Spotify Soloist Key** field. Keep it private.
5. In **Preferences**, switch **Activate Service** to **ON**. On the first run, DHRSS downloads Soloist directly from Spotify if it has no local copy. The Mac app also downloads and checks its audio engine. Allow a little extra time.

### 3. Play a song

Start with the amplifier volume low. Spotify can restore a previous playback level.

- If **Start playback from Spotify** is on, leave the player idle with an empty queue.
- If **Start playback from Spotify** is off or missing in the automatic profile, open **Music Server → Living Room → Living Room - Live 24-bit** on your player. Use the device name you chose.

In Spotify, open the device list, select **Living Room** and press play. On Mac, use the Spotify app on that Mac for the first connection. If playback was already running, pause and resume. Select **Lossless** in Spotify's quality settings for that device when available.

**Check the source quality in Spotify.** [Soloist supports Lossless up to 24-bit / 44.1 kHz](https://developer.spotify.com/blog/2026-08-13-introducing-spotify-soloist). Your player's WAV display shows the local stream format, which stays at 24 bits even for a 16-bit source. It cannot confirm the source resolution or bit-perfect playback.

## Everyday use

Click the waveform icon in the Mac menu bar or Windows notification area. Closing Preferences leaves an active service running. Check the version next to **About DHRSS** in this menu or in the **VERSION** file in your ZIP.

<p>
  <img src="docs/images/preferences.png" width="48%" alt="DHRSS preferences with a Pioneer N-50AE selected">
  <img src="docs/images/live-monitor.png" width="48%" alt="Live Monitor showing stereo levels and frames sent during a reference signal test">
</p>

| Menu | What it does |
| --- | --- |
| **Activate Service** | **ON** starts the service with your saved settings. **OFF** stops it. |
| **Preferences…** | Choose a player, name or playback options while the service is **OFF**. |
| **Live Monitor…** | Shows left and right levels, frames sent, buffering, added silence and the six most recent messages. |
| **Launch at Login** | Starts DHRSS with your saved settings when you sign in. Optional and off by default. |
| **About DHRSS · 0.1.0 beta 6** | Shows the installed version and opens this guide. |
| **Quit DHRSS** | Stops the service and closes the app. |

**Rename your device** · In **Preferences**, switch **Activate Service** to **OFF**, edit **Device name in Spotify**, then switch **Activate Service** back **ON**. On Mac you can turn it on immediately after typing. Select the new name in Spotify.

**Replace your key** · With the service **OFF**, click **Change key**, enter the new key and turn the service back **ON**. Leave the field blank to keep the saved key.

DHRSS chooses a profile and shows the controls your player supports. On the Pioneer N-50AE, **Update cover art and track info** can briefly interrupt the sound between tracks. Turn it off to keep the stream open and the first artwork on screen. Gapless playback is not guaranteed.

In **Advanced settings**, **Check setup** and **Import Soloist…** leave the service status unchanged. When several profiles are available, use **Player profile** to select one manually. Return to **Automatic (recommended)** to restore the playback switches.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| **Activate Service** returns to **OFF** | Startup failed. Read the status message, correct the problem, then switch it back **ON**. |
| Device missing in Spotify | Check that **Activate Service** is **ON**. Verify the device name, key and local network permissions. Use the same home network and avoid guest Wi-Fi. On Mac, try Spotify on that Mac first. |
| Spotify plays but the frame counter stays still | Open the live track manually or clear the player's queue for automatic playback. Pause and resume Spotify. |
| The counter advances but the meters stay flat | Check the active Spotify device. On Windows, check VB-CABLE and input permissions. Keep the amplifier low while troubleshooting. |
| The meters move but the hi-fi is silent | Check the amplifier input and try the live track in Music Server. The player may reject an open-ended WAV stream. |
| Soloist expired or the download changed | [Import a fresh copy from Spotify](#update-soloist). |

### An older Mac version froze while editing Preferences

Beta 6 fixes a freeze when typing a device name or IP address on Mac. Pause Spotify and choose **Quit DHRSS**. If the menu is unresponsive, open [Activity Monitor](https://support.apple.com/guide/activity-monitor/quit-a-process-actmntr1002/mac), select **DHRSS**, click **Stop** and choose **Force Quit**. Unsaved edits may be lost.

Replace DHRSS in **Applications** with the [new Mac download](#downloads). Keep your DHRSS data folder. Reopen the app, check the device name and set **Activate Service** to **ON**.

### First connection on Mac stays on “Connecting”

Our first Mac setup needed a one-time pairing step. For a Soloist build that supports the saved key, try the following.

1. Set **Activate Service** to **OFF**. Keep the DHRSS data folder. Download the **Apple Silicon Mac** client from [Spotify](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates) for this step only.
2. Extract it, open Terminal in its folder and run the command below with your device name. Never paste your key into a command.

```sh
./soloist --pair -n "Living Room" -D "$HOME/Library/Application Support/DHRSS/etat"
```

3. Select the device in Spotify. When the command exits, switch **Activate Service** back **ON**, select the device again and play a song.

## Update Soloist

[Spotify builds expire 90 days after the build date](https://developer.spotify.com/personal/documentation/soloist/concepts/overview). If a build expires or the automatic download fails, set **Activate Service** to **OFF** and get the appropriate file from [Spotify's official downloads](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates).

- **Mac** · Choose **ARMv8/AArch64 Linux** for the isolated engine. Keep the `.tar.gz` intact. DHRSS checks automatic downloads against a known checksum. A newer build may require a manual import. Import only files from Spotify. DHRSS checks the structure, architecture and engine output of manual imports but cannot authenticate their origin.
- **Windows** · Choose **x86_64 Windows**. Use the ZIP or the extracted `soloist.exe`. DHRSS verifies Spotify's signature.

Choose **Preferences → Advanced settings → Import Soloist…**, select the file and wait for confirmation. Switch **Activate Service** back **ON**. Your saved session stays in place. To update DHRSS itself, quit the app and replace it with the new download.

## Privacy and license

Use one player at a time on a trusted home network. Audio and artwork travel locally over unencrypted HTTP. Keep ports closed to the internet. Soloist connects to Spotify and maintains its own session and cache. Keep your DHRSS data folder private.

To uninstall, turn off **Launch at Login**, quit DHRSS and remove the app. To erase local settings and your saved session too, remove only `~/Library/Application Support/DHRSS` on Mac or `%LOCALAPPDATA%\DHRSS` on Windows.

DHRSS is an independent project for personal listening, unaffiliated with Spotify or equipment manufacturers. [MIT license](LICENSE) covers the DHRSS code. [Spotify Soloist](https://developer.spotify.com/personal/documentation/soloist), drivers and third-party libraries have their own terms. See [Spotify's user terms](https://www.spotify.com/legal/end-user-agreement/) and [developer policy](https://developer.spotify.com/policy).
