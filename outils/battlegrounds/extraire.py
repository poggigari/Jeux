#!/usr/bin/env python3
"""Fabrique public/battlegrounds/cartes.json a partir des donnees du jeu.

Source : paquet « hearthstone-data » (HearthSim) publie sur PyPI, qui contient
les definitions de cartes extraites du client Hearthstone.
Usage : python3 -I extraire.py [CardDefs.xml]   (sans argument : telecharge)
"""
import io, json, os, re, sys, urllib.request, zipfile
import xml.etree.ElementTree as ET

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "..", "..", "public", "battlegrounds", "cartes.json")
COMPOS = os.path.join(ICI, "..", "..", "public", "battlegrounds", "compos.json")

TYPES = {"BEAST": "Bête", "DEMON": "Démon", "DRAGON": "Dragon", "ELEMENTALS": "Élémentaire",
         "MECH": "Méca", "MURLOC": "Murloc", "NAGA": "Naga", "PIRATE": "Pirate",
         "QUILLBOAR": "Huran", "UNDEAD": "Mort-vivant", "ABERRATION": "Aberration"}
MOTS = {"BATTLECRY": "Cri de guerre", "DEATHRATTLE": "Râle d’agonie", "TAUNT": "Provocation",
        "DIVINE_SHIELD": "Bouclier divin", "REBORN": "Réincarnation", "WINDFURY": "Furie des vents",
        "VENOMOUS": "Venimosité", "MAGNETIC": "Magnétisme", "END_OF_TURN_TRIGGER": "Fin de tour",
        "START_OF_COMBAT": "Début du combat", "AVENGE": "Vengeance", "BACON_RALLY": "Ralliement",
        "BACON_MISSION": "Mission", "INTERACTABLE_OBJECT": "Activation", "KEYWORD_RESILIENT": "Résilience"}
TOUS = 26            # CARDRACE « tous les types »
EN_JEU_CHRONO = "4408"  # present sur les cartes chronodistordues actives ce patch


def telecharger():
    with urllib.request.urlopen("https://pypi.org/pypi/hearthstone-data/json", timeout=60) as r:
        infos = json.load(r)
    url = next(f["url"] for f in infos["urls"] if f["url"].endswith(".whl"))
    date = infos["urls"][0]["upload_time"][:10]
    with urllib.request.urlopen(url, timeout=300) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    return z.open("hearthstone_data/CardDefs.xml"), date


def texte(brut, t):
    if not brut:
        return ""
    # « variante1@variante2 » : la premiere est celle affichee par defaut
    m = re.search(r"(?<=[.)>!])\s*@\s*(?=\S)", brut)
    if m:
        brut = brut[:m.start()]
    val = lambda i: t.get("TAG_SCRIPT_DATA_NUM_%d" % (int(i) + 1), 0)
    brut = re.sub(r"(Activation[_ ]?\()\{(\d)\}",
                  lambda m: m.group(1) + str(t.get("INTERACTABLE_OBJECT_COST", 0)), brut)  # sans etiquette de cout : gratuit
    brut = re.sub(r"\{(\d)\}", lambda m: str(val(m.group(1))), brut)
    brut = brut.replace("@", str(t.get("TAG_SCRIPT_DATA_NUM_1", 0)))
    brut = brut.replace("[x]", "").replace("[b]", "")

    def pluriel(m):
        avant = re.findall(r"\d+", brut[:m.start()])
        n = int(avant[-1]) if avant else 1
        return m.group(1) if n < 2 else m.group(2)
    brut = re.sub(r"\|4\(([^,]*),([^)]*)\)", pluriel, brut)
    brut = re.sub(r"[_\s\u00a0]+", " ", brut)
    # seules les balises <b> sont gardees, sans imbrication
    brut = re.sub(r"</?(?!b>)[a-z][^>]*>", "", brut)
    brut = re.sub(r"(?:<b>)+", "<b>", brut)
    brut = re.sub(r"(?:</b>)+", "</b>", brut)
    # equilibre les balises
    sortie, ouvert = [], False
    for m in re.split(r"(</?b>)", brut):
        if m == "<b>":
            if ouvert:
                continue
            ouvert = True
        elif m == "</b>":
            if not ouvert:
                continue
            ouvert = False
        sortie.append(m)
    return ("".join(sortie) + ("</b>" if ouvert else "")).strip()


