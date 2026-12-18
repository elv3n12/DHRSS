# Installer DHRSS sur un NAS ou un ordinateur Linux

Sur ces appareils, DHRSS fonctionne en arrière-plan. Il n’y a pas de fenêtre à garder ouverte ni de carte son à acheter. Un téléphone ou un ordinateur avec Spotify sert de télécommande. Le premier réglage demande quelques commandes.

## Choisir le relais

| Votre appareil | Version Linux à télécharger chez Spotify |
| --- | --- |
| Synology Intel, PC ou mini-PC x86-64 | x86_64 Linux |
| Raspberry Pi avec système 64 bits, NAS ARM64 compatible | ARMv8 / AArch64 Linux |

Sur le **relais**, la commande `uname -m` doit répondre `x86_64` ou `aarch64`. Il faut aussi Python 3.8 ou plus récent, une connexion Internet, un compte utilisateur ordinaire avec un dossier privé et le droit d’exécuter des programmes dans ce dossier. Le matériel 32 bits n’est pas pris en charge.

- Sur un PC Linux ou un Raspberry Pi, faites tout directement sur ce PC ou ce Pi.
- Pour un NAS Synology, préparez le dossier depuis un Mac ou un PC Linux. Vous aurez besoin d’un accès SSH à votre NAS et d’un dossier personnel activé. Laissez SSH sur le réseau privé.

## Préparer le dossier

