#!/usr/bin/env python3
"""Build the README section, the docs pages and the JSON feed from data/referrals.yml.

    python scripts/generate.py           # validate the data, then write every generated file
    python scripts/generate.py --check   # validate, then exit 1 if any generated file is stale

Generated outputs:
  README.md        the blocks between the BEGIN/END GENERATED: docs and links markers
  zensical.toml    the nav between the BEGIN/END GENERATED: nav markers
  docs/index.md, docs/disclosure.md, docs/<category>.md for every category
  docs/referrals.json

Everything else in the repo is written by hand.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "referrals.yml"
SITE_URL = "https://geiserx.github.io/referrals/"
REPO_URL = "https://github.com/GeiserX/referrals"
SOURCE_URL = f"{REPO_URL}/blob/main/data/referrals.yml"
NAME = "GeiserX Referrals"

KINDS = ("affiliate", "project", "support")
STATUSES = ("active", "inactive")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
ICON_RE = re.compile(r"^(lucide|material|fontawesome)-[a-z0-9-]+$")
COUPON_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,39}$")
PLACEHOLDER_RE = re.compile(r"pending|placeholder|todo|xxx|example\.(com|org)|<|>|\{|\}", re.I)

CATEGORY_REQUIRED = ("id", "title", "kind", "icon", "summary", "intro")
CATEGORY_OPTIONAL = ("page_title",)
ENTRY_REQUIRED = ("id", "name", "category", "url", "plain_url", "user_benefit", "best_for")
ENTRY_OPTIONAL = ("repos", "notes", "status", "coupon_code")

NOTHING_EXTRA = "Nothing extra"
GENERATED_NOTE ="<!-- Generated from data/referrals.yml by scripts/generate.py. Edit the data, not this file. -->"

DISCLOSURE = (
    "**Disclosure.** The {what} links on this {where} are affiliate or referral links: if you sign up "
    "or buy through them, the maintainer earns a commission or a credit at no extra cost to you. "
    "Each one has a plain link beside it that carries no code."
)


class DataError(ValueError):
    """The data file breaks the schema. The message names the entry and the field."""


# --------------------------------------------------------------------------- validation


def _text(where: str, key: str, value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"{where}: `{key}` must be a non-empty string")
    if value != value.strip():
        raise DataError(f"{where}: `{key}` has leading or trailing whitespace")
    return value


def _https_url(where: str, key: str, value) -> str:
    _text(where, key, value)
    if any(c.isspace() for c in value):
        raise DataError(f"{where}: `{key}` contains whitespace: {value!r}")
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.netloc or "." not in parts.netloc:
        raise DataError(f"{where}: `{key}` must be an absolute https URL, got {value!r}")
    if PLACEHOLDER_RE.search(value):
        raise DataError(f"{where}: `{key}` looks like a placeholder, not a live link: {value!r}")
    return value


def _site(url: str) -> str:
    """The registrable part of a host, good enough for the sites listed here: shop.ledger.com -> ledger.com."""
    host = urlsplit(url).hostname or ""
    return ".".join(host.split(".")[-2:])


def validate(data) -> dict:
    """Check the whole file and return it with defaults filled in. Raises DataError on the first problem."""
    if not isinstance(data, dict):
        raise DataError("the data file must be a mapping with `schema_version`, `categories` and `entries`")
    unknown = set(data) - {"schema_version", "categories", "entries"}
    if unknown:
        raise DataError(f"unknown top-level keys: {sorted(unknown)}")
    if data.get("schema_version") != 1:
        raise DataError("`schema_version` must be 1")

    categories = data.get("categories")
    if not isinstance(categories, list) or not categories:
        raise DataError("`categories` must be a non-empty list")
    cats, seen = [], set()
    for i, raw in enumerate(categories):
        where = f"categories[{i}]"
        if not isinstance(raw, dict):
            raise DataError(f"{where}: must be a mapping")
        extra = set(raw) - set(CATEGORY_REQUIRED) - set(CATEGORY_OPTIONAL)
        if extra:
            raise DataError(f"{where}: unknown keys {sorted(extra)}")
        for key in CATEGORY_REQUIRED:
            _text(where, key, raw.get(key))
        cid = raw["id"]
        where = f"category {cid!r}"
        if not ID_RE.match(cid):
            raise DataError(f"{where}: `id` must be lowercase kebab-case")
        if cid in ("index", "disclosure"):
            raise DataError(f"{where}: `id` {cid!r} is reserved for a fixed page")
        if cid in seen:
            raise DataError(f"{where}: duplicate category id")
        seen.add(cid)
        if raw["kind"] not in KINDS:
            raise DataError(f"{where}: `kind` must be one of {KINDS}")
        if not ICON_RE.match(raw["icon"]):
            raise DataError(f"{where}: `icon` must look like lucide-server")
        cat = dict(raw)
        cat["page_title"] = _text(where, "page_title", raw.get("page_title", raw["title"]))
        cats.append(cat)
    kinds = [c["kind"] for c in cats]
    if kinds.count("support") != 1:
        raise DataError("exactly one category must have `kind: support` (it becomes docs/support.md)")
    support = next(c for c in cats if c["kind"] == "support")
    if support["id"] != "support":
        raise DataError("the `kind: support` category must have `id: support`")

    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise DataError("`entries` must be a non-empty list")
    by_id = {c["id"]: c for c in cats}
    out, seen = [], set()
    for i, raw in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(raw, dict):
            raise DataError(f"{where}: must be a mapping")
        if isinstance(raw.get("id"), str):
            where = f"entry {raw['id']!r}"
        extra = set(raw) - set(ENTRY_REQUIRED) - set(ENTRY_OPTIONAL)
        if extra:
            raise DataError(f"{where}: unknown keys {sorted(extra)}")
        for key in ENTRY_REQUIRED:
            _text(where, key, raw.get(key))
        if not ID_RE.match(raw["id"]):
            raise DataError(f"{where}: `id` must be lowercase kebab-case")
        if raw["id"] in seen:
            raise DataError(f"{where}: duplicate entry id")
        seen.add(raw["id"])
        if raw["category"] not in by_id:
            raise DataError(f"{where}: unknown category {raw['category']!r}")
        _https_url(where, "url", raw["url"])
        _https_url(where, "plain_url", raw["plain_url"])
        kind = by_id[raw["category"]]["kind"]
        if kind == "affiliate":
            if raw["url"] == raw["plain_url"]:
                raise DataError(f"{where}: an affiliate `url` must differ from its `plain_url`")
            if _site(raw["url"]) != _site(raw["plain_url"]):
                raise DataError(f"{where}: `url` and `plain_url` must be on the same site")
        entry = dict(raw)
        entry["status"] = raw.get("status", "active")
        if entry["status"] not in STATUSES:
            raise DataError(f"{where}: `status` must be one of {STATUSES}")
        repos = raw.get("repos", [])
        if not isinstance(repos, list) or not all(isinstance(r, str) and REPO_RE.match(r) for r in repos):
            raise DataError(f"{where}: `repos` must be a list of GeiserX repo names")
        if len(set(repos)) != len(repos):
            raise DataError(f"{where}: `repos` lists a repo twice")
        entry["repos"] = repos
        if "notes" in raw:
            _text(where, "notes", raw["notes"])
        if "coupon_code" in raw:
            code = raw["coupon_code"]
            if not isinstance(code, str) or not COUPON_RE.fullmatch(code):
                raise DataError(f"{where}: `coupon_code` must be 3-40 letters, digits, - or _, got {code!r}")
            if PLACEHOLDER_RE.search(code):
                raise DataError(f"{where}: `coupon_code` looks like a placeholder, not a live code: {code!r}")
            if kind != "affiliate":
                raise DataError(f"{where}: only an affiliate entry can have a `coupon_code`")
        out.append(entry)

    for cat in cats:
        cat["entries"] = [e for e in out if e["category"] == cat["id"] and e["status"] == "active"]
        if not cat["entries"]:
            raise DataError(f"category {cat['id']!r} has no active entry; remove it or add one")
    return {"categories": cats, "entries": out}


def load(path: Path = DATA) -> dict:
    with path.open(encoding="utf-8") as fh:
        return validate(yaml.safe_load(fh))


# --------------------------------------------------------------------------- rendering


def _display(url: str) -> str:
    """hostinger.com/vps-hosting for https://www.hostinger.com/vps-hosting?REFERRALCODE=..."""
    parts = urlsplit(url)
    host = parts.netloc[4:] if parts.netloc.startswith("www.") else parts.netloc
    return host + parts.path.rstrip("/")


