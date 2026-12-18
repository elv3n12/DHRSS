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