1. Relevez l’adresse IPv4 du **lecteur hi-fi**. Remplacez `192.168.10.40` ci-dessous par cette adresse.
2. Téléchargez [le code de DHRSS](https://github.com/elv3n12/DHRSS/archive/refs/heads/main.zip). Décompressez l’archive, ouvrez un terminal dans le dossier contenant `install.py`.
3. Si vous ignorez l’adresse du lecteur, la commande `python3 bridge/upnp.py` recherche les lecteurs UPnP du réseau local. Les appareils uniquement capables de parcourir un catalogue ne répondent pas tous.
4. Sur la [page de Spotify](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates), téléchargez l’archive Linux du **relais**. Conservez le fichier `.tar.gz` intact. Même si vous préparez le dossier sur un Mac, choisissez Linux.
5. La machine de préparation doit avoir Python 3.9 ou plus récent et curl. Linux utilise aussi `dpkg-deb`, fourni par le paquet `dpkg`. macOS utilise son outil tar intégré. Sur Debian ou Raspberry Pi OS, la commande suivante installe les outils si nécessaire.

```sh
sudo apt install python3 curl dpkg ca-certificates
```

Effectuez le reste avec votre compte habituel. Dans les exemples, adaptez le dossier de téléchargement et le nom de la pièce.

**PC ou NAS Intel**

```sh
python3 install.py --soloist "$HOME/Downloads/soloist_release_x86_64.tar.gz" \
  --player 192.168.10.40 --name "Salon" --mode catalogue
```

**Raspberry Pi ou NAS ARM64**

```sh
python3 install.py --soloist "$HOME/Downloads/soloist_release_arm64.tar.gz" \
  --player 192.168.10.40 --name "Salon" --mode catalogue
```

Choisissez le mode à la fin de la commande. Le démarrage automatique reprendra ce choix.

| Mode | Comportement |
| --- | --- |
| `catalogue` | Vous ouvrez la piste sur le lecteur. À essayer en premier. |
| `upnp` | Le pont pilote un lecteur UPnP compatible et libre. L’entrée active d’un ampli peut être inconnue. |
| `pioneer` | Le N-50AE attend sur Network. La pochette et les informations suivent le morceau. |
| `continu` | Même contrôle du N-50AE, avec les informations du début de session. |

La préparation vérifie les empreintes des 30 paquets Debian et affiche sa progression. Elle crée `~/DHRSS` en dehors des sources. Un dossier existant reste intact. Pour un autre emplacement, ajoutez `--dest` suivi du chemin d’un dossier neuf. Les bibliothèques et le client restent dans ce dossier. Ne distribuez pas le dossier préparé.

## Seulement pour un NAS préparé depuis un autre ordinateur

Transférez le dossier **avant** de saisir votre clé. Remplacez `compte@mon-nas` par le compte et l’adresse du NAS. Sur macOS ou Linux, cette commande conserve les liens nécessaires aux bibliothèques et refuse de remplacer un dossier existant.

```sh
COPYFILE_DISABLE=1 tar -C "$HOME" -czf - DHRSS | \
  ssh compte@mon-nas 'set -e; umask 077; cd "$HOME"; mkdir DHRSS; tar -xzf - -C DHRSS --strip-components=1'
ssh compte@mon-nas
```

La commande suppose que le serveur SSH du NAS est déjà accessible et que son outil tar accepte `--strip-components`. En cas d’échec, vérifiez l’espace libre, les droits et la présence éventuelle d’un dossier DHRSS avant de recommencer.

## Tester le moteur puis associer Spotify

À partir d’ici, exécutez les commandes **sur le relais**.

```sh
cd "$HOME/DHRSS"
python3 audio_engine.py
```

Le résultat attendu est **PCM24 vérifié 11025 trames**. Le signal de contrôle reste à l’intérieur du relais. Aucune musique ne doit sortir de la chaîne pendant ce test.

Pour les modes automatiques, allumez le lecteur, arrêtez la lecture et lancez le diagnostic facultatif.

```sh
python3 service.py verifier
```

Le diagnostic consulte l’état du lecteur. Un appareil qui ne fait que parcourir un serveur musical peut rester utilisable en mode catalogue même si ce contrôle échoue.

[Générez votre clé personnelle dans Spotify](https://developer.spotify.com/personal/documentation/soloist/concepts/authentication). Munissez-vous d’un terminal interactif. La première commande masque la saisie.

```sh
python3 service.py associer
python3 service.py demarrer
python3 service.py etat
```

Baissez le niveau de l’ampli. En mode catalogue, ouvrez **Music Server → Salon → Salon - Direct 24 bits** sur le lecteur. Sélectionnez **Salon** dans Spotify et lancez la lecture. Si une session était déjà lancée, faites une pause puis reprenez. Dans Spotify, vérifiez la qualité pour cette destination.

## Commandes utiles

Ouvrez d’abord le dossier avec `cd "$HOME/DHRSS"`.

| Action | Commande |
| --- | --- |
| Voir si le service tourne | `python3 service.py etat` |
| Suivre le flux | `python3 service.py suivre` puis Ctrl+C pour quitter le suivi |
| Arrêter le service | `python3 service.py arreter` |
| Changer le nom après arrêt | `python3 service.py renommer "Bibliothèque"` |
| Relancer avec le mode enregistré | `python3 service.py demarrer` |
| Essayer un autre mode après arrêt | `python3 service.py upnp`, `catalogue`, `pioneer` ou `continu` |

Pour modifier durablement un réglage après l’arrêt, utilisez un éditeur de texte. Le fichier `mode` contient un mot de la première colonne du tableau. Le fichier `lecteur` contient seulement l’adresse IP du lecteur. Le fichier `nom` contient le nom affiché. La clé reste gérée par Soloist dans `etat/`. Si un gestionnaire de démarrage surveille le service, utilisez-le pour arrêter le pont avant toute modification.

## Démarrage avec le NAS Synology

1. Vérifiez le chemin de Python avec `command -v python3` et le chemin complet du dossier avec `pwd -P` depuis DHRSS.
2. Dans DSM, ouvrez le [Planificateur de tâches](https://kb.synology.com/fr-fr/DSM/help/DSM/AdminCenter/system_taskscheduler?version=7). Créez une tâche déclenchée de type **Script défini par l’utilisateur**, événement **Démarrage**.
3. Choisissez le compte propriétaire du dossier. Le script refuse le compte root. Dans le champ du script, utilisez les chemins relevés à l’étape 1.

```sh
exec /usr/bin/python3 "$HOME/DHRSS/demarrage_nas.py"
```

4. Activez la tâche et essayez **Exécuter**. Elle attend que le réseau soit disponible, contrôle la réponse de Soloist et consigne le résultat dans `demarrage.log`. Une instance déjà active est conservée. Ce lancement prépare le pont sans lancer un morceau.

## Démarrage sur Linux avec systemd

Sur une installation Linux qui utilise systemd, copiez le fichier depuis le dossier des sources après l’association. L’exemple suppose une installation dans `~/DHRSS` et Python dans `/usr/bin`.

```sh
python3 "$HOME/DHRSS/service.py" arreter
mkdir -p "$HOME/.config/systemd/user"
cp installer/dhrss.service "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now dhrss.service
systemctl --user status dhrss.service
```

Ce service démarre à l’ouverture de session. Pour une machine sans écran, un administrateur peut activer le maintien du gestionnaire utilisateur au démarrage avec `loginctl enable-linger "$USER"`. Ce réglage concerne aussi les autres services de ce compte. Pour arrêter le service géré par systemd, utilisez `systemctl --user stop dhrss.service`. Pour le relancer, utilisez `systemctl --user start dhrss.service`.

## Mettre à jour et désinstaller

Spotify limite [chaque client à 90 jours après sa compilation](https://developer.spotify.com/personal/documentation/soloist/concepts/overview). Téléchargez la nouvelle archive Linux officielle pour le même processeur, placez-la sur le relais et arrêtez le service. Depuis le dossier DHRSS, adaptez le chemin de l’archive.

```sh
python3 service.py arreter
python3 client_archive.py "$HOME/soloist_release_x86_64.tar.gz"
python3 service.py demarrer
```

Pour ARM64, utilisez le fichier `soloist_release_arm64.tar.gz`. Le remplacement conserve `etat/`. Pour une mise à jour de DHRSS, préparez un nouveau dossier avec `--dest`. Gardez l’ancien dossier à l’arrêt jusqu’à validation de la nouvelle installation. Associez la nouvelle installation et adaptez la tâche de démarrage si le chemin change.

Pour désinstaller, désactivez la tâche DSM ou utilisez `systemctl --user disable --now dhrss.service`, puis arrêtez le pont. Supprimez son dossier d’installation privé si vous voulez effacer la session. Le cache des paquets se trouve dans `~/.cache/dhrss` sur la machine de préparation.
