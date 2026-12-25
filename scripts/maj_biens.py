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

def liens(rubrique):
    vus, page = [], 1
    while page <= 10:
        s = get(f"{SITE}/{rubrique}/{page}")
        trouves = re.findall(r'href="(/' + rubrique + r'/\d+-[^/"]+/[a-z-]+/\d+-[^"]*)"', s)
        neufs = [l for l in dict.fromkeys(trouves) if l not in vus]
        if not neufs:
            break
        vus += neufs
        if f'href="/{rubrique}/{page+1}"' not in s:
            break
        page += 1
    return vus

def texte(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

def fiche(chemin, rubrique):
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
    statut = ""
    for mot in ("Sous compromis", "Sous offre", "Vendu", "Loué"):
        if re.search(r'class="[^"]*(badge|flag|bandeau|etiquette|sticker)[^"]*"[^>]*>\s*' + mot, s, re.I):
            statut = mot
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

def main():
    sortie = {"maj": datetime.now(timezone.utc).isoformat(timespec="minutes"), "vente": [], "location": []}
    for rub in ("vente", "location"):
        for chemin in liens(rub):
            try:
                b = fiche(chemin, rub)
            except Exception as e:
                print("erreur", chemin, e, file=sys.stderr)
                continue
            if b:
                sortie[rub].append(b)
    if not sortie["vente"] and not sortie["location"]:
        sys.exit("Aucun bien lu : biens.json n'est pas modifié.")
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
    if {k: v for k, v in ancien.items() if k != "maj"} == {k: v for k, v in sortie.items() if k != "maj"}:
        print("Pas de changement.")
        return
    json.dump(sortie, open(chemin_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(sortie['vente'])} ventes, {len(sortie['location'])} locations")

if __name__ == "__main__":
    main()
