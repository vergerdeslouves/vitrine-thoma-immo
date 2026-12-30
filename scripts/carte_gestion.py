#!/usr/bin/env python3
"""Fabrique le fond de la carte des logements en gestion (media/carte-gestion.jpg)
et la position des punaises (carte-gestion.json), à partir de gestion.json.
Tout est calculé une fois ici : la TV n'a plus besoin de Leaflet ni de tuiles en direct.
Lancé par GitHub Actions quand gestion.json change."""
import time, io, json, math, os, sys, urllib.parse, urllib.request
from PIL import Image

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 888, 517            # taille de la zone carte dans la carte « gestion »
ECHELLE = 2                # image 2x pour rester nette
UA = {"User-Agent": "vitrine-thoma-immo/1.0 (affichage vitrine agence, GitHub Actions)"}
TUILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"   # © OpenStreetMap, usage ponctuel

def get(url):
    # 4 essais : les serveurs publics répondent parfois lentement
    for essai in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception:
            if essai == 3: raise
            time.sleep(5 * (essai + 1))

def hasard(n):
    x = math.sin(n * 9301 + 49297) * 233280
    return x - math.floor(x)

def merc(lat, lon, z):
    """Coordonnées en pixels du monde (tuiles 256 px) au zoom z."""
    n = 256 * 2 ** z
    x = (lon + 180) / 360 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y

def centre(nom):
    q = urllib.parse.urlencode({"nom": nom, "codeDepartement": "68", "fields": "centre", "boost": "population", "limit": 1})
    j = json.loads(get("https://geo.api.gouv.fr/communes?" + q))
    if j and j[0].get("centre"):
        lon, lat = j[0]["centre"]["coordinates"]
        return lat, lon
    return None

def main():
    g = json.load(open(os.path.join(RACINE, "gestion.json"), encoding="utf-8"))
    pts, k = [], 0
    for c in g["communes"]:
        p = centre(c["nom"])
        if not p:
            print("commune introuvable :", c["nom"], file=sys.stderr)
            continue
        for _ in range(c.get("nb", 0)):
            k += 1
            a, d = hasard(k) * 2 * math.pi, 0.25 + 0.75 * hasard(k + 500)
            pts.append((p[0] + math.sin(a) * d * 0.011, p[1] + math.cos(a) * d * 0.016))
    if not pts:
        sys.exit("Aucune commune géolocalisée.")
    marge = 40
    # zoom le plus fort qui fait tenir toutes les punaises
    for z in range(13, 7, -1):
        xs, ys = zip(*(merc(la, lo, z) for la, lo in pts))
        if max(xs) - min(xs) <= W - 2 * marge and max(ys) - min(ys) <= H - 2 * marge - 30:
            break
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2 + 12   # un peu de place en haut pour la tête des punaises
    x0, y0 = cx - W / 2, cy - H / 2
    # tuiles du zoom z+1 = image 2x nette
    T, X0, Y0 = 256, x0 * ECHELLE, y0 * ECHELLE
    img = Image.new("RGB", (W * ECHELLE, H * ECHELLE), (238, 240, 236))
    for tx in range(int(X0 // T), int((X0 + W * ECHELLE) // T) + 1):
        for ty in range(int(Y0 // T), int((Y0 + H * ECHELLE) // T) + 1):
            t = Image.open(io.BytesIO(get(TUILES.format(z=z + 1, x=tx, y=ty)))).convert("RGB")
            img.paste(t, (int(tx * T - X0), int(ty * T - Y0)))
    # enregistrée en taille réelle (888×517) : moins de mémoire pour le navigateur de la TV
    img.resize((W, H), Image.LANCZOS).save(os.path.join(RACINE, "media", "carte-gestion.jpg"), quality=85)
    sortie = {"source": g.get("source", ""), "zoom": z, "largeur": W, "hauteur": H,
              "punaises": [[round((merc(la, lo, z)[0] - x0) / W * 100, 2), round((merc(la, lo, z)[1] - y0) / H * 100, 2)] for la, lo in pts]}
    json.dump(sortie, open(os.path.join(RACINE, "carte-gestion.json"), "w", encoding="utf-8"))
    print(f"Carte faite : zoom {z}, {len(pts)} punaises")

if __name__ == "__main__":
    main()