def _sentence(text: str) -> str:
    text = " ".join(text.split())
    return text if text.endswith((".", "!", "?")) else text + "."


def _repo_links(repos: list[str]) -> str:
    return ", ".join(f"[{r}](https://github.com/GeiserX/{r})" for r in repos)


def _affiliate_titles(cats: list[dict]) -> str:
    titles = [c["id"].replace("-", " ") for c in cats if c["kind"] == "affiliate"]
    if len(titles) == 1:
        return titles[0]
    return ", ".join(titles[:-1]) + " and " + titles[-1]


def _page(cat: dict) -> str:
    return f"{cat['id']}.md"


def _benefit(e: dict) -> str:
    return " ".join(e["user_benefit"].split())


def _code(e: dict) -> str:
    return f"`{e['coupon_code']}`" if e.get("coupon_code") else "No code"


def _deals(model: dict) -> list[dict]:
    """Affiliate entries that give the reader something: a discount, a credit or a code."""
    return [e for c in model["categories"] if c["kind"] == "affiliate" for e in c["entries"]
            if e.get("coupon_code") or _benefit(e) != NOTHING_EXTRA]


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _deals_table(model: dict, link, plain: bool = False) -> list[str]:
    """`plain` adds a column with each provider's plain link, for a table of direct affiliate links."""
    head, rule = "| Provider | What you get | Code at checkout |", "|---|---|---|"
    if plain:
        head, rule = head + " Plain link |", rule + "---|"
    rows = [head, rule]
    for e in _deals(model):
        row = f"| {link(e)} | **{_cell(_sentence(_benefit(e)))}** | {_code(e)} |"
        rows.append(row + f" [{_display(e['plain_url'])}]({e['plain_url']}) |" if plain else row)
    return rows


