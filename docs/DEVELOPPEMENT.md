# Développer et vérifier DHRSS

## Depuis les sources

Sur Linux ou macOS, depuis la racine du dépôt, ces commandes utilisent la bibliothèque standard de Python et des serveurs sur la boucle locale. Elles ne demandent ni compte Spotify ni lecteur réel.

```sh
PYTHONPATH=bridge python3 -m unittest discover -s tests
```

Le test accéléré de six heures exerce la boucle d’envoi avec une horloge simulée et un compteur de 5 715 360 000 octets PCM. Il ne stocke aucun fichier audio. Il ne représente pas une écoute physique de cette durée.

## Bureau

Construire sur le système cible avec Python 3.12, Tk et un dossier de travail sans ancien répertoire `dist`. Les programmes se trouvent dans `dist` après la construction. Le test d’interface demande une session graphique. Il exerce l’ouverture, la fermeture et la consultation du moniteur sans démarrer Soloist ni activer l’ouverture de session.

Sur Mac Apple Silicon, avec une distribution de Python incluant Tk et les outils de ligne de commande Apple, utiliser les commandes suivantes.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r installer/desktop-requirements.txt
.venv/bin/python bridge/desktop.py --self-test
.venv/bin/python installer/build_desktop.py
```

Sur Windows x64, dans PowerShell, utiliser les commandes suivantes.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r installer/desktop-requirements.txt
.\.venv\Scripts\python.exe bridge\desktop.py --self-test
.\.venv\Scripts\python.exe installer\build_desktop.py
```

La commande sans `--self-test` lance les sources de bureau. L’option de démarrage à l’ouverture de session est réservée à l’application assemblée. Le lancement facultatif utilise un fichier LaunchAgent utilisateur `io.github.elv3n12.dhrss.plist` sur Mac et un raccourci dans le dossier Démarrage de l’utilisateur sur Windows. La même option du menu retire cet élément.

## Architecture

- `desktop.py`, `tray.py` et `monitor.py` gèrent les fenêtres et menus. Le moniteur ne conserve que des compteurs, les crêtes des deux canaux et six messages en mémoire. Aucun échantillon ne quitte la machine à des fins d’analyse.
- Sur Mac Apple Silicon, `mac_engine.py` prépare un environnement ARM64 éphémère avec vfkit, le noyau Debian et une instance privée de PipeWire. Les deux canaux série séparent le contrôle et le PCM. Le dossier privé `etat` est le seul dossier partagé par virtiofs. Le test hors ligne lance le moteur sans partage et sans réseau et vérifie les 11 025 trames stéréo de référence. Le paquet Mac exclut le module Windows et PortAudio.
- `mac_pairing.py` relaie la découverte initiale sur l’adresse du Mac utilisée pour joindre le lecteur. Il limite les connexions au même préfixe IPv4 /24 et la destination au service de découverte de la machine virtuelle. L’annonce et le relais de connexion sont fermés dès la première réponse valide de Soloist à la commande de lecture. La commande WebSocket reste dans la machine virtuelle.
- Sur Windows, `desktop_audio.py` vérifie la signature de Soloist et sélectionne le câble audio dédié. Le nom et le profil sont enregistrés dans `reglages.json`. La clé passe par l’entrée standard de `setup-api-key`, hors des arguments et des réglages.
- `install.py` construit un dossier Linux privé. Les manifestes `installer/*.json` référencent les chemins et les SHA-256 de paquets Debian 13. Si une version disparaît du miroir, actualiser les manifestes depuis les index officiels et refaire le contrôle PCM sur les deux architectures. Conserver la vérification des empreintes.
- `audio_engine.py` lance une instance PipeWire privée qui convertit la sortie stéréo en S24LE. `service.py` pilote le processus Linux. Les journaux du pont tournent sur deux fichiers d’un Mio. Le cache du client Soloist est réglé à 100 Mo.
- `profiles.py` détermine les options de bureau par des interrogations en lecture seule. La détection distingue le lecteur compatible UPnP de son état de disponibilité. Le profil Pioneer exige aussi une confirmation du modèle et de Network par eISCP. Le profil effectif et les préférences sont enregistrés séparément. Une empreinte locale de la marque, du modèle et de l’identifiant UPnP, si présent, est comparée avant la prise de contrôle.
- `relay.py` répartit les sessions. `upnp.py` dialogue avec un seul MediaRenderer configuré. `pioneer.py` ajoute les contrôles d’état eISCP. `serveur_musique.py` publie un catalogue à une piste.
- `wav_stream.py` envoie un WAV ouvert sans Content-Length. Les tailles RIFF valent 0xffffffff et le lecteur ne peut pas se déplacer dans le flux. `infos_piste.py` transmet les données DIDL-Lite et sert en mémoire les JPEG du domaine i.scdn.co.

## Réseau et sécurité

Le relais et le lecteur doivent pouvoir communiquer sur le même réseau privé IPv4. La découverte utilise SSDP multicast UDP 1900 et la découverte locale de Spotify. Le catalogue et le WAV utilisent deux ports HTTP locaux attribués par le système. Le profil Pioneer utilise aussi le port TCP 60128. La commande de Soloist est liée à la boucle locale. Les URL de contrôle UPnP doivent désigner le lecteur configuré.

Le filtrage par IP ne chiffre pas la musique et ne remplace pas l’isolation du réseau. Les services HTTP sont réservés au réseau domestique. Ne configurez aucune redirection de port. Le dépôt ne contient aucune archive Soloist ni aucune donnée de compte. Pour contribuer, utilisez des signaux synthétiques et des appareils simulés.
