# Will DHRSS work with my player?

[Back to setup](../README.md#quick-start) · [Report your results](https://github.com/elv3n12/DHRSS/issues/new?template=player.yml)

Start with **Music Server**, **DLNA** or **UPnP** in your player's input menu. DHRSS sends a **live stereo WAV stream at 24-bit / 44.1 kHz**. The player must accept audio with an unknown duration. A 24-bit DAC and support for local FLAC files alone cannot establish compatibility.

## Try your player on Mac or Windows

1. Start DHRSS with the player and computer on the same home network. Choose the player or enter its local IPv4 address. Leave the profile on automatic.
2. On a receiver, leave **Start playback from Spotify** off for the first test. If the switch is missing, use the same manual procedure. Set **Activate Service** to **ON**.
3. Set the amplifier low. On the player, open **Music Server**, select the name you chose in **Device name in Spotify** and choose its **Live 24-bit** track.
4. In Spotify, select the same device and play a song. Check that you can hear it, then pause, resume and skip to the next track.
5. If DHRSS offers **Start playback from Spotify**, you can test it separately. Stop playback, clear the queue and switch **Activate Service** to **OFF**. Enable **Start playback from Spotify**, then switch **Activate Service** back **ON** and play a song. On an AV receiver this can change the input even if you are watching TV.

DHRSS never sends power, volume or mute commands. Keep control of listening level at the amplifier. For help, see [troubleshooting](../README.md#troubleshooting).

## What we have tested

| Setup | Result |
| --- | --- |
| Synology DS1019+ Intel → Pioneer N-50AE, firmware `2151-0000-0000-0011` | We heard music through the NAS prototype. The front panel showed the title, artist, album and cover. Spotify reported Lossless at 16 or 24 bits depending on the song. The Pioneer reported `WAV/44.1kHz/24bit`. |
| Mac with Apple silicon → Pioneer N-50AE | The Mac discovered the player. We heard music, observed WAV at 24-bit / 44.1 kHz and saw cover requests. The engine used no Core Audio devices during this test. First pairing used the Mac Soloist client's `--pair` mode. First pairing from a phone remains unverified. |
| Pioneer manual playback | The player browsed the DHRSS server and opened a WAV test stream from Music Server. |
| Pioneer automatic playback | Playback, pause, resume and natural track changes worked. DHRSS recognized an occupied player and declined to take over. Cover changes can briefly interrupt playback. |
| Generic UPnP | A simulated player accepted WAV and x-wav over HTTP with AVTransport v2 and ConnectionManager v1. Tests covered a busy queue and releasing the player without a volume service. |
| Linux audio engine | A private PipeWire test reproduced 11,025 reference stereo frames exactly on an Intel NAS and in an ARM64 Linux VM. We tested installation and Soloist replacement in a VM. A physical Raspberry Pi still needs testing. |
| Synology DSM startup | We tested the prototype's startup task with the service running and stopped. These checks did not include rebooting the NAS. |
| Windows x64 | The desktop app requires VB-CABLE. Playback on a physical PC still needs testing. A separate [WSL 2 experiment](https://github.com/elv3n12/DHRSS/blob/main/docs/WINDOWS-AUDIO.md) passed a 30-second synthetic audio test without Spotify or a player. |
| Denon, Yamaha, Lumin and other brands | Hardware results welcome. Different models and firmware versions may behave differently. |

The frame counter measures what DHRSS sent. It cannot measure what reached the DAC. DHRSS keeps the output rate at 44.1 kHz. Software volume, normalization, audio routing and player processing can change the samples. A successful internal reference test does not establish bit-perfect playback from Spotify to the DAC.

## How desktop profiles work

On Mac and Windows, DHRSS checks the selected player's controls, its advertised WAV support over HTTP, playback state and queue. These checks leave the current music alone. A busy player can still be recognized. DHRSS checks it again before starting automatic playback.

- **Music Server** lets the player browse DHRSS and request its single live track. The server accepts requests only from the selected player’s IP address. Browsing from a separate controller may fail. This fallback is available even when DHRSS cannot verify WAV support.
- **Standard UPnP** requires a MediaRenderer that advertises WAV and responds to standard [AVTransport](https://upnp.org/specs/av/UPnP-av-AVTransport-v1-Service.pdf) commands. Automatic playback waits for an idle player with an empty queue. Pausing releases the player. The display may keep the first song's details. DHRSS cannot tell which physical input is active.
- **Pioneer N-50AE** adds checks for the model, Network input and network service. DHRSS releases the player after seven seconds of pause. Updating artwork and titles may reopen the stream between tracks. Turn off **Update cover art and track info** to keep the stream open and retain the first artwork.

Open **Advanced settings** to override the profile when more than one playback method is available. Choose **Automatic (recommended)** to restore the playback switches. If an expected profile is missing, turn on the player and click the refresh arrow on Mac or **Scan again** on Windows.

## Share a test result

[Open an issue](https://github.com/elv3n12/DHRSS/issues/new?template=player.yml) with the manufacturer, model, firmware, DHRSS version, host operating system and playback method. Find the version beside **About DHRSS** or in the ZIP's `VERSION` file. Tell us whether you heard music and whether the title and cover changed. Report Spotify's quality and the player's displayed format separately.

Keep keys, sessions, IP addresses, hardware identifiers, installed files and raw logs private.

## Why this matters

Owners have described similar needs for [older Spotify Connect devices](https://community.spotify.com/forum/en/discussion/7196409/lossless-playback-on-third-party-connect-devices), [a Denon AVR-X1300W](https://www.avforums.com/threads/spotify-lossless-solutions-for-older-denon-avr-x1300w.2541337/) and [DLNA hi-fi systems](https://www.reddit.com/r/BudgetAudiophile/comments/xnue76/spotify_streaming_to_hifi_over_dlna/). Those discussions describe the problem. The table above summarizes actual DHRSS tests.