def render_readme_block(model: dict) -> str:
    cats = model["categories"]
    lines = [
        f"Every link below funds the GeiserX projects. The [site]({SITE_URL}) adds what each one is good for, "
        f"the caveats, and a [JSON feed]({SITE_URL}referrals.json).",
        "",
        DISCLOSURE.format(what=_affiliate_titles(cats), where="page"),
        "",
        "### Discounts, credits and codes",
        "",
        "What each link gets you. Where there is a code, type it at checkout so the discount applies.",
        "",
        *_deals_table(model, lambda e: f"[{e['name']}]({e['url']})", plain=True),
    ]
    for cat in cats:
        lines += ["", f"### {cat['title']}", ""]
        if cat["kind"] == "support":
            lines += ["A star on GitHub helps other people find the projects.", ""]
        for e in cat["entries"]:
            # "Nothing extra" tells a README reader nothing; say what the provider is for instead.
            text = e["user_benefit"] if _benefit(e) != NOTHING_EXTRA else e["best_for"]
            text = " ".join(text.split())
            text = text[0].upper() + text[1:]
            if cat["kind"] == "affiliate":
                if _benefit(e) != NOTHING_EXTRA:
                    text = f"**{text}**"
                if e.get("coupon_code") and e["coupon_code"] not in text:
                    text += f", code `{e['coupon_code']}`"
                lines.append(f"- [{e['name']}]({e['url']}): {text} ([plain link]({e['plain_url']})).")
            elif cat["kind"] == "project":
                lines.append(f"- [{e['name']}]({e['url']}): {_sentence(text)} "
                             f"It signs you up through [referral links]({e['plain_url']}).")
            else:
                lines.append(f"- [{e['name']}]({e['url']}): {_sentence(text)}")
    return "\n".join(lines)


