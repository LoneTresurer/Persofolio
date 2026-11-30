"""
v58 — la performance suit la convention du relevé Boursorama.

    rendement du jour = valeur du jour ÷ (valeur de la veille + flux du jour) − 1

Deux conséquences vérifiées ici : les titres achetés le jour même sont valorisés à la
clôture du soir, et le tout premier jour devient mesurable — donc les frais de courtage
payés ce jour-là entrent enfin dans la performance.

Aucun réseau, aucun fichier : les cours sont fournis à la main.
"""
import sys, pathlib

RACINE = pathlib.Path(__file__).resolve().parent
BACKEND = RACINE / "backend" if (RACINE / "backend").is_dir() else RACINE
sys.path.insert(0, str(BACKEND))

import pandas as pd
import routes_portefeuille as rp

ok = 0
def verif(nom, condition, detail=""):
    global ok
    print(f"  {'✓' if condition else '✗'} {nom}{(' — ' + detail) if detail else ''}")
    assert condition, nom
    ok += 1


def achat(date, ticker, q, prix, frais):
    return {"date": date, "type": "ACHAT", "ticker": ticker, "quantite": q,
            "prix": prix, "frais_eur": frais, "montant_eur": None, "taux_eur": 1.0,
            "devise": "EUR"}


def rejouer(ops, cours):
    """cours : {jour: {ticker: clôture}}. Renvoie les points de la série."""
    jours = pd.to_datetime(sorted(cours))
    tickers = sorted({tk for c in cours.values() for tk in c})
    clotures = pd.DataFrame(
        [[cours[j.strftime("%Y-%m-%d")].get(tk) for tk in tickers] for j in jours],
        index=jours, columns=tickers)
    taux = pd.DataFrame({"EUR": [1.0] * len(jours)}, index=jours)
    return rp._parcourir(ops, jours, clotures, taux)


# ── Le cas réel : trois ETF achetés le même jour, plus rien ensuite ──────────
# Prix payés et frais tels qu'enregistrés ; clôtures du soir relevées sur Yahoo.
OPS = [achat("2024-09-09", "PUST.PA", 15, 67.74, 2.90),
       achat("2024-09-09", "PANX.PA", 20, 51.263, 2.90),
       achat("2024-09-09", "CW8.PA",   4, 508.51, 3.80)]
COURS = {
    "2024-09-09": {"PUST.PA": 67.42, "PANX.PA": 50.92, "CW8.PA": 508.67},
    "2024-09-10": {"PUST.PA": 68.18, "PANX.PA": 51.56, "CW8.PA": 509.54},
    "2026-11-27": {"PUST.PA": 97.45, "PANX.PA": 74.76, "CW8.PA": 691.24},
}
COUT  = 15 * 67.74 + 20 * 51.263 + 4 * 508.51      # 4 075,40 €
FRAIS = 2.90 + 2.90 + 3.80                          # 9,60 €
SOIR  = 15 * 67.42 + 20 * 50.92 + 4 * 508.67        # 4 064,38 €
FIN   = 15 * 97.45 + 20 * 74.76 + 4 * 691.24        # 5 721,91 €

pts = rejouer(OPS, COURS)

print("\n══ Le premier jour est mesuré, frais compris ══")
p0 = pts[0]
verif("la journée d'achat est mesurée", p0["mesure"] is True)
verif("les titres achetés le jour même sont valorisés à la clôture",
      abs(p0["titres_eur"] - SOIR) < 0.01, f"{p0['titres_eur']:.2f} € (attendu {SOIR:.2f})")
verif("la base du jour est le coût + les frais",
      abs(p0["denominateur"] - (COUT + FRAIS)) < 0.01,
      f"{p0['denominateur']:.2f} € (attendu {COUT + FRAIS:.2f})")
attendu0 = 100.0 * SOIR / (COUT + FRAIS)
verif("l'indice recule du jour même", abs(p0["base"] - attendu0) < 1e-6,
      f"{p0['base']:.4f} (attendu {attendu0:.4f})")

print("\n══ La performance cumulée vaut celle du relevé Boursorama ══")
attendu = FIN / (COUT + FRAIS) - 1
obtenu = pts[-1]["base"] / 100.0 - 1
verif("valeur finale ÷ (coût + frais) − 1", abs(obtenu - attendu) < 1e-9,
      f"{obtenu * 100:+.2f} % (attendu {attendu * 100:+.2f} %)")

