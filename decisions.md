# Décisions du projet

## 18 décembre 2026 — Première version publique de DHRSS

- Publier sous licence MIT un projet gratuit sans plafond de durée. Le code du pont est indépendant des binaires, marques et licences de fournisseurs tiers.
- Conserver le lecteur réseau et son firmware d’origine. Un relais personnel reçoit la musique avec le client officiel fourni séparément par chaque utilisateur.
- Permettre le choix du nom dans Spotify et dans le catalogue musical. Utiliser DHRSS par défaut.
- Proposer un catalogue manuel par défaut, un contrôle UPnP standard sur demande et un profil Pioneer N-50AE pour les fonctions propres à cet appareil. Ne commander ni alimentation, ni volume, ni sourdine.
- Distinguer les tests d’écoute sur matériel, les vérifications sur machine virtuelle et les essais simulés. Séparer la qualité indiquée par Spotify du format PCM livré au lecteur.
- Sur Mac et Windows, conserver l’icône dans la session après fermeture des réglages. Proposer le démarrage à l’ouverture de session sur demande. Le moniteur affiche des données locales éphémères.
- Sur NAS et Linux, préparer un dossier privé et isoler PipeWire. La configuration et le renouvellement du client ne nécessitent aucune modification du lecteur.
- Réserver le premier guide aux utilisateurs de matériel hi-fi. Documenter séparément l’installation Linux, la compatibilité et le développement.

## 18 décembre 2026 — Compilation de bureau

- Isoler la commande d’installation des dépendances dans un bloc YAML pour que les deux-points de l’option pip soient transmis tels quels à la commande.

## 18 décembre 2026 — Préférences et suivi en direct

- Reprendre le nom choisi dans l’aide du mode manuel dès la saisie et le vérifier lors du test d’ouverture des applications.
- Illustrer le guide public avec les deux fenêtres macOS, une adresse fictive et un court signal synthétique. Le moniteur ne présente pas le format du WAV comme une mesure de la qualité reçue de Spotify.

## 18 décembre 2026 — Pont Mac sans entrée audio et découverte UPnP

- Remplacer BlackHole et la capture Core Audio du Mac par un moteur Linux ARM64 isolé. Le Mac reçoit les trames de Soloist par un canal virtuel dédié. Ne demander aucune permission de microphone et conserver les indicateurs de confidentialité du système.
- Télécharger les composants du moteur avec vérification SHA-256. L’utilisateur fournit son archive Soloist et sa clé. Ne publier aucun binaire Spotify, fichier de session, identifiant ni donnée d’écoute.
- Réserver le relais Bonjour à l’association initiale sur le réseau domestique. Documenter le recours au mode officiel de jumelage du client Mac et la limite constatée sur téléphone.
- Afficher uniquement le pictogramme dans la barre des menus. Rechercher les lecteurs UPnP par SSDP et conserver la saisie manuelle. Réserver le pilote virtuel à Windows.
- Corriger l’émission des annonces SSDP sur macOS. Éviter que chaque réouverture liée à une pochette augmente la réserve de trames. Rattraper progressivement le retard de l’envoi HTTP sans changer les échantillons ou la cadence du DAC.
- Essai Mac vers Pioneer N-50AE avec écoute confirmée, WAV 24 bits à 44,1 kHz, pochettes récupérées et aucune session Core Audio de DHRSS ou de son moteur. Aucun essai d’écoute physique sous Windows.

## 18 décembre 2026 — Profil automatique sur ordinateur

- Sur Mac et Windows, identifier les capacités du lecteur choisi par découverte, saisie IPv4 ou reprise de session. Les vérifications ne lancent aucune lecture. Ignorer les réponses tardives après un changement de sélection.
- Proposer le démarrage depuis Spotify et les pochettes par défaut sur un N-50AE confirmé. La protection de la source Network reste systématique dans ce profil. Sur un autre lecteur qui annonce le WAV et répond aux commandes de lecture d’état, proposer le démarrage UPnP sur demande. Conserver Music Server en l’absence de capacités confirmées.
- Réserver le choix manuel aux réglages avancés et limiter ses valeurs aux profils utilisables. Reprendre les anciens modes et comparer l’identité du lecteur avant toute prise de contrôle.
- Conserver le nom du pont, le client, la clé et la session existants. L’installation sur le Mac avec relance et reprise de la musique est demandée. Aucun changement de configuration sur le NAS.

## 2026-12-18 · Simpler desktop setup in English