def render_docs_list(model: dict) -> str:
    lines = [f"- [{c['page_title']}]({SITE_URL}{c['id']}/)" for c in model["categories"]]
    lines.append(f"- [Disclosure]({SITE_URL}disclosure/): what an affiliate link is here and the rules it follows")
    lines.append(f"- [JSON feed]({SITE_URL}referrals.json)")
    return "\n".join(lines)


def render_category(cat: dict) -> str:
    out = [f"# {cat['page_title']}", "", _sentence(cat["intro"])]
    if cat["kind"] == "affiliate":
        out += ["", DISCLOSURE.format(what="provider", where="page")]
    if cat["kind"] == "support":
        out += ["", f"A star on [GitHub]({REPO_URL}) helps other people find the projects. Every affiliate link on "
                    "the [other pages](index.md) supports them too."]
    for e in cat["entries"]:
        out += ["", f"## {e['name']}", "", f"**What you get:** {_sentence(e['user_benefit'])}", ""]
        if e.get("coupon_code"):
            out += [f"**Code at checkout:** `{e['coupon_code']}`", ""]
        if cat["kind"] == "affiliate":
            out += [f"- **Good for:** {_sentence(e['best_for'])}",
                    f"- **Affiliate link:** [{_display(e['url'])}]({e['url']})",
                    f"- **Plain link, no code:** [{_display(e['plain_url'])}]({e['plain_url']})"]
        elif cat["kind"] == "project":
            out += [f"- **Good for:** {_sentence(e['best_for'])}",
                    f"- **Project:** [{_display(e['url'])}]({e['url']})",
                    f"- **Its referral links:** [{_display(e['plain_url'])}]({e['plain_url']})"]
        else:
            out += [f"- **Good for:** {_sentence(e['best_for'])}",
                    f"- **Link:** [{_display(e['url'])}]({e['url']})"]
        if e["repos"]:
            out.append(f"- **Fits:** {_repo_links(e['repos'])}")
        if e.get("notes"):
            out.append(f"- **Note:** {_sentence(e['notes'])}")
    return "\n".join(out) + "\n\n" + GENERATED_NOTE + "\n"


def render_index(model: dict) -> str:
    cats = model["categories"]
    out = [
        "---",
        "hide:",
        "  - navigation",
        "---",
        "",
        f"# {NAME}",
        "",
        '<p align="center">',
        f'  <img src="images/banner.svg" alt="{NAME}" width="100%">',
        "</p>",
        "",
        "Every affiliate, referral and sponsorship link that the GeiserX projects use, in one list. Each entry says "
        "what you get, what it is good for and which projects it fits, with a plain link beside it that carries no code.",
        "",
        DISCLOSURE.format(what=_affiliate_titles(cats), where="site") + " The [Disclosure](disclosure.md) page has "
        "the details.",
        "",
        '<div class="grid cards" markdown>',
    ]
    for cat in cats:
        n = len(cat["entries"])
        count = f"{n} link" if n == 1 else f"{n} links"
        out += [
            "",
            f"-   :{cat['icon']}: **[{cat['page_title']}]({_page(cat)})**",
            "",
            "    ---",
            "",
            f"    {_sentence(cat['summary'])} {count}.",
        ]
    out += [
        "",
        "</div>",
        "",
        "## Discounts, credits and codes",
        "",
        "What each link gets you. Where there is a code, type it at checkout so the discount applies.",
        "",
        *_deals_table(model, lambda e: f"[{e['name']}]({e['category']}.md#{e['name'].lower().replace(' ', '-').replace('.', '')})"),
        "",
        "## Machine-readable feed",
        "",
        f"[referrals.json](referrals.json) holds every active link with its plain link, category and the GeiserX "
        f"repos it fits. Other projects read it to check that the links they show are current. The source is "
        f"[data/referrals.yml]({SOURCE_URL}).",
        "",
        "## Disclosure",
        "",
        "[Disclosure](disclosure.md) explains what an affiliate link is here, who earns what, and the rules this "
        "site follows.",
        "",
        "## Support this project",
        "",
        "[Support this project](support.md) lists the direct ways to back the work: GitHub Sponsors, Patreon, "
        "Buy Me a Coffee and thanks.dev.",
        "",
        "## License",
        "",
        f"The data and the site are [CC0-1.0]({REPO_URL}/blob/main/LICENSE): copy them freely.",
        "",
        GENERATED_NOTE,
        "",
    ]
    return "\n".join(out)


