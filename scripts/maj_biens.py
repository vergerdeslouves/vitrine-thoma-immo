#!/usr/bin/env python3
"""Lit les annonces du site thoma-immo.fr (vente et location) et écrit biens.json
+ un QR code par bien dans media/qr/. Lancé automatiquement par GitHub Actions."""
import html, json, os, re, sys, urllib.request
from datetime import datetime, timezone

SITE = "https://www.thoma-immo.fr"
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (vitrine THOMA IMMO)"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

STATUTS = {"exclusif": "Exclusivité", "sous-offre": "Sous offre", "sous offre": "Sous offre",
           "sous compromis": "Sous compromis", "prix en baisse": "Prix en baisse", "nouveaute": "Nouveauté",
           "nouveauté": "Nouveauté", "coup de coeur": "Coup de cœur", "coup de cœur": "Coup de cœur"}
# Le plus important d'abord : un seul bandeau par bien
ORDRE = ["Sous compromis", "Sous offre", "Prix en baisse", "Nouveauté", "Exclusivité", "Coup de cœur"]

def liens(rubrique):
    """Chemins des annonces + bandeau de statut lu sur les vignettes des pages de liste."""
    vus, statuts, page = [], {}, 1
    while page <= 10:
        s = get(f"{SITE}/{rubrique}/{page}")
        motif = r'href="(/' + rubrique + r'/\d+-[^/"]+/[a-z-]+/\d+-[^"]*)"'
        for art in s.split("<article")[1:]:
            h = re.search(motif, art)
            if not h:
                continue
            noms = [STATUTS.get(t.strip().lower()) for t in re.findall(r'property-status-content">([^<]*)<', art)]
            noms = [n for n in noms if n]
            if noms and h.group(1) not in statuts:
                statuts[h.group(1)] = sorted(noms, key=ORDRE.index)[0]
        trouves = re.findall(motif, s)
        neufs = [l for l in dict.fromkeys(trouves) if l not in vus]
        if not neufs:
            break
        vus += neufs
        if f'href="/{rubrique}/{page+1}"' not in s:
            break
        page += 1
    return vus, statuts

