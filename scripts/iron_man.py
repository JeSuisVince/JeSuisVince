"""Iron Man — le graphe de contributions GitHub en six Pierres.

L'année est découpée en six territoires, un par Pierre. Iron Man la traverse de gauche
à droite, sertit une Pierre à chaque territoire franchi, et quand les six brillent, le
claquement réduit l'année en poussière avant qu'elle ne se reforme.

Tout est en CSS : GitHub sert le SVG comme une image, donc aucun ``<script>`` ne
tournerait, mais les ``@keyframes`` et les propriétés personnalisées, oui.

    python3 scripts/iron_man.py <utilisateur> <dossier-de-sortie>

Le jeton se lit dans GITHUB_TOKEN. Il n'a besoin d'aucune permission particulière :
le calendrier de contributions est public.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

API = "https://api.github.com/graphql"

REQUETE = """
query($utilisateur: String!) {
  user(login: $utilisateur) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date weekday } }
      }
    }
  }
}
"""

# Les six Pierres, dans l'ordre où le gant les rencontre.
PIERRES = (
    ("Espace", "#3b82f6"),
    ("Esprit", "#facc15"),
    ("Réalité", "#ef4444"),
    ("Pouvoir", "#a855f7"),
    ("Temps", "#22c55e"),
    ("Âme", "#f97316"),
)

CASE = 11       # côté d'une case, en pixels
PAS = 13        # case + gouttière
MARGE_G = 26    # place pour les initiales des jours
MARGE_H = 20    # place pour les mois
BAS = 34        # place pour le gant et sa légende

# Une seconde de SVG = une seconde réelle ; la boucle entière dure DUREE.
DUREE = 18.0
FIN_COLLECTE = 0.62      # part de la boucle consacrée à la traversée
FIN_CLAQUEMENT = 0.80    # puis la poussière
# le reste : l'année se reforme

JOURS = ("L", "M", "M", "J", "V", "S", "D")
MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin",
        "juil.", "août", "sept.", "oct.", "nov.", "déc.")


@dataclass(frozen=True)
class Theme:
    nom: str
    vide: str
    texte: str
    fond: str


CLAIR = Theme("clair", "#ebedf0", "#57606a", "none")
SOMBRE = Theme("sombre", "#21262d", "#8b949e", "none")


@dataclass(frozen=True)
class Jour:
    semaine: int
    weekday: int
    compte: int
    date: str


def lire_le_calendrier(utilisateur: str, jeton: str) -> tuple[list[Jour], int]:
    corps = json.dumps({"query": REQUETE, "variables": {"utilisateur": utilisateur}}).encode()
    requete = urllib.request.Request(
        API, data=corps,
        headers={"Authorization": f"bearer {jeton}", "Content-Type": "application/json",
                 "User-Agent": "gant-de-l-infini"},
    )
    with urllib.request.urlopen(requete, timeout=30) as reponse:
        charge = json.load(reponse)
    if "errors" in charge:
        raise SystemExit(f"GraphQL a refusé : {charge['errors']}")
    utilisateur_lu = charge["data"]["user"]
    if utilisateur_lu is None:
        raise SystemExit(f"Utilisateur introuvable : {utilisateur}")
    calendrier = utilisateur_lu["contributionsCollection"]["contributionCalendar"]
    jours = [
        Jour(semaine=rang, weekday=jour["weekday"], compte=jour["contributionCount"], date=jour["date"])
        for rang, semaine in enumerate(calendrier["weeks"])
        for jour in semaine["contributionDays"]
    ]
    return jours, calendrier["totalContributions"]


def niveau(compte: int, plafond: int) -> int:
    """0 pour un jour vide, puis quatre intensités. Le plafond est le 90ᵉ centile et
    non le maximum : une seule journée énorme écraserait toute l'échelle."""
    if compte <= 0:
        return 0
    if plafond <= 1:
        return 4
    part = compte / plafond
    return 1 if part <= 0.25 else 2 if part <= 0.5 else 3 if part <= 0.85 else 4


def centile(valeurs: list[int], part: float) -> int:
    actifs = sorted(v for v in valeurs if v > 0)
    if not actifs:
        return 1
    return actifs[min(int(len(actifs) * part), len(actifs) - 1)]