def render_disclosure(model: dict) -> str:
    cats = model["categories"]
    rows = [
        f"| {e['name']} | {_cell(_sentence(_benefit(e)))} | {_code(e)} | [{_display(e['url'])}]({e['url']}) "
        f"| [{_display(e['plain_url'])}]({e['plain_url']}) |"
        for c in cats if c["kind"] == "affiliate" for e in c["entries"]
    ]
    out = [
        "# Disclosure",
        "",
        DISCLOSURE.format(what=_affiliate_titles(cats), where="site"),
        "",
        "## What an affiliate link is here",
        "",
        "An affiliate or referral link is a normal link to a shop or a service with a code in it. The code tells "
        "the provider who sent you. If you sign up or buy through it, the provider pays the maintainer a "
        "commission or gives a credit. You pay the same price, and some providers give you a discount or a "
        "credit too; each entry says what you get, and says \"Nothing extra\" when you get nothing.",
        "",
        "## Who earns what",
        "",
        "The maintainer of the GeiserX projects receives the commission or the credit. It pays for hosting, "
        "hardware and the time that goes into the projects. A commission never changes what a project does or "
        "how it works.",
        "",
        "## How the links are chosen",
        "",
        "- A provider is listed only when it fits what the GeiserX projects do, and only once its link loads.",
        "- Each entry states what you get and any caveat, such as a VPS being the wrong place for apps that need "
        "a home IP address.",
        "- Every affiliate link has a plain link beside it that carries no code. Use it if you prefer not to be "
        "referred: the service is the same.",
        "- Direct support (GitHub Sponsors, Patreon, Buy Me a Coffee, thanks.dev) is not affiliate income and "
        "has no code.",
        "",
        "## Every affiliate link and its plain link",
        "",
        "| Provider | What you get | Code at checkout | Affiliate link | Plain link, no code |",
        "|---|---|---|---|---|",
        *rows,
        "",
        "## The rules this follows",
        "",
        "- **United States:** the FTC Guides Concerning the Use of Endorsements and Testimonials in Advertising "
        "(16 CFR Part 255) ask for a clear disclosure close to the link.",
        "- **European Union:** the Unfair Commercial Practices Directive (2005/29/EC) treats hidden paid "
        "promotion as a misleading practice.",
        "- **Spain:** Ley 34/2002 (LSSI-CE), article 20, requires commercial communications to be clearly "
        "identifiable as such, and Ley 3/1991 de Competencia Desleal, article 26, bans covert advertising.",
        "",
        "That is why every page with affiliate links opens with the disclosure in normal text, right before the "
        "links, and never in small print, a footnote or a collapsed block.",
        "",
        "## Cookies",
        "",
        "Following an affiliate link lets the provider set a cookie on its own site that records the referral. "
        "The plain link carries no code.",
        "",
        "## Questions and corrections",
        "",
        f"If a link is broken, a benefit is out of date or something here is unclear, open an issue at "
        f"[GeiserX/referrals]({REPO_URL}/issues).",
        "",
        GENERATED_NOTE,
        "",
    ]
    return "\n".join(out)


