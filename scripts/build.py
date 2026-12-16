#!/usr/bin/env python3
"""Collecte les publications utiles aux SCI à l'IS, puis construit le site statique dans _site/.

Deux types de sources :
  - des flux RSS officiels (Sénat, Vie publique, Trésor) lus directement ;
  - des recherches Google Actualités, y compris restreintes à des sites officiels (site:impots.gouv.fr...).
Seules les sources officielles ou de la liste « presse et experts » sont gardées.
Utilise uniquement la bibliothèque standard de Python. Lancé toutes les 30 minutes par update.yml.
"""
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"
NEWS_FILE = ROOT / "data" / "news.json"
TEMPLATE = ROOT / "template.html"

def site_url():
    """Adresse publique, déduite du dépôt GitHub (owner/nom). Valeur par défaut hors GitHub."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        base = f"https://{owner.lower()}.github.io/"
        return base if name.lower() == f"{owner.lower()}.github.io" else f"{base}{name}/"
    return "https://kirai76.github.io/veille-bts-cg/"


SITE_URL = site_url()
ASSETS = ROOT / "assets"

THEMES = {
    "fisc": "Fiscalité",
    "compta": "Comptabilité",
    "assoc": "Associés",
    "cess": "Cessions",
    "budget": "Budget 2027",
    "fact": "Facturation",
}
TIERS = {"officiel": "Officiel", "presse": "Presse et experts"}

# ---------------------------------------------------------------- sources retenues
# Un site officiel : l'État, le Parlement et leurs organismes. Les noms de domaine se testent en suffixe.
OFFICIAL_DOMAINS = [
    "gouv.fr", "senat.fr", "assemblee-nationale.fr", "vie-publique.fr", "conseil-constitutionnel.fr",
    "conseil-etat.fr", "urssaf.fr", "inpi.fr", "banque-france.fr", "ccomptes.fr", "europa.eu",
]
# Presse économique, revues juridiques et fiscales, ordres professionnels, cabinets reconnus.
PRESS_DOMAINS = [
    "lesechos.fr", "lemonde.fr", "lefigaro.fr", "latribune.fr", "capital.fr", "challenges.fr",
    "franceinfo.fr", "boursorama.com", "publicsenat.fr", "lemoniteur.fr", "batiactu.com",
    "legifiscal.fr", "optionfinance.fr", "actu-juridique.fr", "labase-lextenso.fr", "village-justice.com",
    "dalloz-actualite.fr", "efl.fr", "editions-tissot.fr", "legisocial.fr", "l-expert-comptable.com",
    "lejournaldesentreprises.com", "cnoec.fr", "notaires.fr", "cnb.avocat.fr", "banquedesterritoires.fr",
    "kpmg.com", "deloitte.fr", "deloitte.com", "mayerbrown.com", "cms.law", "pwc.fr", "ey.com",
    "dwfgroup.com", "lextenso.fr", "efl.fr", "wolterskluwer.com", "lamy.fr", "lagazettedescommunes.com",
    "lesnotairesdefrance.fr", "avocat.fr", "meilleurtaux.com", "hayot-expertise.fr",
    # presse locale d'outre-mer
    "outremers360.com", "franceantilles.fr", "zinfos974.com", "clicanoo.re", "linfo.re",
    "tahiti-infos.com", "lnc.nc", "mayottehebdo.com", "rci.fm", "la1ere.franceinfo.fr",
]
# Sites dont toutes les publications concernent l'outre-mer.
DOM_HOSTS = ["outre-mer.gouv.fr", "outremers360.com", "franceantilles.fr", "zinfos974.com", "clicanoo.re",
             "linfo.re", "tahiti-infos.com", "lnc.nc", "mayottehebdo.com", "rci.fm", "la1ere.franceinfo.fr"]

# ---------------------------------------------------------------- sources interrogées
KEEP_ALL, STRICT, BROAD = "none", "strict", "broad"

DIRECT_FEEDS = [
    {"id": "senat-budget", "label": "Sénat : thème Budget", "url": "https://www.senat.fr/themes/rss/therss10.rss",
     "filter": KEEP_ALL, "theme": "budget"},
    {"id": "senat-fisc", "label": "Sénat : économie, finances, fiscalité", "url": "https://www.senat.fr/themes/rss/therss17.rss",
     "filter": BROAD, "theme": None},
    {"id": "senat-textes", "label": "Sénat : projets et propositions de loi", "url": "https://www.senat.fr/rss/textes.rss",
     "filter": STRICT, "theme": None},
    {"id": "senat-presse", "label": "Sénat : communiqués de presse", "url": "https://www.senat.fr/rss/presse.rss",
     "filter": BROAD, "theme": None},
    {"id": "vp-actus", "label": "Vie publique : actualités", "url": "https://www.vie-publique.fr/actualites-feeds.xml",
     "filter": BROAD, "theme": None},
    {"id": "vp-lois", "label": "Vie publique : lois", "url": "https://www.vie-publique.fr/lois-feeds.xml",
     "filter": BROAD, "theme": None},
    {"id": "tresor-fisc", "label": "Direction générale du Trésor : fiscalité",
     "url": "https://www.tresor.economie.gouv.fr/Flux/Atom/Articles/Tags/Reglementation-fiscale-et-taxation",
     "filter": BROAD, "theme": None},
]

# (thème, recherche Google Actualités). Les lignes « site: » cherchent directement sur les sites officiels.
GNEWS_QUERIES = [
    ("fisc", 'site:impots.gouv.fr "société civile immobilière"'),
    ("fisc", 'site:impots.gouv.fr impôt sur les sociétés'),
    ("fisc", 'site:bofip.impots.gouv.fr impôt sur les sociétés'),
    ("fisc", 'site:economie.gouv.fr impôt sur les sociétés'),
    ("fisc", 'site:entreprendre.service-public.gouv.fr société civile immobilière'),
    ("compta", 'site:anc.gouv.fr plan comptable'),
    ("fisc", '"SCI à l\'IS"'),
    ("fisc", '"SCI" "impôt sur les sociétés" fiscalité'),
    ("fisc", '"SCI à l\'IS" option IR ou IS'),
    ("compta", '"SCI à l\'IS" comptabilité amortissement'),
    ("compta", 'liasse fiscale 2065 société civile immobilière'),
    ("assoc", '"SCI" dividendes associés flat tax'),
    ("assoc", 'taxe 20 % holdings patrimoniales SCI'),
    ("assoc", 'bénéficiaires effectifs registre SCI'),
    ("cess", '"SCI à l\'IS" plus-value cession'),
    ("cess", 'cession de parts SCI prépondérance immobilière acte'),
    ("budget", 'projet de loi de finances 2027 immobilier'),
    ("budget", 'projet de loi de finances 2027 impôt sur les sociétés'),
    ("fact", 'facturation électronique SCI TVA'),
    ("fisc", '"SCI à l\'IR" revenus fonciers déficit foncier'),
    ("fisc", 'SCI impôt sur le revenu ou impôt sur les sociétés option'),
    ("fisc", '"SCI" revenus fonciers 2026 déclaration 2072'),
    ("compta", 'comptabilité SCI bilan clôture'),
    # outre-mer : le dernier élément « dom » force le classement DOM-TOM
    ("fisc", 'site:outre-mer.gouv.fr fiscalité', "dom"),
    ("fisc", 'SCI outre-mer impôt sur les sociétés', "dom"),
    ("fisc", 'TVA outre-mer DOM entreprises', "dom"),
    ("fisc", 'défiscalisation outre-mer immobilier loi de finances 2027', "dom"),
    ("fisc", 'Nouvelle-Calédonie Polynésie fiscalité sociétés immobilier', "dom"),
]

# ---------------------------------------------------------------- filtres de pertinence
STRICT_RE = re.compile(
    r"\bSCI\b|soci[ée]t[ée]s? civiles?|immobili|imp[ôo]t sur les soci[ée]t[ée]s|\bIS\b|plus-values?|dividendes?|"
    r"b[ée]n[ée]ficiaires? effectifs?|cession de parts|pr[ée]pond[ée]rance|holding|foncier|amortissement|revenus? fonciers?|\bIR\b",
    re.I,
)
BROAD_RE = re.compile(
    STRICT_RE.pattern + r"|loi de finances|\bPLF\b|\bPLFSS\b|fiscal|imp[ôo]t|\btaxe|\bTVA\b|"
    r"facturation [ée]lectronique|comptab|budget",
    re.I,
)
IMPORTANT_RE = re.compile(
    r"\bSCI\b|imp[ôo]t sur les soci[ée]t[ée]s|loi de finances|\bPLF\b|\bd[ée]cret\b|taxe|plus-values?|"
    r"cession de parts|b[ée]n[ée]ficiaires? effectifs?|facturation [ée]lectronique|r[ée]forme",
    re.I,
)
CLASSIFY = [
    ("budget", re.compile(r"loi de finances|\bPLF\b|\bPLFSS\b|budget", re.I)),
    ("fact", re.compile(r"factur", re.I)),
    ("assoc", re.compile(r"dividende|b[ée]n[ée]ficiaires? effectifs?|associ[ée]|holding|compte courant|flat tax|\bPFU\b", re.I)),
    ("cess", re.compile(r"cession|plus-value|prépondérance|pr[ée]pond[ée]rance", re.I)),
    ("compta", re.compile(r"comptab|liasse|bilan|amortiss|plan comptable|\bANC\b", re.I)),
]

SCI_RE = re.compile(
    r"\bSCI\b|soci[ée]t[ée]s? civiles?|pr[ée]pond[ée]rance immobili|holdings? patrimonial|cession de parts|"
    r"plus-values? immobili|b[ée]n[ée]ficiaires? effectifs?|immobili|foncier|\bIS\b|imp[ôo]t sur les soci[ée]t[ée]s|"
    r"dividendes?|loi de finances|\bPLF\b|taxe de 20|taxe sur les holdings",
    re.I,
)
COMPTA_RE = re.compile(
    r"comptab|plan comptable|\bPCG\b|\bANC\b|liasse|bilan|expert-comptable|amortissement|"
    r"facturation [ée]lectronique|\bFEC\b|annexe|cl[ôo]ture|normes? comptables?|commissaire aux comptes",
    re.I,
)
DOM_RE = re.compile(
    r"outre-mer|outremer|\bDOM\b|\bDROM\b|DOM-TOM|\bDOM\b|Guadeloupe|Martinique|Guyane|Antilles|Mayotte|"
    r"Saint-Martin|Saint-Barth[ée]lemy|Polyn[ée]sie|Nouvelle-Cal[ée]donie|Wallis|Saint-Pierre-et-Miquelon|"
    r"Tahiti|Noum[ée]a|LODEOM|ultramarin",
    re.I,
)
DOM_RE_CS = re.compile(r"La R[ée]union|\bR[ée]union\b(?! (?:de|du|des|d'|publique|interminist|pl[ée]ni))")

WHEN = "60d"          # fenêtre de recherche demandée à Google Actualités
KEEP_DAYS = 90        # on garde les articles pendant 90 jours
MAX_STORED = 220
MAX_SHOWN = 120
MAX_UNE = 6
DEADLINE_S = 420      # temps maximum alloué à toute la collecte
UA = "Mozilla/5.0 (compatible; veille-sci-is/2.0)"

MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
MOIS_LONG = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
             "septembre", "octobre", "novembre", "décembre"]

ATOM = "{http://www.w3.org/2005/Atom}"
DC = "{http://purl.org/dc/elements/1.1/}"


# ---------------------------------------------------------------- réseau
def gnews_url(query):
    q = urllib.parse.quote_plus(f"{query} when:{WHEN}")
    return f"https://news.google.com/rss/search?q={q}&hl=fr&gl=FR&ceid=FR:fr"


def fetch(url):
    test = os.environ.get("VEILLE_TEST_FEED")  # pour les tests : lit un fichier local
    if test:
        return Path(test).read_bytes()
    last = None
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2)
    raise last


# ---------------------------------------------------------------- lecture des flux
def host_of(url):
    h = (urllib.parse.urlparse(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def domain_match(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def tier_of(host):
    if domain_match(host, OFFICIAL_DOMAINS):
        return "officiel"
    if domain_match(host, PRESS_DOMAINS):
        return "presse"
    return None


def parse_date(text):
    if not text:
        return None
    text = text.strip()
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def clean(text):
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def read_entries(data):
    """Renvoie une liste de dicts bruts : title, link, date (datetime ou None), source_name, source_url."""
    root = ET.fromstring(data)
    out = []
    if root.tag.endswith("feed"):  # Atom
        for e in root.iter(ATOM + "entry"):
            link = ""
            for l in e.findall(ATOM + "link"):
                if l.get("rel", "alternate") == "alternate" and l.get("href"):
                    link = l.get("href")
                    break
            out.append({
                "title": clean(e.findtext(ATOM + "title")),
                "link": link.strip(),
                "date": parse_date(e.findtext(ATOM + "updated") or e.findtext(ATOM + "published")),
                "source_name": "", "source_url": "",
            })
    else:  # RSS
        for it in root.iter("item"):
            src = it.find("source")
            out.append({
                "title": clean(it.findtext("title")),
                "link": (it.findtext("link") or "").strip(),
                "date": parse_date(it.findtext("pubDate") or it.findtext(DC + "date")),
                "source_name": clean(src.text) if src is not None and src.text else "",
                "source_url": (src.get("url") or "").strip() if src is not None else "",
            })
    return out


def classify(title):
    for theme, rx in CLASSIFY:
        if rx.search(title):
            return theme
    return "fisc"


def zone_of(title, host, forced=None):
    if forced == "dom" or domain_match(host or "", DOM_HOSTS):
        return "dom"
    return "dom" if (DOM_RE.search(title) or DOM_RE_CS.search(title)) else "national"


SCI_ONLY_RE = re.compile(r"\bSCI\b|soci[ée]t[ée]s? civiles?( immobili[èe]res?)?", re.I)
IMMO_RE = re.compile(r"immobili|foncier|loyers?|bail|locati|\bIS\b|imp[ôo]t sur les soci[ée]t[ée]s|plus-values?|holding|dividendes?|amortissement", re.I)


def cat_of(it):
    """Catégorie du carrousel. sci : parle directement des SCI. compta : comptabilité en lien avec les SCI
    ou l'immobilier. immo : sujets proches (immobilier, IS), utilisés en complément."""
    t = it["title"]
    sci = bool(SCI_ONLY_RE.search(t))
    compta = bool(COMPTA_RE.search(t))
    if compta and (sci or IMMO_RE.search(t)):
        return "compta"
    if sci:
        return "sci"
    if IMMO_RE.search(t) or compta:
        return "immo"
    return "autre"


