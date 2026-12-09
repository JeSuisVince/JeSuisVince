"""Guts — le graphe de contributions GitHub, tranché.

Guts traverse l'année de gauche à droite ; chaque colonne qu'il dépasse s'effondre
derrière lui, puis l'année se reforme. Pas de visage à rater : une silhouette noire et
une épée énorme se lisent à n'importe quelle taille, ce qu'aucun portrait ne fait à
onze pixels par case.

Tout est en CSS : GitHub sert le SVG comme une image, donc aucun ``<script>`` ne
tournerait, mais les ``@keyframes`` et les propriétés personnalisées, oui.

    python3 scripts/guts.py <utilisateur> <dossier-de-sortie>

Le jeton se lit dans GITHUB_TOKEN. Il n'a besoin d'aucune permission particulière :
le calendrier de contributions est public.
"""

from __future__ import annotations

import json
import os
import sys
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

# L'acier vers le sang : l'échelle de Berserk, et toujours une échelle d'intensité.
NIVEAUX = ("#6b7280", "#9f3a3a", "#c0392b", "#e03131")

CASE = 11
PAS = 13
MARGE_G = 26
MARGE_H = 20
BAS = 26

DUREE = 16.0
FIN_TRAVERSEE = 0.72     # part de la boucle où Guts marche
# le reste : l'année se relève

JOURS = ("L", "M", "M", "J", "V", "S", "D")
MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin",
        "juil.", "août", "sept.", "oct.", "nov.", "déc.")

# Guts, de profil, le Dragonslayer levé. Une silhouette, pas un portrait.
PALETTE = {
    "K": "#15151c", "k": "#2e2e3c", "S": "#7f858f", "s": "#c6ccd6",
    "o": "#4a4f57", "H": "#5a3a22", "R": "#a8201a", "F": "#d9a07a", "W": "#ffffff",
}
GUTS = (
    "..................ss.",
    ".................sSS.",
    "................sSSo.",
    "...............sSSo..",
    "..............sSSo...",
    ".............sSSo....",
    "............sSSo.....",
    "...........sSSo......",
    "..........sSSo.......",
    ".........sSSo........",
    "........sSSo.........",
    ".......HHHo..........",
    "......HH.............",
    "...kKKKk.............",
    "..kKFFFKk............",
    "..kKFWFFk............",
    "..kKKFFKk............",
    ".RkKKKKKkR...........",
    ".RRkKKKKkRR..........",
    "..RkKKKKkR...........",
    "...kKKKKk............",
    "...kKk.kKk...........",
    "...kKk.kKk...........",
    "..kKKk.kKKk..........",
)
ECHELLE = 2


@dataclass(frozen=True)
class Theme:
    nom: str
    vide: str
    texte: str
    halo: str
    halo_opacite: str


# Sur fond clair une ombre détache la silhouette ; sur fond sombre elle l'y noierait,
# il faut au contraire l'éclairer.
CLAIR = Theme("clair", "#ebedf0", "#57606a", "#000000", ".22")
SOMBRE = Theme("sombre", "#21262d", "#8b949e", "#c9d4e4", ".30")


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
                 "User-Agent": "guts-contribution-graph"},
    )
    with urllib.request.urlopen(requete, timeout=30) as reponse:
        charge = json.load(reponse)
    if "errors" in charge:
        raise SystemExit(f"GraphQL a refusé : {charge['errors']}")
    lu = charge["data"]["user"]
    if lu is None:
        raise SystemExit(f"Utilisateur introuvable : {utilisateur}")
    calendrier = lu["contributionsCollection"]["contributionCalendar"]
    jours = [
        Jour(rang, jour["weekday"], jour["contributionCount"], jour["date"])
        for rang, semaine in enumerate(calendrier["weeks"])
        for jour in semaine["contributionDays"]
    ]
    return jours, calendrier["totalContributions"]