def render_json(model: dict) -> str:
    cats = model["categories"]
    kind = {c["id"]: c["kind"] for c in cats}
    entries = []
    for e in model["entries"]:
        if e["status"] != "active":
            continue
        item = {
            "id": e["id"],
            "name": e["name"],
            "category": e["category"],
            "affiliate": kind[e["category"]] == "affiliate",
            "user_benefit": _benefit(e),
            "coupon_code": e.get("coupon_code"),
            "url": e["url"],
            "plain_url": e["plain_url"],
            "best_for": " ".join(e["best_for"].split()),
            "repos": e["repos"],
            "status": e["status"],
        }
        if e.get("notes"):
            item["notes"] = " ".join(e["notes"].split())
        entries.append(item)
    doc = {
        "schema_version": 1,
        "name": NAME,
        "source": SOURCE_URL,
        "site": SITE_URL,
        "disclosure": DISCLOSURE.format(what=_affiliate_titles(cats), where="feed").replace("**", ""),
        "categories": [
            {
                "id": c["id"],
                "title": c["page_title"],
                "kind": c["kind"],
                "page": f"{SITE_URL}{c['id']}/",
                "entries": [e["id"] for e in c["entries"]],
            }
            for c in cats
        ],
        "entries": entries,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def render_nav(model: dict) -> str:
    lines = ["nav = [", '  { "Home" = "index.md" },']
    lines += [f'  {{ "{c["page_title"]}" = "{_page(c)}" }},' for c in model["categories"]]
    lines += ['  { "Disclosure" = "disclosure.md" },', "]"]
    return "\n".join(lines)


def splice(text: str, name: str, body: str, comment: str = "html") -> str:
    """Replace what sits between the BEGIN/END GENERATED markers called `name`."""
    if comment == "html":
        begin, end = f"<!-- BEGIN GENERATED: {name} -->", f"<!-- END GENERATED: {name} -->"
    else:
        begin, end = f"# BEGIN GENERATED: {name}", f"# END GENERATED: {name}"
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise DataError(f"expected exactly one {begin!r} ... {end!r} pair")
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{begin}\n{body}\n{end}{tail}"


def outputs(model: dict, root: Path = ROOT) -> dict[Path, str]:
    """Every generated file and the text it should hold."""
    readme = (root / "README.md").read_text(encoding="utf-8")
    readme = splice(readme, "docs", render_docs_list(model))
    files = {
        root / "README.md": splice(readme, "links", render_readme_block(model)),
        root / "zensical.toml": splice((root / "zensical.toml").read_text(encoding="utf-8"), "nav",
                                       render_nav(model), comment="toml"),
        root / "docs" / "index.md": render_index(model),
        root / "docs" / "disclosure.md": render_disclosure(model),
        root / "docs" / "referrals.json": render_json(model),
    }
    for cat in model["categories"]:
        files[root / "docs" / _page(cat)] = render_category(cat)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a generated file is out of date")
    args = parser.parse_args(argv)
    try:
        model = load()
        files = outputs(model)
    except (DataError, yaml.YAMLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    stale = []
    for path, text in files.items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == text:
            continue
        stale.append(path.relative_to(ROOT))
        if not args.check:
            path.write_text(text, encoding="utf-8")
    if args.check:
        if stale:
            print("out of date, run `python scripts/generate.py`:", file=sys.stderr)
            for p in stale:
                print(f"  {p}", file=sys.stderr)
            return 1
        print(f"ok: {len(files)} generated files match data/referrals.yml")
        return 0
    print(f"wrote {len(stale)} of {len(files)} generated files" if stale else "nothing to do")
    return 0


if __name__ == "__main__":
    sys.exit(main())