ancien = FIN / COUT - 1          # ce que donnait l'ancienne convention
verif("l'ancienne convention était plus flatteuse", ancien > obtenu,
      f"ancienne {ancien * 100:+.2f} %, écart {100 * (ancien - obtenu):+.2f} pt")
verif("et l'écart vaut exactement les frais du premier jour",
      abs((1 + ancien) / (1 + obtenu) - (COUT + FRAIS) / COUT) < 1e-12)

print("\n══ Les jours sans mouvement sont inchangés ══")
# Entre le 10/09/2024 et le 27/11/2026, aucun flux : le rendement est le simple
# rapport des valorisations, identique dans les deux conventions.
r = pts[-1]["base"] / pts[1]["base"] - 1
verif("rendement = valeur du jour ÷ valeur de la veille − 1",
      abs(r - (FIN / pts[1]["titres_eur"] - 1)) < 1e-9, f"{r * 100:+.2f} %")

print("\n══ Les garde-fous tiennent ══")
vide = rejouer([], {"2026-11-26": {}, "2026-11-27": {}})
verif("un compte sans opération ne produit aucun rendement",
      all(not p["mesure"] for p in vide))
verif("et son indice reste à 100", all(abs(p["base"] - 100.0) < 1e-9 for p in vide))

# Une vente au cours de la veille, marché inchangé : le rendement du jour doit être
# nul. C'est le contrôle qui vérifie que le flux retiré du dénominateur est bien à la
# même échelle que la valorisation à laquelle on le retranche.
#
# La convention suppose que le flux survient en début de journée, donc à un prix voisin
# de la clôture précédente. Sur des jours réellement consécutifs — ce que produit la
# série de l'application, qui couvre tous les jours calendaires — l'écart est du second
# ordre. Le test respecte donc cette contrainte au lieu de la violer.
COURS_VENTE = dict(COURS)
COURS_VENTE["2026-11-26"] = dict(COURS["2026-11-27"])
vendu = OPS + [{"date": "2026-11-27", "type": "VENTE", "ticker": "PUST.PA",
                "quantite": 15, "prix": 97.45, "frais_eur": 0.0,
                "montant_eur": None, "taux_eur": 1.0, "devise": "EUR"}]
pv = rejouer(vendu, COURS_VENTE)
verif("une vente partielle reste mesurée", pv[-1]["mesure"] is True)
reste = 20 * 74.76 + 4 * 691.24
verif("le dénominateur retire la position vendue",
      abs(pv[-1]["denominateur"] - reste) < 0.01,
      f"{pv[-1]['denominateur']:.2f} € (attendu {reste:.2f})")
verif("vendre au cours de la veille ne crée aucun rendement",
      abs(pv[-1]["base"] / pv[-2]["base"] - 1) < 1e-9,
      f"{100 * (pv[-1]['base'] / pv[-2]['base'] - 1):+.6f} %")

print("\n══ Les lignes du tableau de performance ══")
# « Depuis l'ouverture » doit concorder avec le gain total de l'en-tête : la première
# journée, celle qui porte les frais d'entrée, ne doit pas s'annuler.
ouverture = rp._perf_entre(pts, pts[0]["horodatage"])
verif("depuis l'ouverture = valeur finale ÷ (coût + frais) − 1",
      # Tolérance au centième de point : _perf_entre arrondit son résultat.
      abs(ouverture["cumul_pct"] - (FIN / (COUT + FRAIS) - 1) * 100) < 0.005,
      f"{ouverture['cumul_pct']:+.2f} %")

# Une fenêtre qui s'ouvre en cours d'historique part, elle, de la CLÔTURE de son
# premier jour : la séance de ce jour-là appartient à la période précédente.
milieu = rp._perf_entre(pts, pts[1]["horodatage"])
attendu_milieu = FIN / pts[1]["titres_eur"] - 1
verif("une fenêtre en cours d'historique reste clôture à clôture",
      abs(milieu["cumul_pct"] - attendu_milieu * 100) < 0.005,
      f"{milieu['cumul_pct']:+.2f} % (attendu {attendu_milieu * 100:+.2f} %)")
verif("les deux ne se confondent pas", ouverture["cumul_pct"] != milieu["cumul_pct"])

print(f"\n{ok} vérifications passées.\n")
