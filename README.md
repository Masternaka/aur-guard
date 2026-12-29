# AUR Guard

Le réglage utilisateur `makepkgbin` de yay pointe vers `~/.local/bin/aur-guard`. Il couvre les appels à makepkg par ce chemin, y compris depuis le menu AUR et les mises à jour Omarchy. Il ne filtre pas pacman, makepkg direct, les commandes qui remplacent ce réglage ou les installations sans appel à makepkg. Les constructions locales avec yay -B hors dépôt AUR sont également bloquées.

## Utilisation

- `aur-guard historique` affiche les 50 derniers contrôles. Les rapports et les recettes approuvées restent dans `~/.local/state/aur-guard/`.
- Dans un dépôt Git AUR de yay, `aur-guard verifier` analyse sans compiler.
- Un risque modéré nécessite la saisie de `AUTORISER` dans le terminal. Entrée annule. Un risque élevé ou un échec de vérification bloque l'appel. Les notifications nécessitent une session de bureau.
- Un verdict faible reste valable 24 h à fichiers et mainteneur identiques. Une dérogation est limitée au même processus parent pendant une heure au plus. Un changement de recette impose une nouvelle analyse.
- Pour désactiver, retirer uniquement la clé `makepkgbin` de `~/.config/yay/config.json`. Vérifier avec `yay -Pg`.

## Fichiers et icônes PNG

Les fichiers texte restent limités à 80 000 octets au total. Les images `.png` non exécutables disposent de 2 Mio au total. AUR Guard vérifie leur empreinte Git, la structure des blocs, leurs CRC et la décompression des pixels. Gemini reçoit le nom du fichier, ses dimensions, sa taille et son empreinte SHA-256. Les pixels et les métadonnées de l’image restent en local. Une modification de l’image entraîne une nouvelle analyse.

Seuls certains PNG sont acceptés (8 bits par canal, sans entrelacement, en niveaux de gris ou RVB, avec ou sans transparence, jusqu’à 2 048 × 2 048 pixels). Les images à palette et certains blocs de métadonnées sont refusés. Les autres fichiers binaires restent bloqués.

## Limites

Les fichiers texte suivis du dépôt, leur différence avec la recette approuvée et le mainteneur sont envoyés à Gemini Neon Medium via agy. Les appels consomment le quota et peuvent être conservés par Antigravity. Ne pas ajouter de données privées aux recettes. Un lien symbolique, une recette binaire ou trop longue, une origine inhabituelle ou une modification locale peuvent provoquer un refus. Une modification automatique de pkgver peut également bloquer certains paquets de développement.

Le contrôle statique ne prouve pas l'innocuité du code. Les sources distantes, les binaires, les fichiers non suivis et l'environnement de compilation ne sont pas intégralement contrôlés. Ce mécanisme n'isole pas makepkg. Un programme avec les droits de l'utilisateur peut modifier la configuration ou le cache.

## Tests

Depuis ce répertoire, lancer `python -m unittest -v`. Les tests simulent Gemini et makepkg et ne nécessitent pas le réseau.
