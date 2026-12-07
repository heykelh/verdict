# Logo AutoVerdicts : fichiers pour le graphiste

Un A en haut, un V en bas, une autoroute au milieu ; à la place des pointillés de la route,
trois feux tricolores (rouge, orange, vert). Chaque élément porte un identifiant (`#A`, `#V`,
`#bord-haut`, `#bord-bas`, `#feu-rouge`, `#feu-orange`, `#feu-vert`) : les fichiers s'ouvrent et se
modifient dans Illustrator, Figma ou Inkscape.

| Fichier | Usage sur le site |
| --- | --- |
| `logo-statique.svg` | **Fichier maître**, encre sombre, sans animation : rapport PDF, documents. |
| `logo.svg` | Encre sombre sur fond clair (barre du haut, admin). Les feux s'allument au chargement. |
| `logo-blanc.svg` | Encre blanche sur fond sombre (en-tête du bilan). Même animation. |
| `logo-attente.svg` | Encre blanche, feux qui s'allument tour à tour en boucle : pendant l'analyse. |
| `../../app/icon.svg` | Icône d'onglet du navigateur (logo sur carré sombre). |

Modifier le logo : changer le dessin dans `logo-statique.svg`, puis reporter les mêmes tracés
(`#lettres`, `#autoroute`, `#feux`) dans les trois autres fichiers en gardant leur bloc `<style>`
(c'est lui qui anime les feux). Le nom « AutoVerdicts » à côté du logo est du texte du site.

Couleurs : encre `#101823` (ou `#F2F5F9` sur fond sombre), rouge `#E5483B`, orange `#F2A32E`,
vert `#2FB67C`.

Pour la future vidéo de présentation : le groupe `#autoroute` (deux bords qui dépassent des
lettres) est la route sur laquelle une voiture pourra rouler de gauche à droite pendant que les
feux passent du rouge au vert.