def territoires(jours: list[Jour], semaines: int) -> list[int]:
    """La Pierre qui règne sur chaque semaine.

    Le découpage suit les jours ACTIFS, pas le calendrier : une année qui démarre par
    deux mois creux donnerait sinon une Pierre qui ne colore aucune case, et une
    légende qui annonce une couleur absente du graphe."""
    actifs = [0] * semaines
    for jour in jours:
        if jour.compte > 0:
            actifs[jour.semaine] += 1
    total = sum(actifs) or 1
    regne, cumul = [], 0
    for semaine in range(semaines):
        regne.append(min(cumul * len(PIERRES) // total, len(PIERRES) - 1))
        cumul += actifs[semaine]
    return regne


def frontieres(regne: list[int]) -> list[int]:
    """La semaine où chaque Pierre cède la place à la suivante — c'est là que le gant
    la sertit."""
    sorties = []
    for pierre in range(len(PIERRES)):
        semaines_de_la_pierre = [s for s, p in enumerate(regne) if p == pierre]
        sorties.append(max(semaines_de_la_pierre) + 1 if semaines_de_la_pierre else 0)
    return sorties


def _derive(graine: int) -> tuple[int, int]:
    """La poussière part dans une direction propre à chaque case. Déterministe : deux
    générations du même calendrier donnent le même SVG, donc aucun commit inutile."""
    x = (graine * 1103515245 + 12345) & 0x7FFFFFFF
    y = (graine * 69069 + 1) & 0x7FFFFFFF
    return (x % 29) - 14, -(y % 23) - 4


def _mois_des_semaines(jours: list[Jour], semaines: int) -> list[tuple[int, str]]:
    """Le libellé d'un mois se pose sur la première semaine qu'il occupe."""
    vus: dict[int, int] = {}
    for jour in jours:
        mois = int(jour.date[5:7])
        vus.setdefault(mois, jour.semaine)
    etiquettes = []
    for mois, semaine in sorted(vus.items(), key=lambda couple: couple[1]):
        if semaine < semaines - 1:
            etiquettes.append((semaine, MOIS[mois - 1]))
    return etiquettes


def _styles(theme: Theme, semaines: int, sorties: list[int]) -> str:
    collecte = FIN_COLLECTE * 100
    claquement = FIN_CLAQUEMENT * 100
    eclair = collecte + 2.5
    # Chaque Pierre s'allume quand le gant quitte son territoire, et s'éteint au claquement.
    allumages = "\n".join(
        f"""@keyframes allume{rang} {{
  0%, {sorties[rang] / max(semaines - 1, 1) * collecte:.2f}% {{ opacity: .2; r: 3.2; }}
  {min(sorties[rang] / max(semaines - 1, 1) * collecte + 1.2, collecte):.2f}%, {collecte:.2f}% {{ opacity: 1; r: 4.8; }}
  {claquement:.2f}%, 100% {{ opacity: .2; r: 3.2; }}
}}"""
        for rang in range(len(PIERRES))
    )
    return f"""
  .case {{
    animation:
      eclat {DUREE}s linear var(--t) infinite,
      poussiere {DUREE}s linear 0s infinite;
    transform-box: fill-box;
    transform-origin: center;
  }}
  .vide {{ animation: none; }}
  @keyframes eclat {{
    0%, 1.2% {{ filter: none; }}
    3.4% {{ filter: brightness(2.1) saturate(1.5) drop-shadow(0 0 3px currentColor); }}
    8% {{ filter: brightness(1.25) saturate(1.15); }}
    100% {{ filter: brightness(1.25) saturate(1.15); }}
  }}
  @keyframes poussiere {{
    0%, {collecte:.2f}% {{ opacity: 1; transform: none; }}
    {claquement:.2f}% {{ opacity: 0; transform: translate(calc(var(--dx) * 1px), calc(var(--dy) * 1px)) scale(.15) rotate(35deg); }}
    {claquement + 6:.2f}% {{ opacity: 0; transform: translate(calc(var(--dx) * 1px), calc(var(--dy) * 1px)) scale(.15) rotate(35deg); }}
    100% {{ opacity: 1; transform: none; }}
  }}
  .gant {{ animation: traverse {DUREE}s linear 0s infinite; }}
  @keyframes traverse {{
    0% {{ transform: translateX(0); opacity: 1; }}
    {collecte:.2f}% {{ transform: translateX({(semaines - 1) * PAS}px); opacity: 1; }}
    {claquement:.2f}% {{ transform: translateX({(semaines - 1) * PAS}px); opacity: 1; }}
    {claquement + 4:.2f}% {{ transform: translateX({(semaines - 1) * PAS}px); opacity: 0; }}
    {claquement + 10:.2f}%, 100% {{ transform: translateX(0); opacity: 0; }}
  }}
  .eclair {{ animation: claque {DUREE}s linear 0s infinite; }}
  @keyframes claque {{
    0%, {collecte:.2f}% {{ opacity: 0; }}
    {eclair:.2f}% {{ opacity: .85; }}
    {collecte + 7:.2f}%, 100% {{ opacity: 0; }}
  }}
{allumages}
  @media (prefers-reduced-motion: reduce) {{
    .case, .gant, .eclair {{ animation: none; }}
    .gant, .eclair {{ opacity: 0; }}
  }}
"""


def svg(jours: list[Jour], total: int, theme: Theme) -> str:
    semaines = max(jour.semaine for jour in jours) + 1
    regne = territoires(jours, semaines)
    sorties = frontieres(regne)
    plafond = centile([jour.compte for jour in jours], 0.90)
    largeur = MARGE_G + semaines * PAS + 8
    hauteur = MARGE_H + 7 * PAS + BAS

    cases = []
    for jour in jours:
        x = MARGE_G + jour.semaine * PAS
        y = MARGE_H + jour.weekday * PAS
        n = niveau(jour.compte, plafond)
        if n == 0:
            cases.append(
                f'<rect class="case vide" x="{x}" y="{y}" width="{CASE}" height="{CASE}" rx="2.5" fill="{theme.vide}"/>'
            )
            continue
        nom, couleur = PIERRES[regne[jour.semaine]]
        instant = jour.semaine / max(semaines - 1, 1) * FIN_COLLECTE * DUREE
        dx, dy = _derive(jour.semaine * 7 + jour.weekday)
        opacite = (0.34, 0.56, 0.78, 1.0)[n - 1]
        cases.append(
            f'<rect class="case" x="{x}" y="{y}" width="{CASE}" height="{CASE}" rx="2.5" '
            f'fill="{couleur}" color="{couleur}" fill-opacity="{opacite}" '
            f'style="--t:{instant:.2f}s;--dx:{dx};--dy:{dy}" '
            f'><title>{jour.date} — {jour.compte} contribution{"s" if jour.compte > 1 else ""} · Pierre de {nom}</title></rect>'
        )

    etiquettes = "".join(
        f'<text x="{MARGE_G + semaine * PAS}" y="{MARGE_H - 7}" class="legende">{libelle}</text>'
        for semaine, libelle in _mois_des_semaines(jours, semaines)
    )
    initiales = "".join(
        f'<text x="{MARGE_G - 7}" y="{MARGE_H + rang * PAS + CASE - 2}" class="legende" text-anchor="end">{JOURS[rang]}</text>'
        for rang in range(7) if rang % 2 == 0
    )

    # Le gant : une main stylisée, les six Pierres serties au dos.
    centre_y = MARGE_H + 3 * PAS + CASE / 2
    # Le casque d'Iron Man : rouge, plastron doré, deux fentes qui brillent. À cette
    # échelle une case fait 11 px — seule la silhouette et la couleur se lisent, donc
    # pas un détail de plus que ces cinq formes.
    heros = (
        f'<g class="gant" transform="translate({MARGE_G - 1},0)">'
        f'<g transform="translate(0,{centre_y}) scale(1.25)">'
        f'<ellipse cx="0" cy="3" rx="16" ry="19" fill="#000" opacity=".2"/>'
        f'<path d="M-13 -9 q0 -9 13 -9 q13 0 13 9 l0 11 q0 10 -13 16 q-13 -6 -13 -16 z" fill="#9e1b24"/>'
        f'<path d="M-13 -9 q0 -9 13 -9 q13 0 13 9 l0 3 q-13 -4 -26 0 z" fill="#c62833"/>'
        f'<path d="M-8.5 -6 q0 -5 8.5 -5 q8.5 0 8.5 5 l0 9 q0 7 -8.5 12 q-8.5 -5 -8.5 -12 z" fill="#e8b23a"/>'
        f'<path d="M-7.5 -3.2 l6 -1.4 l0 3.4 l-6 1.1 z" fill="#eafaff" filter="url(#lueur)"/>'
        f'<path d="M7.5 -3.2 l-6 -1.4 l0 3.4 l6 1.1 z" fill="#eafaff" filter="url(#lueur)"/>'
        f'<path d="M-3.5 8 l7 0" stroke="#9e7410" stroke-width="1.3" stroke-linecap="round"/>'
        f'</g></g>'
    )

    legende_pierres = "".join(
        f'<circle class="pierre" cx="{MARGE_G + 6 + rang * 86}" cy="{hauteur - 12}" r="3.2" '
        f'fill="{couleur}" opacity=".22" style="animation:allume{rang} {DUREE}s linear 0s infinite"/>'
        f'<text x="{MARGE_G + 15 + rang * 86}" y="{hauteur - 8}" class="legende">{nom}</text>'
        for rang, (nom, couleur) in enumerate(PIERRES)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" viewBox="0 0 {largeur} {hauteur}" role="img" aria-label="Iron Man traverse {total} contributions réparties en six Pierres, les sertit une à une, puis claque des doigts.">
<defs><filter id="lueur" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="1.1" result="f"/><feMerge><feMergeNode in="f"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<style>
  text.legende {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 9px; fill: {theme.texte}; }}
{_styles(theme, semaines, sorties)}
</style>
<g>{etiquettes}{initiales}</g>
<g>{"".join(cases)}</g>
<rect class="eclair" x="0" y="0" width="{largeur}" height="{hauteur}" fill="#fff3c4" opacity="0"/>
{heros}
<g>{legende_pierres}</g>
</svg>
"""


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    utilisateur, sortie = sys.argv[1], sys.argv[2]
    jeton = os.environ.get("GITHUB_TOKEN", "")
    if not jeton:
        raise SystemExit("GITHUB_TOKEN manquant.")
    jours, total = lire_le_calendrier(utilisateur, jeton)
    os.makedirs(sortie, exist_ok=True)
    for theme, fichier in ((CLAIR, "iron-man.svg"), (SOMBRE, "iron-man-sombre.svg")):
        chemin = os.path.join(sortie, fichier)
        with open(chemin, "w", encoding="utf-8") as sortie_fichier:
            sortie_fichier.write(svg(jours, total, theme))
        print(f"{chemin} — {len(jours)} jours, {total} contributions, thème {theme.nom}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