- Use English throughout the desktop interface, live monitor, installation guide, command help and README. Keep existing NAS commands working alongside English aliases.
- Show a player picker, the name people see in Spotify and a masked Spotify Soloist Key. Reuse an existing session, collapse its key field and keep manual import, diagnostics and compatible profiles under Advanced settings.
- Download Soloist directly from Spotify on the user's computer when needed. Never ship it with DHRSS. Verify the pinned Linux ARM64 archive before automatic installation on Mac and require Spotify's Windows signature for the executable. Support explicit manual import of new official builds.
- Migrate an existing local client without copying its path into new settings. Keep the saved bridge name, pairing and network player. No physical Windows receiver test has been performed.

## 2026-12-18 · Desktop appearance

- Replace the green and ivory palette with neutral grays, a blue waveform app icon and blue level meters. Keep the monochrome menu bar icon.
- Use native Aqua controls, system colors and a compact action row on Mac. Confine translucency to the header and respect Reduce Transparency. Keep the fields opaque and keep Windows controls legible with a solid background.

## 2026-12-18 · Desktop update checks

- Stage a replacement Mac engine and validate its PCM output before switching files or accepting a manual import. Include engine configuration and component hashes in the cache version. An interrupted replacement triggers a rebuild.
- Test the Windows client download, executable signature and required options on the Windows runner using a disposable folder outside the distribution. No account or audio hardware is used.

## 2026-12-18 · Synology and Linux downloads

- Provide a separate, reproducible ZIP for terminal installation. Use an explicit allowlist of text files and include an English quick start and the DSM boot instructions.
- Keep the official client, personal settings and runtime downloads outside the kit. Do not describe this archive as a DSM Package Center application.

## 2026-12-18 · Restore playback after a slow discovery

- At the first launch after the Mac update the saved Pioneer temporarily fell back to Music Server. A later probe confirmed automatic playback was available.
- Retry only a previously enabled automatic profile twice, waiting one and three seconds. Stop if the player identity changes. When the expected capabilities remain unavailable at background startup, show Preferences and keep the last working setup.

## 2026-12-18 · Dot-matrix meters

- Use two blue peak meters and white dot-matrix readouts for the left and right channel. Distinguish silence from a missing stream. The meter uses only outgoing samples and the session log stays in memory.
- Use the reference signal in the public screenshot and identify it in the log. Do not expose listening history or settings.

## 2026-12-18 · Preferences redesigned for everyday use

- Replace the visible Mac form with an AppKit window. Group related rows in a translucent graphite material, use native switches, a secure key field, system symbols and clear start and stop actions.
- Keep the player name readable during playback. Stop the bridge before changing its settings. Keep the system menu, automatic selection and compatible profiles shared with Windows.
- On Windows use rounded controls, blue switches and keyboard navigation. Test native Mac interaction and window reopening in the packaged app. Windows audio still needs a listening test on a PC.

## 2026-12-18 · Community compatibility reports

- Collect successful and failed listening tests in one short, public GitHub form. Ask for the host, actual sound and playback method. Distinguish the quality shown by Spotify from the format reported by the receiver.
- Ask listeners to keep credentials, raw logs, addresses and device identifiers private. Avoid claiming support based only on discovery.

## 2026-12-18 · DHRSS download page

- Publish one English page at https://elv3n12.github.io/DHRSS/ with a direct Mac and Windows download. Prioritize the visitor's desktop platform while keeping both links available without JavaScript. Link to the Synology guide and list Premium and Soloist requirements.
- Express the benefit without promising universal DLNA compatibility. Use the blue waveform icon, a ribbon of dots, local fonts and a light or dark interface based on system preference. Do not collect visitor or listening data in the app page.
- Deploy only site/ from main via GitHub Pages. Keep all personal configuration, build artifacts and local setup files outside that directory.

## 2026-12-18 · One switch for the service

- Put **Activate Service** and its current ON or OFF state on one line in Preferences. Keep the menu in sync, including after a failed start. A setup check or an import leaves the service off.
- Use **Device name in Spotify** and **service** throughout the desktop apps, command line and listening guides. Preserve saved device names, session data and audio routing.
- Check the signed Windows client's available flags during the build without supplying credentials. Keep the dedicated Windows output for this release. A separate listening test is required before replacing it.

## 2026-12-18 · Beta 5 downloads

