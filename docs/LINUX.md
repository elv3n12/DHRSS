# Run DHRSS on a NAS or Linux computer

A NAS or small computer can keep DHRSS available while your laptop sleeps. DHRSS runs in the background without a sound card. Use Spotify on your phone or computer to control playback. For a graphical setup, see the [Mac and Windows guide](../README.md#quick-start).

## Choose the computer that will run DHRSS

On the target machine, run `uname -m`. Use the result to choose the right [official Spotify Soloist download](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates).

| Result | Typical hardware | Soloist download |
| --- | --- | --- |
| `x86_64` | Intel Synology NAS, Intel or AMD PC | x86_64 Linux |
| `aarch64` | Raspberry Pi with a 64-bit OS, compatible ARM64 NAS | ARMv8/AArch64 Linux |

The target needs 64-bit Linux, Python 3.8 or newer, internet access and a regular account with a private home folder where it can run programs. You also need Spotify Premium and a [compatible music player](COMPATIBILITE.md). Use the same trusted home network for the player, DHRSS host and Spotify app.

- **Linux PC or Raspberry Pi** · Prepare the installation on that computer.
- **Synology NAS** · Prepare the installation on a Mac or Linux PC. Enable a home folder and local SSH access for the NAS account. Keep SSH private to your home network.

## Prepare the installation

1. Download the [Synology and Linux kit](https://github.com/elv3n12/DHRSS/releases/download/v0.1.0-beta.6/DHRSS-Synology-Linux.zip). Extract the whole ZIP and read `START_HERE.txt`. Open a terminal in the folder containing `install.py`. If you already extracted the kit, continue there.
2. Find the **music player's** local IPv4 address in its network settings. You can also run `python3 bridge/upnp.py` to search your network. Players that can only browse a server may be absent from the list.
3. Download the Soloist Linux archive for the target computer using the table above. Keep the `.tar.gz` intact, even when preparing the folder on a Mac.
4. The preparation computer needs Python 3.9 or newer and curl. Linux needs `dpkg-deb` from the `dpkg` package. macOS uses the built-in tar utility. On Debian and Raspberry Pi OS, check that Python 3, curl, dpkg and ca-certificates are available.

Run the remaining commands under your regular account. Replace `192.168.10.40` with the **player's address**. Adjust the archive path and device name as needed.

### Intel or AMD computer or NAS

```sh
python3 install.py --soloist "$HOME/Downloads/soloist_release_x86_64.tar.gz" \
  --player 192.168.10.40 --name "Living Room" --mode catalogue
```

### ARM64 computer, Raspberry Pi or NAS

```sh
python3 install.py --soloist "$HOME/Downloads/soloist_release_arm64.tar.gz" \
  --player 192.168.10.40 --name "Living Room" --mode catalogue
```

Choose one mode at installation. The Linux service uses this setting on startup.

| Mode | Behavior |
| --- | --- |
| `catalogue` | Open the live track on the player yourself. Try this first. |
| `upnp` | Start a compatible, idle player from Spotify. This can switch an AV receiver away from another input. |
| `pioneer` | Leave the Pioneer N-50AE idle on Network. DHRSS updates cover art and track details. |
| `continuous` | Use the same Pioneer checks but keep the stream open and display the first track's details. |

The installer checks 30 Debian packages and prints progress. It creates `~/DHRSS` outside the source tree. It refuses to overwrite an existing folder. To choose another location, supply `--dest` with a new folder path. The prepared folder includes the Soloist client and libraries. Keep it private.

## Transfer to a NAS only if you prepared the folder elsewhere

Transfer the installation **before entering your key**. Replace `user@my-nas` with the NAS account and address. The transfer preserves library links and refuses to overwrite a folder named `DHRSS`.

```sh
COPYFILE_DISABLE=1 tar -C "$HOME" -czf - DHRSS | \
  ssh user@my-nas 'set -e; umask 077; cd "$HOME"; mkdir DHRSS; tar -xzf - -C DHRSS --strip-components=1'
ssh user@my-nas
```

The NAS needs SSH access and a version of tar that supports `--strip-components`. If the transfer fails, check disk space, permissions and whether a previous DHRSS folder is already present.

## Test audio and connect Spotify

From now on, run commands **on the machine that will play music**.

```sh
cd "$HOME/DHRSS"
python3 audio_engine.py
```

Look for `PCM24 verified 11025 frames`. This internal test should stay silent on your hi-fi.

For automatic playback, turn on the player, stop any music, empty the queue and run the optional diagnostic.

```sh
python3 service.py check
```

A player limited to browsing Music Server may still work in `catalogue` mode if this check fails.

[Generate your own Spotify Soloist Key](https://developer.spotify.com/personal/documentation/soloist/concepts/authentication). Run these commands in an interactive terminal. Paste your key **only into the masked prompt** after the first command. Keep it out of shell commands, logs and support requests.

```sh
python3 service.py pair
python3 service.py start
python3 service.py status
```

Turn the amplifier down. In `catalogue` mode, open **Music Server → Living Room → Living Room - Live 24-bit** on your player. Use your chosen device name. In Spotify, select **Living Room** and play a song. If a session was already playing, pause and resume. Check the device's playback quality in Spotify and choose **Lossless** when available.

## Manage the service

Run `cd "$HOME/DHRSS"` first. These commands apply to a manually started service. If systemd manages DHRSS, use systemd to stop and start it.

| Task | Command |
| --- | --- |
| Check whether the service is running | `python3 service.py status` |
| Follow the log | `python3 service.py logs`. Press Ctrl+C to leave the log. |
| Stop the service | `python3 service.py stop` |
| Change the device name while stopped | `python3 service.py rename "Library"` |
| Start with the saved mode | `python3 service.py start` |
| Try a different mode after stopping | `python3 service.py upnp`. Replace `upnp` with `catalogue`, `pioneer` or `continuous` as needed. |

To change a saved setting, stop the service and edit the relevant text file. The file `mode` holds `catalogue`, `upnp`, `pioneer` or `continu`, the stored name for continuous playback. The file `lecteur` holds the player's address. The file `nom` holds the device name. Soloist manages private data in `etat/`. Legacy French service commands still work.

## Start at boot on Synology DSM

1. From the DHRSS folder, check the Python path with `command -v python3` and the full installation path with `pwd -P`.
2. In DSM, open [Task Scheduler](https://kb.synology.com/en-global/DSM/help/DSM/AdminCenter/system_taskscheduler?version=7). Create a triggered **User-defined script** task with the **Boot-up** event.
3. Select the account that owns the DHRSS folder. The script refuses to run as root. Enter the script below, adjusting the paths to match your installation.

```sh
exec /usr/bin/python3 "$HOME/DHRSS/demarrage_nas.py"
```

4. Enable the task and choose **Run** to test it. The script checks whether Soloist responds and retries during startup. Read `demarrage.log` for the result. It leaves an active service alone. DHRSS waits for playback from Spotify.

## Start automatically on Linux with systemd

After pairing, return to the **source folder** on the Linux computer. This example assumes `~/DHRSS` and `/usr/bin/python3`. For a custom location, adjust the service file to match before enabling it.

```sh
python3 "$HOME/DHRSS/service.py" stop
mkdir -p "$HOME/.config/systemd/user"
cp installer/dhrss.service "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now dhrss.service
systemctl --user status dhrss.service
```

The service starts at login. For a headless computer, an administrator can enable the user manager at boot through the systemd user lingering setting. This affects the account's other user services too. Stop with `systemctl --user stop dhrss.service` and restart with `systemctl --user start dhrss.service`.

## Update or uninstall

[Spotify builds expire 90 days after the build date](https://developer.spotify.com/personal/documentation/soloist/concepts/overview). Get a fresh Linux archive from [Spotify](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates) for the same processor. Put it on the target machine. From the DHRSS installation folder, adjust the archive path below. When using systemd, substitute its stop and start commands.

```sh
python3 service.py stop
python3 client_archive.py "$HOME/soloist_release_x86_64.tar.gz"
python3 service.py start
```

Use `soloist_release_arm64.tar.gz` for ARM64. The update preserves `etat/`. To upgrade DHRSS itself, prepare a separate folder with `--dest`. Stop the old installation, pair the new one and test it before retiring the old folder. Update any startup task that uses the previous path.

To uninstall, disable the DSM task or run `systemctl --user disable --now dhrss.service` if applicable. Stop the service. Removing the private installation folder also deletes the local session. The package cache lives in `~/.cache/dhrss` on the preparation computer.