def centile(valeurs: list[int], part: float) -> int:
    actifs = sorted(v for v in valeurs if v > 0)
    return actifs[min(int(len(actifs) * part), len(actifs) - 1)] if actifs else 1


def niveau(compte: int, plafond: int) -> int:
    """0 pour un jour vide, puis quatre intensités. Le plafond est le 90ᵉ centile et non
    le maximum : une seule journée énorme écraserait toute l'échelle."""
    if compte <= 0:
        return 0
    if plafond <= 1:
        return 4
    part = compte / plafond
    return 1 if part <= 0.25 else 2 if part <= 0.5 else 3 if part <= 0.85 else 4


def _chute(graine: int) -> tuple[int, int]:
    """Chaque case tombe à sa façon. Déterministe : deux générations du même calendrier
    donnent le même SVG, donc aucun commit inutile."""
    x = (graine * 1103515245 + 12345) & 0x7FFFFFFF
    y = (graine * 69069 + 1) & 0x7FFFFFFF
    return (x % 23) - 11, (y % 17) + 26


def _mois(jours: list[Jour], semaines: int) -> list[tuple[int, str]]:
    premiere: dict[int, int] = {}
    for jour in jours:
        premiere.setdefault(int(jour.date[5:7]), jour.semaine)
    return [(s, MOIS[m - 1]) for m, s in sorted(premiere.items(), key=lambda c: c[1]) if s < semaines - 1]


def _guts(x: int, y: int, theme: Theme) -> str:
    largeur_px = len(GUTS[0]) * ECHELLE
    hauteur_px = len(GUTS) * ECHELLE
    halo = (f'<ellipse cx="{x + largeur_px * 0.28}" cy="{y + hauteur_px * 0.62}" '
            f'rx="{largeur_px * 0.34}" ry="{hauteur_px * 0.42}" fill="{theme.halo}" '
            f'opacity="{theme.halo_opacite}" filter="url(#flou)"/>')
    return halo + "".join(
        f'<rect x="{x + cx * ECHELLE}" y="{y + cy * ECHELLE}" '
        f'width="{ECHELLE}" height="{ECHELLE}" fill="{PALETTE[c]}"/>'
        for cy, ligne in enumerate(GUTS)
        for cx, c in enumerate(ligne) if c != "."
    )


def _styles(semaines: int) -> str:
    fin = FIN_TRAVERSEE * 100
    return f"""
  .case {{
    animation: fauchee {DUREE}s cubic-bezier(.4,0,.8,.4) var(--t) infinite;
    transform-box: fill-box; transform-origin: center;
  }}
  .vide {{ animation: none; }}
  @keyframes fauchee {{
    0%, 1% {{ opacity: 1; transform: none; }}
    3% {{ opacity: 1; transform: translateY(-2px) scale(1.12); }}
    {100 - fin:.2f}% {{ opacity: 0;
      transform: translate(calc(var(--dx) * 1px), calc(var(--dy) * 1px)) rotate(62deg) scale(.5); }}
    {100 - fin + 8:.2f}% {{ opacity: 0;
      transform: translate(calc(var(--dx) * 1px), calc(var(--dy) * 1px)) rotate(62deg) scale(.5); }}
    100% {{ opacity: 1; transform: none; }}
  }}
  .guts {{ animation: marche {DUREE}s linear 0s infinite; }}
  @keyframes marche {{
    0% {{ transform: translateX(-14px); opacity: 0; }}
    3% {{ transform: translateX(0); opacity: 1; }}
    {fin:.2f}% {{ transform: translateX({(semaines - 1) * PAS}px); opacity: 1; }}
    {fin + 5:.2f}%, 100% {{ transform: translateX({(semaines - 1) * PAS + 30}px); opacity: 0; }}
  }}
  .taille {{ animation: eclair {DUREE}s linear 0s infinite; }}
  @keyframes eclair {{
    0%, 2% {{ opacity: 0; }}
    4% {{ opacity: .9; }}
    {fin:.2f}% {{ opacity: .9; }}
    {fin + 4:.2f}%, 100% {{ opacity: 0; }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    .case, .guts, .taille {{ animation: none; }}
    .guts, .taille {{ opacity: 0; }}
  }}
"""