def enrich(it):
    it["zone"] = it.get("zone") if it.get("zone") == "dom" else zone_of(it["title"], it.get("host"))
    return it


def norm(title):
    t = title.lower()
    for a, b in (("é", "e"), ("è", "e"), ("ê", "e"), ("à", "a"), ("ç", "c"), ("ô", "o"), ("î", "i")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "", t)


def build_items(entries, theme, flt, now_ts, google, zone=None):
    """Transforme les entrées brutes en articles gardés. Renvoie (articles, nombre écarté)."""
    items, dropped = [], 0
    for e in entries:
        title, link = e["title"], e["link"]
        if not title or not link.startswith(("http://", "https://")):
            continue
        name = e["source_name"]
        if google:
            if name and title.endswith(" - " + name):
                title = title[: -len(name) - 3].strip()
            elif not name and " - " in title:
                title, name = [p.strip() for p in title.rsplit(" - ", 1)]
            host = host_of(e["source_url"]) if e["source_url"] else ""
            site = e["source_url"] if e["source_url"].startswith("http") else ""
        else:
            host = host_of(link)
            site = f"https://{host}/" if host else ""
        if not host:
            dropped += 1
            continue
        tier = tier_of(host)
        if tier is None:
            dropped += 1
            continue
        if flt == STRICT and not STRICT_RE.search(title):
            continue
        if flt == BROAD and not BROAD_RE.search(title):
            continue
        ts = int(e["date"].timestamp()) if e["date"] else now_ts
        items.append({
            "title": title,
            "link": link,
            "host": host,
            "site": site,
            "source": name or host,
            "tier": tier,
            "ts": ts,
            "theme": theme or classify(title),
            "zone": zone_of(title, host, zone),
        })
    return items, dropped


