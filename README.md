# DHRSS · DLNA Hi-Res Streaming Server

**Écoutez Spotify sur votre chaîne hi-fi en gardant votre lecteur réseau.** DHRSS ajoute une destination dans Spotify Connect. Sélectionnez-la depuis votre téléphone ou votre ordinateur. Votre lecteur reçoit la musique par le réseau de la maison, en WAV stéréo 24 bits à 44,1 kHz.

**Gratuit · Sans limite quotidienne · Projet indépendant · Version expérimentale**

[**Télécharger DHRSS pour Mac ou Windows**](https://github.com/elv3n12/DHRSS/releases) · [Installer sur un NAS, un PC Linux ou un Raspberry Pi](docs/LINUX.md) · [Vérifier la compatibilité](docs/COMPATIBILITE.md)

<p>
  <img src="docs/images/preferences.png" width="49%" alt="Préférences de DHRSS sur Mac avec un pont nommé Salon">
  <img src="docs/images/live-monitor.png" width="49%" alt="Moniteur DHRSS avec ses deux vumètres et le compteur de trames">
</p>

*À gauche, le pont de démonstration « Salon ». À droite, le moniteur alimenté par un court signal de référence.*

## Pourquoi ce projet existe

Le Pioneer N-50AE sait lire du son en 24 bits. Pourtant, dans Spotify Connect, la destination d’origine de notre exemplaire ne proposait pas le mode Lossless. Remplacer un lecteur qui fonctionnait bien pour cette seule raison semblait disproportionné.

DHRSS déplace la partie Spotify sur un ordinateur ou un NAS. Le Pioneer garde son firmware, son entrée Spotify d’origine et son convertisseur. Dans nos essais, nous avons entendu la musique et vu la pochette, le titre, l’artiste et l’album en façade. L’idée s’étend aux autres marques grâce aux fonctions réseau standard de nombreux lecteurs.

```text
Téléphone  ── choisit le morceau et la destination dans Spotify
                                    │
Spotify  ───►  Soloist + DHRSS sur votre ordinateur ou NAS
                                    │  réseau local
                                    ▼
                     Lecteur hi-fi DLNA  ───►  Ampli
```

Le téléphone sert de télécommande. Le relais doit rester allumé et éveillé. Pour une écoute permanente, un NAS ou un mini-PC convient bien.

## Mon lecteur peut-il fonctionner ?

Cherchez **Music Server**, **Serveur multimédia**, **UPnP** ou **DLNA** sur votre lecteur. Il doit pouvoir lire un flux WAV stéréo 24 bits à 44,1 kHz sans durée connue à l’avance. La lecture d’un fichier FLAC local ne suffit pas à le garantir.

| Votre équipement | Fonctionnement sur Mac et Windows |
| --- | --- |
| Pioneer N-50AE | Démarrage et actualisation des pochettes activés par défaut. Sélectionnez **Network** et laissez la file vide. |
| Lecteur qui sait parcourir les albums d’un serveur réseau | Choisissez la piste du pont dans **Music Server**. |
| Ampli ou lecteur pilotable par une application UPnP | DHRSS propose le démarrage automatique si les commandes et le format WAV sont reconnus. Vous pouvez l’activer après un premier essai. |
| Uniquement AirPlay, Bluetooth ou Chromecast | DHRSS a besoin d’une entrée UPnP compatible. |

Sur un ampli home cinéma, UPnP peut sembler libre pendant que vous regardez la télévision. Le mode automatique peut alors changer d’entrée. Testez d’abord le mode manuel. DHRSS ne commande ni l’allumage, ni le volume, ni la sourdine.

**Essais réels** — Le N-50AE a servi aux essais d’écoute via un Synology Intel. Le mode UPnP générique a été testé avec un lecteur simulé. Nous cherchons des retours sur Denon, Yamaha, Lumin et d’autres marques. [Voir les essais détaillés et partager un résultat](docs/COMPATIBILITE.md).

## Première installation sur ordinateur

### 1. Choisissez la bonne version

Dans [Téléchargements](https://github.com/elv3n12/DHRSS/releases), ouvrez la version la plus récente, puis la section **Assets**. Les archives « Source code » sont destinées aux personnes qui veulent modifier le programme.

| Ordinateur | Archive DHRSS | Audio |
| --- | --- | --- |
| Mac à puce Apple M1 ou plus récente | `DHRSS-macOS-Apple-Silicon.zip` | Moteur isolé, sans pilote audio |
| PC Windows x64 | `DHRSS-Windows-x64.zip` | [VB-CABLE standard](https://vb-audio.com/Cable/) |
| PC Linux, Raspberry Pi 64 bits, NAS compatible | [Guide Linux et NAS](docs/LINUX.md) | Intégrée au relais |

- **Mac** — Décompressez l’archive et déplacez DHRSS dans Applications. La version Mac requiert une puce Apple.
- **Windows** — Faites **Extraire tout** et conservez le dossier complet. Ouvrez ensuite `DHRSS.exe` dans le dossier DHRSS.

Les premières versions sont expérimentales. L’app Mac n’est pas notariée et le programme Windows n’a pas de signature éditeur. Si votre système refuse le lancement, gardez ses protections actives. Les [instructions de construction locale](docs/DEVELOPPEMENT.md) sont disponibles.

### 2. Préparez votre ordinateur

**Mac Apple Silicon** — À partir de la bêta 3, DHRSS reçoit directement le son de Soloist dans un petit environnement Linux isolé. Le Mac ne fournit aucune entrée audio. Aucun accès au microphone ni installation de BlackHole ne sont nécessaires. Si vous venez d’une ancienne version, quittez-la et remplacez l’application. Vous pouvez laisser son autorisation de microphone désactivée.

**Windows** — Installez VB-CABLE. Dans les réglages avancés du son, choisissez **stéréo, 24 bits, 44 100 Hz** pour la lecture **CABLE Input** et l’enregistrement **CABLE Output**. Gardez vos haut-parleurs comme sortie par défaut. Réservez ce câble à DHRSS. Tout son envoyé à ce câble peut arriver sur la chaîne pendant l’écoute. Windows peut demander l’accès à l’entrée audio. DHRSS refuse de se rabattre sur le micro intégré.

### 3. Récupérez le lecteur officiel Spotify Soloist et votre clé

Ouvrez la [page de téléchargement Spotify](https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates).

- **Mac Apple Silicon** — Choisissez **Linux ARM64** pour le moteur isolé. Conservez le fichier `.tar.gz` sans le décompresser dans un dossier permanent. Si votre navigateur l’extrait automatiquement, désactivez l’ouverture automatique des téléchargements ou utilisez un autre navigateur.
- **Windows x64** — Choisissez **x86_64 Windows**. Extrayez le programme dans un dossier permanent.

Connectez-vous avec votre compte Premium et suivez le [guide Spotify pour générer votre clé Soloist](https://developer.spotify.com/personal/documentation/soloist/concepts/authentication). Chaque utilisateur doit avoir sa propre clé. Gardez-la privée.

### 4. Réglez le pont une seule fois

Ouvrez DHRSS et autorisez le réseau local. Au premier lancement, l’application recherche les lecteurs UPnP du réseau. Dans **Preferences**, choisissez votre lecteur dans la liste. Si nécessaire, cliquez sur **Rechercher les lecteurs**. Les appareils qui proposent uniquement de parcourir un serveur peuvent rester invisibles. Vous pouvez aussi saisir leur adresse IPv4 manuellement. Si elle change, relancez la recherche ou réservez-la dans les réglages de votre box.

**DHRSS choisit le profil pour vous.** Les options dépendent du lecteur sélectionné.

- **Démarrer le lecteur automatiquement depuis Spotify** permet de lancer la musique en sélectionnant simplement le pont. Sur un ampli UPnP standard, cette option est désactivée par défaut. Si elle est absente ou décochée, ouvrez la piste en direct dans Music Server.
- **Actualiser la pochette et les titres à chaque morceau** apparaît sur le Pioneer N-50AE avec démarrage automatique. Décochez cette option pour garder le flux ouvert entre les titres. La première pochette reste alors affichée.
- **Réglages avancés** apparaît si plusieurs profils sont possibles. Vous pouvez imposer l’un des profils compatibles. Les cases automatiques disparaissent tant qu’un profil est imposé. Pour les retrouver, sélectionnez **Automatique (recommandé)**.

Choisissez le **nom du pont** qui apparaîtra dans Spotify, par exemple « Salon ». Cliquez sur **Choisir** et sélectionnez l’archive Linux ARM64 sur Mac ou `soloist.exe` sur Windows.

Cliquez sur **Vérifier**. Sur Mac, la première préparation télécharge des composants de Debian et [vfkit](https://github.com/crc-org/vfkit), vérifie leurs empreintes et effectue un test audio interne silencieux. Le moteur réserve 640 Mio de mémoire vive pendant son utilisation. Sur Windows, DHRSS contrôle le client et le câble. En mode automatique, il vérifie aussi le lecteur. Saisissez votre clé dans le champ masqué puis cliquez sur **Démarrer DHRSS**. Le client officiel conserve la clé et sa session sur cet ordinateur.

**Première association sur Mac** — Essayez d’abord depuis l’application Spotify du même Mac. La découverte initiale du pont est limitée au réseau privé du lecteur, aux appareils qui partagent les trois premiers nombres de l’adresse IPv4 du Mac. L’annonce temporaire se ferme après association. La présence sur un téléphone dès le premier lancement reste à vérifier.

### 5. Lancez votre premier morceau

1. Réglez l’ampli à faible niveau. Selon la session, Spotify peut restaurer un volume élevé.
2. Si le démarrage automatique est désactivé ou absent, ouvrez sur le lecteur **Music Server → Salon → Salon - Direct 24 bits** si vous avez choisi le nom Salon. Si le démarrage automatique est activé, laissez le lecteur disponible.
3. Dans Spotify, ouvrez la liste des appareils, sélectionnez **Salon** et lancez la lecture. Attendez quelques secondes.
4. Dans Spotify, ouvrez les réglages de qualité de cette destination et choisissez **Lossless** si disponible. Pour changer de titre ou faire une pause, continuez à utiliser Spotify.

**Comment vérifier la qualité ?** Le [client Soloist accepte le Lossless jusqu’à 24 bits / 44,1 kHz](https://developer.spotify.com/blog/2026-08-13-introducing-spotify-soloist). La qualité de départ dépend du morceau et des réglages Spotify. DHRSS produit un WAV 24 bits même lorsque la source est en 16 bits. Le format indiqué en façade décrit le trajet local. Il ne prouve ni la résolution d’origine ni l’identité numérique jusqu’au convertisseur.

## Utilisation quotidienne

Cliquez sur l’icône en forme d’onde dans la barre des menus sur Mac ou dans la zone de notification près de l’horloge sur Windows. Fermer la fenêtre des préférences laisse le pont actif.

| Menu | Fonction |
| --- | --- |
| **Switch Bridge On / Off** | Démarre ou arrête le pont en gardant les réglages. |
| **Preferences…** | Change le lecteur, les options de lecture, le nom affiché dans Spotify et Music Server, le programme Soloist ou la clé. Arrêtez le pont avant de modifier les réglages, puis redémarrez-le. Laissez le champ de clé vide pour conserver celle déjà enregistrée. |
| **Live Monitor…** | Montre les niveaux gauche et droit, les trames WAV envoyées, la réserve audio, le silence ajouté et les six derniers messages. |
| **Launch at Login** | Active ou désactive le démarrage du pont à l’ouverture de votre session. Option désactivée initialement. |
| **About DHRSS** | Ouvre ce guide. |
| **Quit DHRSS** | Arrête la diffusion et ferme l’application. |

Une trame réunit un échantillon gauche et un droit. Le compteur avance d’environ 44 100 trames par seconde. Il confirme l’envoi au lecteur, même pendant un silence. Les deux vumètres permettent de voir si ces trames contiennent du signal. Le journal de bureau reste en mémoire et disparaît à la fermeture.

## Si vous n’entendez rien

**Si Spotify reste sur « Connexion » au premier lancement sur Mac**, voici la procédure qui a permis d’associer notre appareil de test.

1. Arrêtez le pont avec **Switch Bridge Off**. Gardez le dossier de données de DHRSS. Téléchargez en plus le client officiel **Apple Silicon Mac**, extrayez-le puis ouvrez son dossier dans Terminal.
2. Exécutez la commande suivante en remplaçant `Salon` par le nom de votre pont. Elle utilise la session locale, sans clé à recopier dans le terminal.

```sh
./soloist --pair -n "Salon" -D "$HOME/Library/Application Support/DHRSS/etat"
```

3. Sélectionnez le pont dans Spotify. Une fois l’association terminée, la commande se ferme. Relancez **Switch Bridge On** en gardant l’archive **Linux ARM64** sélectionnée dans DHRSS. Choisissez à nouveau le pont et reprenez le morceau.

### Autres vérifications

- **DHRSS absent dans Spotify** — Vérifiez le nom choisi, le Wi-Fi et la clé. Placez les appareils sur le même réseau domestique, hors réseau invité. Autorisez le réseau local pour les applications concernées.
- **Spotify joue, le compteur reste immobile** — En mode manuel, ouvrez la piste sur le lecteur. En automatique, arrêtez la lecture précédente et videz la file. Mettez Spotify en pause, puis reprenez.
- **Le compteur avance, les deux niveaux restent à zéro** — Vérifiez la destination active dans Spotify. Sur Windows, vérifiez aussi le câble virtuel et les permissions audio. N’augmentez pas le volume pour compenser une absence de signal.
- **Les niveaux bougent mais la chaîne reste silencieuse** — Vérifiez la source de l’ampli et la prise en charge du WAV en direct. Essayez le mode manuel.
- **Coupure entre deux titres sur le Pioneer** — La mise à jour de la pochette peut rouvrir le flux. Décochez l’actualisation de la pochette pour conserver le flux continu. La lecture sans interruption n’est pas garantie.
- **Le pont fonctionnait puis s’est arrêté** — [Chaque version de Soloist expire 90 jours après sa compilation](https://developer.spotify.com/personal/documentation/soloist/concepts/overview). Téléchargez le nouveau client, arrêtez le pont et sélectionnez le nouveau programme dans Preferences.

## Vie privée, limites et licence

DHRSS utilise un lecteur à la fois sur un réseau de confiance. Le WAV et les pochettes circulent sur le réseau local en HTTP. Ne publiez aucun port sur Internet. La commande de Soloist reste sur la machine. DHRSS ne demande aucun compte supplémentaire. Soloist communique avec Spotify et gère son propre cache.

Pour retirer DHRSS, décochez **Launch at Login**, quittez le programme puis supprimez l’application. Pour effacer aussi la session locale, supprimez uniquement son dossier de données, `~/Library/Application Support/DHRSS` sur Mac ou `%LOCALAPPDATA%\DHRSS` sur Windows. Ne partagez jamais ce dossier.

Le [code de DHRSS est sous licence MIT](LICENSE). Spotify Soloist, les pilotes et les bibliothèques tierces gardent leurs propres licences. Le [client officiel est fourni séparément par Spotify](https://developer.spotify.com/personal/documentation/soloist). DHRSS est un projet indépendant pour une écoute personnelle. Aucune affiliation avec Spotify ni avec les marques de matériel. Les [conditions de Spotify](https://www.spotify.com/fr/legal/end-user-agreement/) et sa [politique développeur](https://developer.spotify.com/policy) restent applicables.