def svg(jours: list[Jour], total: int, theme: Theme) -> str:
    semaines = max(jour.semaine for jour in jours) + 1
    plafond = centile([jour.compte for jour in jours], 0.90)
    largeur = MARGE_G + semaines * PAS + 10
    hauteur = MARGE_H + 7 * PAS + BAS

    cases = []
    for jour in jours:
        x, y = MARGE_G + jour.semaine * PAS, MARGE_H + jour.weekday * PAS
        n = niveau(jour.compte, plafond)
        if n == 0:
            cases.append(f'<rect class="case vide" x="{x}" y="{y}" width="{CASE}" height="{CASE}" rx="2.5" fill="{theme.vide}"/>')
            continue
        instant = jour.semaine / max(semaines - 1, 1) * FIN_TRAVERSEE * DUREE
        dx, dy = _chute(jour.semaine * 7 + jour.weekday)
        cases.append(
            f'<rect class="case" x="{x}" y="{y}" width="{CASE}" height="{CASE}" rx="2.5" '
            f'fill="{NIVEAUX[n - 1]}" style="--t:{instant:.2f}s;--dx:{dx};--dy:{dy}"'
            f'><title>{jour.date} — {jour.compte} contribution{"s" if jour.compte > 1 else ""}</title></rect>'
        )

    etiquettes = "".join(
        f'<text x="{MARGE_G + s * PAS}" y="{MARGE_H - 7}" class="legende">{m}</text>'
        for s, m in _mois(jours, semaines)
    )
    initiales = "".join(
        f'<text x="{MARGE_G - 7}" y="{MARGE_H + r * PAS + CASE - 2}" class="legende" text-anchor="end">{JOURS[r]}</text>'
        for r in range(7) if r % 2 == 0
    )

    # La taille : le sillon de l'épée, qui accompagne Guts sans jamais le quitter.
    haut, bas = MARGE_H - 4, MARGE_H + 7 * PAS + 2
    sillon = (
        f'<g class="guts"><g class="taille">'
        f'<path d="M{MARGE_G + 26} {haut} L{MARGE_G + 6} {bas} l6 0 L{MARGE_G + 32} {haut} z" fill="#e8eaed" opacity=".75"/>'
        f'<path d="M{MARGE_G + 24} {haut} L{MARGE_G + 4} {bas} l2 0 L{MARGE_G + 26} {haut} z" fill="#fff"/>'
        f'</g>'
        f'{_guts(MARGE_G - 14, MARGE_H + 3, theme)}'
        f'</g>'
    )

    echelle = "".join(
        f'<rect x="{largeur - 118 + rang * 15}" y="{hauteur - 16}" width="{CASE}" height="{CASE}" rx="2.5" fill="{couleur}"/>'
        for rang, couleur in enumerate(NIVEAUX)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" viewBox="0 0 {largeur} {hauteur}" role="img" aria-label="Guts traverse une année de {total} contributions ; chaque colonne qu'il dépasse s'effondre derrière lui, puis l'année se reforme.">
<defs><filter id="flou" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="3.5"/></filter></defs>
<style>
  text.legende {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 9px; fill: {theme.texte}; }}
{_styles(semaines)}
</style>
<g>{etiquettes}{initiales}</g>
<g>{"".join(cases)}</g>
{sillon}
<g><text x="{largeur - 150}" y="{hauteur - 7}" class="legende">Moins</text>{echelle}<text x="{largeur - 28}" y="{hauteur - 7}" class="legende">Plus</text></g>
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
    for theme, fichier in ((CLAIR, "guts.svg"), (SOMBRE, "guts-sombre.svg")):
        chemin = os.path.join(sortie, fichier)
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(svg(jours, total, theme))
        print(f"{chemin} — {len(jours)} jours, {total} contributions, thème {theme.nom}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
