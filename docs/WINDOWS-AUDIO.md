# Windows audio experiment with WSL 2

**Beta 6 requires VB-CABLE on Windows x64.** The WSL 2 test is for contributors and runs separately from the desktop app. Follow the [usual setup guide](../README.md#quick-start) to listen to music.

## What we checked

The [Windows packaging job](https://github.com/elv3n12/DHRSS/actions/runs/50284404957/job/155098557301) verified Spotify's Windows executable and read its help text without signing in. The client offers `--audio-device`. We found no option to send raw samples to stdout, a file or a named pipe. [Spotify lists WASAPI as the Windows backend](https://developer.spotify.com/personal/documentation/soloist/reference/command-line). The documented [WebSocket API](https://developer.spotify.com/personal/documentation/soloist/reference/websocket-api) provides commands and events. We found no PCM transport there.

[Process loopback](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/) can isolate Soloist and its child processes on Windows build 20348 or later. It copies audio already being rendered. There is no documented guarantee that it will suppress the local speaker path or preserve the lowest eight bits of a 24-bit sample. [Microsoft's example requests 16 bits](https://github.com/microsoft/Windows-classic-samples/blob/main/Samples/ApplicationLoopback/cpp/LoopbackCapture.cpp#L85-L99). This example alone does not establish a limit. Avoid capturing the default output or changing global volume to work around it.

## WSL 2 experiment

Use the Linux kit's private PipeWire sink inside WSL 2. Carry only stereo PCM over the child process's stdout. Keep the desktop app, DLNA discovery, HTTP streaming and player controls on Windows. The experiment runs a synthetic source in place of Soloist. It needs no credentials, player, microphone or Windows audio driver.

The [first run](https://github.com/elv3n12/DHRSS/actions/runs/50285335068) preserved a quarter-second reference. The [30-second test](https://github.com/elv3n12/DHRSS/actions/runs/50285678985/job/155102900830) passed on a GitHub-hosted Windows Server 2025 x64 VM with WSL 2. Windows received all **1,323,000 stereo frames** at 24-bit / 44.1 kHz, byte for byte. The buffer added zero silent frames and did not overflow. The full pipe carried 1,462,272 frames including deliberate silence around the reference.

The test generates two different ramps, feeds the private sink with floating-point samples, and checks its signed 24-bit output on Windows against a locally generated integer reference. A consumer drains the DHRSS buffer every 50 ms after 250 ms of prefill. The SHA-256 of the 30 seconds of signal was `d15ddd0bb4ef2199a0b7a9726d804bf6864be97df3b245f011c9c68251c26cfb`. Separate negative controls reject a single bit change, a truncated frame and a duplicated reference.

This result covers the test signal from PipeWire through WSL 2 to the Windows application buffer. It does not measure Spotify decoding, sound from physical speakers, DLNA network delivery or the receiver's DAC.

Run the manual [Windows PCM workflow](../.github/workflows/test-wsl.yml) on a disposable runner. For a local test on a PC that already has WSL 2, use a regular Linux x64 user with Python 3.9 or later, curl, CA certificates and dpkg-deb. From a Windows checkout with Python 3.12, substitute the name of the existing distribution.

```powershell
python experiments/wsl_pcm.py --buffer-only
python experiments/wsl_pcm.py --distribution Ubuntu
```

The second command downloads the Linux kit's pinned Debian packages, verifies their hashes, extracts them to a private temporary directory and runs the signal check. It leaves the distribution's installed packages and the user's Windows audio settings alone.

## Before offering this in Preferences

1. Test the official Linux x64 client with a real Windows PC, Spotify on that PC and a phone on the same LAN. Keep controls private. [WSL uses NAT by default](https://learn.microsoft.com/en-us/windows/wsl/networking). Test discovery from Windows without requiring global networking changes.
2. Run long listening tests on a real receiver. Verify silence on PC speakers, no PC alerts on the stereo, intact 24-bit samples from a known reference, uninterrupted track changes, standby recovery and clean shutdown. Check Lossless separately in Spotify.
3. Offer the option first on machines with WSL 2 already usable. [Initial WSL setup](https://learn.microsoft.com/en-us/windows/wsl/install) can require administrator access and a reboot. Keep the existing route available until installation, reliability and resource use have been compared.