def carte(e):
    t, loc = {}, {}
    for x in e:
        if x.tag != "Tag":
            continue
        nom = x.get("name") or ""
        cle = x.get("enumID") if (not nom or nom.isdigit()) else nom
        if x.get("type") == "LocString":
            loc[cle] = (x.findtext("frFR"), x.findtext("enUS"))
        elif (x.get("value") or "").lstrip("-").isdigit():
            t[cle] = int(x.get("value"))
    return t, loc


def main():
    if len(sys.argv) > 1:
        flux, date = open(sys.argv[1], "rb"), (sys.argv[2] if len(sys.argv) > 2 else "")
    else:
        flux, date = telecharger()
    build, cartes, heros = "", [], []
    for ev, e in ET.iterparse(flux, events=("start", "end")):
        if ev == "start":
            if e.tag == "CardDefs":
                build = e.get("build") or ""
            continue
        if e.tag != "Entity":
            continue
        t, loc = carte(e)
        cid = e.get("CardID")
        nom = loc.get("CARDNAME", ("", ""))
        e.clear()
        if t.get("BACON_HERO_CAN_BE_DRAFTED"):
            heros.append({"id": cid, "n": (nom[0] or nom[1]).replace("\u00a0", " "), "en": nom[1]})
            continue
        chrono = t.get("BACON_TIMEWARPED") and t.get(EN_JEU_CHRONO) and "BACON_TRIPLED_BASE_MINION_ID" not in t
        if chrono:
            genre = "c"
        elif t.get("IS_BACON_POOL_MINION"):
            genre = "m"
        elif t.get("IS_BACON_POOL_SPELL"):
            genre = "s"
        else:
            continue
        types = sorted(TYPES[k[13:]] for k in t if k.startswith("BACON_SUBSET_") and k[13:] in TYPES)
        c = {"id": cid, "g": genre, "n": (nom[0] or nom[1]).replace("\u00a0", " "), "en": nom[1],
             "niv": t.get("TECH_LEVEL", 0), "x": texte((loc.get("CARDTEXT") or ("", ""))[0], t)}
        if t.get("CARDTYPE") == 4:
            c["a"], c["v"] = t.get("ATK", 0), t.get("HEALTH", 0)
        if genre != "m":
            c["cout"] = t.get("COST", 0)
        if types:
            c["t"] = types
        if t.get("CARDRACE") == TOUS:
            c["tous"] = 1
        if t.get("IS_BACON_DUOS_EXCLUSIVE"):
            c["duo"] = 1
        mots = [v for k, v in MOTS.items() if t.get(k)]
        if mots:
            c["k"] = mots
        cartes.append(c)
    # garde-fou : un format inattendu ne doit pas ecraser de bonnes donnees
    nb = {g: sum(c["g"] == g for c in cartes) for g in "msc"}
    if nb["m"] < 150 or nb["s"] < 30 or len(heros) < 50:
        sys.exit("Donnees incompletes, fichier non remplace : %s, heros %d" % (nb, len(heros)))
    cartes.sort(key=lambda c: (c["g"], c["niv"], c["n"]))
    heros.sort(key=lambda h: h["n"])
    with open(SORTIE, "w", encoding="utf-8") as f:
        json.dump({"build": build, "date": date, "cartes": cartes, "heros": heros}, f,
                  ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print("build", build, date, nb, "heros", len(heros))
    if os.path.exists(COMPOS):
        ids = {c["id"] for c in cartes} | {h["id"] for h in heros}
        for k in json.load(open(COMPOS, encoding="utf-8"))["compos"]:
            abs_ = [i for g in ("coeur", "soutien", "chrono", "recherche") for i in k[g] if i not in ids]
            if abs_:
                print("  hors rotation dans", k["id"], ":", abs_)


main()