- Point the Mac and Windows links to the published beta 5 archives. Keep the Windows audio driver requirement visible before download. Include it in the site's structured data.
- Use the app name in the repository description, download page and player feedback form.

## 2026-12-18 · Test the Windows audio path with a private WSL 2 sink

- Keep the experiment outside the downloadable apps. Use a disposable Windows runner, an Ubuntu Base image verified by SHA-256 and the same pinned Debian audio packages as the Linux kit.
- Send only the synthetic stereo reference over the binary stdout pipe. Check every sample, channel order, frame alignment and the Windows DHRSS buffer. Reject a one-bit error, incomplete data or extra audio.
- Do not load Spotify, use credentials, open a microphone or modify the listener's sound settings. A successful signal test would still leave pairing and real playback unverified.

## 2026-12-18 · Check thirty seconds of PCM through the live Windows buffer

- The [first WSL 2 run](https://github.com/elv3n12/DHRSS/actions/runs/50285335068) preserved all 11,025 synthetic stereo frames. Extend the test to a pair of different 30-second reference signals with active low bits.
- Drain the desktop buffer at the WAV server's packet rate after a 250 ms prefill. Fail on missing samples, inserted silence, extra signal, buffer overflow or a mismatched byte. Keep all test samples in the temporary environment.

## 2026-12-18 · Windows driver investigation

- [The 30-second WSL 2 test](https://github.com/elv3n12/DHRSS/actions/runs/50285678985) preserved all 1,323,000 reference frames with no padding or overflow. Document the boundary of this result and keep the experiment separate from beta 5.
- Prioritize an optional WSL 2 route for systems that already have WSL 2. Require real Spotify pairing, local speaker isolation, DLNA playback and sleep recovery before offering this to listeners. Do not silently install WSL, change global networking or capture desktop audio.

## 2026-12-18 · Mac preferences freeze

- macOS hang reports and a reproduction with a temporary player identified a Tk lock re-entry while the native field editor was changing the Spotify device name. Send all native text, action and close notifications through the controller's existing event queue. Commit the latest edit before activation and keep the key out of queued messages.
- Keep the interface responsive after a failed preference action. Ignore incompatible profile choices after a new discovery result. Preserve the existing saved settings and audio path.
- Exercise the actual AppKit text editor inside the Tk event loop with an accented name and immediately activate a simulated service. Check the name received at startup, stop, recovery from an error, key clearing and reopening. Run the same check in the packaged app with a time limit.

## 2026-12-18 · One version across the apps, guides and release archives

- Use VERSION for the desktop menu, Mac bundle metadata and every download. Make it easy for a listener to identify the installed release when reporting a problem.
- Align the English README, Mac and Windows quick start, Synology and Linux instructions, technical guide and compatibility notes with beta 6. Explain how to recover from a frozen older version and rename the Spotify device while the service is off. Keep the unshipped WSL 2 experiment distinct from the VB-CABLE requirement.
- Add an offline check for download URLs, setup labels, the displayed version and local links. Run it in both desktop packaging and Pages workflows. Require the three public archives and checksums to be reachable before a new landing page goes live.

## 2026-12-18 · Help owners check an older DLNA player

- Explain the missing Lossless option and live WAV requirement next to the Mac and Windows downloads. Keep the tested Pioneer model, compatibility guide, Synology setup and player report form easy to find. Separate the tested hardware from the call for new testers.
- Provide a social preview image, release metadata and keyboard-visible links. Keep assets local, retain platform-specific buttons and avoid tracking. Use the project page and release notes for public announcements.

## 2026-12-18 · Download reporting for maintainers

- Open `admin/downloads.html` in a browser to read GitHub's public release ZIP counters across versions. Use Refresh to check again or Export CSV to save a dated copy. Keep the tool outside the website and installers. No app telemetry is required.
- Display a dash for an unpublished package and zero for a published ZIP with no recorded downloads. Report the single Synology and Linux package together. Verification runs and repeat downloads may count. Unique users and installations cannot be inferred.

## 2026-12-18 · Google discovery for the DHRSS website

- Verify the Search Console URL prefix for the DHRSS project only. Keep the public Google verification tag in the static page head across releases.
- List the canonical project homepage in `site/sitemap.xml` and submit it directly through Search Console. The project is served under a path on GitHub Pages. A robots file under that path would have no effect on the host's crawling rules.
- Keep a single public landing page and mention NAS support in the search description. Check the canonical URL, verification tag, indexing directives and XML sitemap before deployment. Google determines actual inclusion in search results.