def texte(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

def fiche(chemin, rubrique, statut=""):
    url = SITE + chemin
    s = get(url)
    ld = None
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        if "RealEstateListing" in m.group(1):
            try:
                ld = json.loads(m.group(1))
            except ValueError:
                pass
    if not ld:
        return None
    offre = ld.get("mainEntity", {}) or {}
    bien = offre.get("itemOffered", {}) or {}
    adr = bien.get("address", {}) or {}
    og_t = re.search(r'og:title" content="([^"]*)"', s)
    og_i = re.search(r'og:image" content="([^"]*)"', s)
    plat = texte(s)
    dpe = re.search(r"\bDPE\s*:?\s*([A-G])\b", plat)
    surf = (bien.get("floorSize") or {}).get("value")
    photo = og_i.group(1) if og_i else ""
    if photo.startswith("//"):
        photo = "https:" + photo
    ident = re.search(r"/(\d+)-[^/]*$", chemin).group(1)
    return {
        "id": f"{rubrique}-{ident}",
        "url": url,
        "titre": html.unescape(og_t.group(1)).strip() if og_t else ld.get("name", ""),
        "ville": adr.get("addressLocality", ""),
        "type": bien.get("@type", ""),
        "prix": int(float(offre.get("price", 0) or 0)),
        "surface": float(surf) if surf else None,
        "pieces": bien.get("numberOfRooms"),
        "chambres": bien.get("numberOfBedrooms"),
        "dpe": dpe.group(1) if dpe else "",
        "photo": photo,
        "dpe_img": f"{SITE}/admin/dpe.php?lang=fr&idann={ident}&size=Web",
        "statut": statut,
        "qr": f"media/qr/{rubrique}-{ident}.png",
    }

def telecharger(url, chemin, largeur=None):
    """Copie une image du site dans le dépôt (certains écrans TV ne chargent pas les images d'un autre site)."""
    if os.path.exists(chemin):
        return True
    try:
        from PIL import Image
        import io
        req = urllib.request.Request(url, headers=dict(UA, Referer=SITE + "/"))
        with urllib.request.urlopen(req, timeout=30) as r:
            im = Image.open(io.BytesIO(r.read()))
        if largeur and im.width > largeur:
            im = im.resize((largeur, round(im.height * largeur / im.width)))
        if chemin.endswith(".jpg"):
            im.convert("RGB").save(chemin, quality=82)
        else:
            im.save(chemin)
        return True
    except Exception as e:
        print("image", url, e, file=sys.stderr)
        return False

def copies_locales(sortie):
    """Photo et étiquette DPE de chaque bien copiées dans media/biens/ ; les copies des biens partis sont effacées."""
    dossier = os.path.join(RACINE, "media", "biens")
    os.makedirs(dossier, exist_ok=True)
    gardes = set()
    for b in sortie["vente"] + sortie["location"]:
        b["photo_origine"], b["dpe_origine"] = b["photo"], b["dpe_img"]
        for cle, src, nom, larg in (("photo", b["photo_origine"], b["id"] + ".jpg", 1000),
                                    ("dpe_img", b["dpe_origine"], b["id"] + "-dpe.png", None)):
            if src and telecharger(src, os.path.join(dossier, nom), larg):
                b[cle] = "media/biens/" + nom
                gardes.add(nom)
    for f in os.listdir(dossier):
        if f not in gardes:
            os.remove(os.path.join(dossier, f))

def photos_vendus(sortie):
    """Copie dans media/vendus/ la photo des biens marqués Vendu / Loué (le site peut l'effacer)."""
    try:
        contenu = json.load(open(os.path.join(RACINE, "contenu.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return
    tous = {b["id"]: b for b in sortie["vente"] + sortie["location"] + sortie.get("retires", [])}
    os.makedirs(os.path.join(RACINE, "media", "vendus"), exist_ok=True)
    for v in contenu.get("vendus", []):
        p = os.path.join(RACINE, "media", "vendus", v["id"] + ".jpg")
        if os.path.exists(p):
            continue
        b = tous.get(v["id"]) or {}
        src = b.get("photo_origine") or b.get("photo") or v.get("photo_origine", "")
        if not src.startswith("http"):
            if os.path.exists(os.path.join(RACINE, src)):
                import shutil
                shutil.copy(os.path.join(RACINE, src), p)
            continue
        try:
            req = urllib.request.Request(src, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                open(p, "wb").write(r.read())
        except Exception as e:
            print("photo vendu", v["id"], e, file=sys.stderr)

def main():
    sortie = {"maj": datetime.now(timezone.utc).isoformat(timespec="minutes"), "vente": [], "location": []}
    for rub in ("vente", "location"):
        chemins, statuts = liens(rub)
        for chemin in chemins:
            try:
                b = fiche(chemin, rub, statuts.get(chemin, ""))
            except Exception as e:
                print("erreur", chemin, e, file=sys.stderr)
                continue
            if b:
                sortie[rub].append(b)
    if not sortie["vente"] and not sortie["location"]:
        sys.exit("Aucun bien lu : biens.json n'est pas modifié.")
    copies_locales(sortie)
    os.makedirs(os.path.join(RACINE, "media", "qr"), exist_ok=True)
    try:
        import qrcode
        for b in sortie["vente"] + sortie["location"]:
            p = os.path.join(RACINE, b["qr"])
            if not os.path.exists(p):
                qrcode.make(b["url"], box_size=10, border=2).save(p)
    except ImportError:
        print("qrcode absent : QR non générés", file=sys.stderr)
    ancien = {}
    chemin_json = os.path.join(RACINE, "biens.json")
    if os.path.exists(chemin_json):
        ancien = json.load(open(chemin_json, encoding="utf-8"))
    # Biens qui viennent de quitter le site : gardés 45 jours pour la page d'admin (bouton Vendu / Loué)
    presents = {b["id"] for b in sortie["vente"] + sortie["location"]}
    aujourdhui = datetime.now(timezone.utc).date()
    retires = [r for r in ancien.get("retires", []) if r["id"] not in presents
               and (aujourdhui - datetime.fromisoformat(r["depuis"]).date()).days <= 45]
    deja = {r["id"] for r in retires}
    for rub in ("vente", "location"):
        for b in ancien.get(rub, []):
            if b["id"] not in presents and b["id"] not in deja:
                retires.append(dict(b, rubrique=rub, depuis=aujourdhui.isoformat()))
    sortie["retires"] = retires
    photos_vendus(sortie)
    if {k: v for k, v in ancien.items() if k != "maj"} == {k: v for k, v in sortie.items() if k != "maj"}:
        print("Pas de changement.")
        return
    json.dump(sortie, open(chemin_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(sortie['vente'])} ventes, {len(sortie['location'])} locations")

if __name__ == "__main__":
    main()
