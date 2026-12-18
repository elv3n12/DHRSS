# Quels lecteurs fonctionnent ?

Un fabricant peut proposer plusieurs générations de lecteurs réseau très différentes. DHRSS choisit ses fonctions d’après les capacités du lecteur. Un seul profil spécialisé est proposé pour l’instant, celui du Pioneer N-50AE.

| Essai | Résultat et portée |
| --- | --- |
| Synology DS1019+ Intel → Pioneer N-50AE, firmware 2151-0000-0000-0011 | Écoute confirmée avec le prototype sur le NAS. Affichage du titre, artiste, album et de la pochette. Spotify a proposé Lossless 16 et 24 bits selon le titre. Le lecteur a signalé WAV/44.1kHz/24bit. |
| Mode manuel du N-50AE | Le lecteur a parcouru le catalogue et ouvert la piste WAV d’essai depuis Music Server. |
| Profil Pioneer automatique | Lecture, pause, reprise et changement naturel de morceau observés. Après sept secondes de pause, le profil rend le lecteur disponible. La durée d’une coupure éventuelle lors du changement de pochette reste à mesurer. |
| Diagnostic DHRSS sur le vrai lecteur | Reconnaissance du modèle et du WAV. Refus de prendre la main pendant une lecture déjà active. |
| Démarrage DSM | La tâche du prototype a été essayée avec et sans service déjà actif. Aucun redémarrage physique du NAS requis pour ces essais. |
| Relais Linux Intel et ARM64 | Le test local de PipeWire a retrouvé 11 025 trames stéréo à l’identique sur un NAS Intel et dans une VM Linux ARM64. Installation et renouvellement du client testés en VM. Raspberry Pi physique à tester. |
| UPnP générique | Lecteur simulé avec AVTransport v2 et ConnectionManager v1, sans service de volume. Lecture HTTP, WAV et x-wav, refus d’une file occupée et restitution du lecteur. |
| Application Mac Apple Silicon | Découverte du N-50AE, session Soloist et écoute confirmée. Le Pioneer a indiqué WAV 24 bits / 44,1 kHz et chargé les pochettes. Aucun périphérique Core Audio utilisé par le moteur pendant cet essai. La première association a nécessité le mode `--pair` du client Mac. La découverte depuis le téléphone reste à valider. |
| PC Windows x64 | Le trajet audio réel avec VB-CABLE reste à valider sur un PC. |
| Denon, Yamaha, Lumin et autres | Aucun résultat matériel revendiqué. Les modèles et les versions de firmware comptent. |

Le format de sortie reste stéréo PCM 24 bits à 44 100 trames par seconde. Le moteur n’effectue aucune conversion vers 96 ou 192 kHz. Le volume logiciel, la normalisation Spotify, la sortie virtuelle du système et le lecteur peuvent modifier les échantillons. Le compteur de trames mesure ce que le serveur a écrit. Il ne mesure pas ce qui atteint le convertisseur.

## Comment DHRSS choisit le profil sur Mac et Windows

La détection interroge uniquement le lecteur sélectionné. Elle vérifie les services de commande, l’annonce explicite de WAV sur HTTP et la lecture de l’état du transport et de la file. Un lecteur occupé reste identifiable. DHRSS contrôle sa disponibilité au moment de démarrer la musique.

Les réglages avancés permettent de sélectionner un profil compatible ou de revenir à **Automatique (recommandé)**. Si seule la lecture manuelle est proposée, aucun sélecteur n’apparaît. Une adresse saisie à la main ne garantit pas que le lecteur sache lire le flux. Si l’appareil était éteint pendant le test, allumez-le et relancez la recherche.

## Fonctionnement des profils

- **Manuel** — Le lecteur découvre le serveur et ouvre la piste en direct. Les requêtes HTTP ne sont acceptées que depuis l’adresse IP configurée. Une application externe qui navigue dans les albums depuis un autre appareil peut donc ne pas fonctionner.
- **UPnP automatique** — Le lecteur doit se présenter comme un MediaRenderer, annoncer un format compatible et répondre aux commandes standard [AVTransport](https://upnp.org/specs/av/UPnP-av-AVTransport-v1-Service.pdf). DHRSS attend un transport arrêté et une file vide. La pause libère la ressource. L’affichage des métadonnées peut rester sur le premier morceau. Le contrôle générique ne connaît pas la source physique de l’ampli.
- **Pioneer** — Le pont vérifie le modèle, la source Network et l’état du service réseau avant la prise de main. Une nouvelle piste peut rouvrir le flux pour actualiser la façade. L’option de flux continu évite cette opération.

## Signaler un essai

[Ouvrir une nouvelle fiche](https://github.com/elv3n12/DHRSS/issues/new). Indiquez la marque, le modèle, le firmware, le système qui héberge DHRSS, le mode essayé et le résultat. Précisez si le son est audible et si le titre et la pochette changent. La qualité affichée par Spotify et celle affichée par le lecteur sont deux observations différentes.

N’envoyez jamais de clé, de session, d’adresse IP, d’identifiant matériel, d’archive installée ni de journal brut. Ne lancez aucun essai à un niveau d’amplification élevé.

## À l’origine du projet

Les témoignages concernant [les appareils Connect tiers](https://community.spotify.com/forum/en/discussion/7196409/lossless-playback-on-third-party-connect-devices), [un ampli Denon AVR-X1300W](https://www.avforums.com/threads/spotify-lossless-solutions-for-older-denon-avr-x1300w.2541337/) et [une chaîne pilotée via DLNA](https://www.reddit.com/r/BudgetAudiophile/comments/xnue76/spotify_streaming_to_hifi_over_dlna/) illustrent le besoin. Ils ne constituent pas des tests de compatibilité DHRSS.