# ---------------------------------------------------------------- collecte
def load_previous():
    try:
        d = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
        items = d.get("items") if isinstance(d, dict) else None
        return [i for i in items if isinstance(i, dict) and "tier" in i] if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def collect():
    prev = [enrich(i) for i in load_previous()]
    now = datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    started = time.monotonic()

    jobs = [("direct", f) for f in DIRECT_FEEDS] + [("gnews", q) for q in GNEWS_QUERIES]
    new_items, status, total_dropped = [], [], 0
    for kind, job in jobs:
        zone = None
        if kind == "direct":
            label, url, theme, flt, google = job["label"], job["url"], job["theme"], job["filter"], False
            how = "Flux officiel"
        else:
            theme, query = job[0], job[1]
            zone = job[2] if len(job) > 2 else None
            label = query.replace("site:", "").strip()
            url, flt, google = gnews_url(query), KEEP_ALL, True
            how = "Google Actualités"
        if time.monotonic() - started > DEADLINE_S:
            status.append({"label": label, "how": how, "ok": False, "error": "temps dépassé"})
            continue
        try:
            items, dropped = build_items(read_entries(fetch(url)), theme, flt, now_ts, google, zone)
            status.append({"label": label, "how": how, "ok": True, "kept": len(items), "dropped": dropped})
            new_items.extend(items)
            total_dropped += dropped
        except Exception as e:  # noqa: BLE001
            status.append({"label": label, "how": how, "ok": False, "error": str(e)[:100]})
            print(f"[avertissement] source en échec ({label}) : {e}", file=sys.stderr)
        if not os.environ.get("VEILLE_TEST_FEED"):
            time.sleep(1)
    ok = sum(1 for s in status if s["ok"])
    print(f"{ok}/{len(status)} sources ont répondu, {len(new_items)} articles gardés, {total_dropped} écartés (source non retenue).")

    # On garde d'abord les articles déjà connus, puis on ajoute les nouveaux.
    limit = now_ts - KEEP_DAYS * 86400
    seen_keys, seen_links, merged = set(), set(), []
    for it in prev + new_items:
        k = norm(it["title"])
        if not k or k in seen_keys or it["link"] in seen_links or it["ts"] < limit or it["ts"] > now_ts + 86400:
            continue
        seen_keys.add(k)
        seen_links.add(it["link"])
        merged.append(it)
    merged.sort(key=lambda x: -x["ts"])
    merged = merged[:MAX_STORED]

    if merged != prev:
        NEWS_FILE.write_text(json.dumps({"items": merged}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("data/news.json mis à jour.")
    else:
        print("Aucun nouvel article.")
    return merged, status, total_dropped


# ---------------------------------------------------------------- rendu
def esc(s):
    return html.escape(s, quote=True)


def fr_date(dt):
    return f"{dt.day} {MOIS[dt.month - 1]} {dt.year}"


def badge(tier):
    cls = "off" if tier == "officiel" else "press"
    return f'<span class="badge {cls}">{esc(TIERS[tier])}</span>'


def zone_tag(it):
    return ' · <span class="zone">Outre-mer</span>' if it.get("zone") == "dom" else ""


def render_news(items):
    items = items[:MAX_SHOWN]
    if not items:
        return ('<div class="empty">Aucune publication récente n\'a pu être récupérée pour le moment. '
                'Les sources sont interrogées toutes les 30 minutes.</div>')
    out = []
    for it in items:
        d = datetime.fromtimestamp(it["ts"], timezone.utc)
        site = (f'<a href="{esc(it["site"])}" target="_blank" rel="noopener noreferrer">{esc(it["host"])}</a>'
                if it.get("site") else esc(it["host"]))
        out.append(
            f'<article class="entry news" data-t="{esc(it["theme"])}" data-tier="{esc(it["tier"])}" '
            f'data-zone="{esc(it["zone"])}" data-cat="{cat_of(it)}" data-ts="{it["ts"]}">'
            f'<div class="e-date"><b>{fr_date(d)}</b></div>'
            f'<div class="e-body"><div class="theme">{esc(THEMES.get(it["theme"], ""))}{zone_tag(it)}</div>'
            f'<h3><a href="{esc(it["link"])}" target="_blank" rel="noopener noreferrer">{esc(it["title"])}</a></h3>'
            f'<div class="src">{badge(it["tier"])} Source : {site}</div></div></article>'
        )
    return "\n".join(out)


def render_une(items):
    """Le carrousel est construit dans le navigateur à partir de la liste ; ici, seulement un message sans JavaScript."""
    return ""


def render_status(status):
    rows = []
    for s in status:
        if s["ok"]:
            res = f'<span class="ok">fonctionne</span> · {s["kept"]} gardés'
        else:
            res = f'<span class="ko">en échec</span> · {esc(s.get("error", ""))}'
        rows.append(f'<tr><td>{esc(s["label"])}</td><td>{esc(s["how"])}</td><td>{res}</td></tr>')
    return "\n".join(rows)


def build(items, status, dropped):
    try:
        from zoneinfo import ZoneInfo
        local = datetime.now(ZoneInfo("Europe/Paris"))
    except Exception:  # noqa: BLE001
        local = datetime.now(timezone.utc)
    updated_long = f"{local.day} {MOIS_LONG[local.month - 1]} {local.year}"
    updated_hour = local.strftime("%H h %M")

    ok = sum(1 for s in status if s["ok"])
    n_off = sum(1 for i in items if i["tier"] == "officiel")
    collect_line = f"{ok} sources sur {len(status)} ont répondu à cette mise à jour."
    if dropped:
        collect_line += f" {dropped} articles de sites non retenus ont été écartés."
    if ok == 0:
        collect_line += " La collecte a échoué cette fois : les publications affichées datent de la dernière réussite."

    stats = (
        f'<div><dt>Publications suivies</dt><dd>{len(items)}</dd></div>'
        f'<div><dt>Dont sources officielles</dt><dd>{n_off}</dd></div>'
        f'<div><dt>Dernière vérification</dt><dd>{esc(updated_hour)}</dd></div>'
    )

    page = TEMPLATE.read_text(encoding="utf-8")
    repl = {
        "<!--UNE-->": render_une(items),
        "<!--NEWS-->": render_news(items),
        "<!--STATUS-->": render_status(status),
        "<!--STATS-->": stats,
        "{{UPDATED_LONG}}": updated_long,
        "{{UPDATED_HOUR}}": updated_hour,
        "{{COLLECT_LINE}}": esc(collect_line),
        "{{SITE_URL}}": SITE_URL,
    }
    for k, v in repl.items():
        page = page.replace(k, v)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "data").mkdir(parents=True)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    (OUT / "data" / "status.json").write_text(
        json.dumps({"built": local.isoformat(timespec="seconds"), "sources": status}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8")
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{SITE_URL}</loc><lastmod>{local.date().isoformat()}</lastmod><changefreq>hourly</changefreq></url>\n"
        "</urlset>\n",
        encoding="utf-8",
    )
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    if ASSETS.is_dir():
        for f in ASSETS.iterdir():
            if f.is_file():
                shutil.copy(f, OUT / f.name)
    print(f"Site construit dans {OUT}")


if __name__ == "__main__":
    build(*collect())
