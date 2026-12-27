#!/usr/bin/env python3
"""Build the README section, the docs pages and the JSON feed from data/referrals.yml.

    python scripts/generate.py           # validate the data, then write every generated file
    python scripts/generate.py --check   # validate, then exit 1 if any generated file is stale

Generated outputs:
  README.md                   the blocks between the BEGIN/END GENERATED: docs, links and disclosure markers
  zensical.toml               the nav between the BEGIN/END GENERATED: nav markers
  docs/index.md, docs/<category>.md for every category
  docs/referrals.json
  docs/go/<id>/index.html     static redirect page for every active entry
  docs/go/routes.json         machine-readable redirect map for every active entry
  generated/go.geiser.cloud.caddy  Caddy redirect snippet for go.geiser.cloud

Everything else in the repo is written by hand.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "referrals.yml"
SITE_URL = "https://geiserx.github.io/referrals/"
GO_BASE_URL = "https://go.geiser.cloud/"
REPO_URL = "https://github.com/GeiserX/referrals"
SOURCE_URL = f"{REPO_URL}/blob/main/data/referrals.yml"
NAME = "GeiserX Referrals"

KINDS = ("affiliate", "project", "support")
STATUSES = ("active", "discontinued")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
ICON_RE = re.compile(r"^(lucide|material|fontawesome)-[a-z0-9-]+$")
COUPON_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,39}$")
PLACEHOLDER_RE = re.compile(r"pending|placeholder|todo|xxx|example\.(com|org)|<|>|\{|\}", re.I)
# A benefit that says the reader gets nothing is noise: leave `user_benefit` out instead.
# Only explicit no-benefit values match: "No setup fees", "No-fee first year" and "No credit card processing fees"
# are real benefits, so "no <noun>" counts as empty only when the phrase ends there or goes on with "for", "here"...
EMPTY_BENEFIT_RE = re.compile(
    r"^\s*(nothing\b|none\b|n/?a\s*$|no\s*$|no\s+(benefits?|discounts?|bonus(es)?|credits?|offers?|deals?)"
    r"\s*([.,;:!)]|$|(for|available|offered|included|here|yet|at)\b))", re.I)

CATEGORY_REQUIRED = ("id", "title", "search_title", "description", "kind", "icon", "summary", "intro")
CATEGORY_OPTIONAL = ("page_title",)
ENTRY_REQUIRED = ("id", "name", "category", "url", "best_for")
ENTRY_OPTIONAL = ("user_benefit", "coupon_code", "repos", "notes", "status")

GENERATED_NOTE = "<!-- Generated from data/referrals.yml by scripts/generate.py. Edit the data, not this file. -->"
TITLE = "Useful tools & discounts"
INDEX_SEARCH_TITLE = "Discounts, promo codes and tools for self-hosting"
INDEX_DESCRIPTION = ("Discounts, promo codes and referral links for VPS hosting, backups, homelab hardware, "
                     "crypto tax tools and DNA sequencing used with GeiserX projects.")
# The affiliate note is small print at the bottom of each page: the reader sees what helps them first.
DISCLOSURE = ("Some links on this page may be affiliate links — if you use them, the author may earn a small "
              "commission at no extra cost to you, which helps keep GeiserX projects maintained.")
SMALL_PRINT = f"<sub>{DISCLOSURE}</sub>"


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


def _codes(where: str, value) -> list[str]:
    codes = value if isinstance(value, list) else [value]
    if not codes:
        raise DataError(f"{where}: `coupon_code` must be a code or a non-empty list of codes")
    for code in codes:
        if not isinstance(code, str) or not COUPON_RE.fullmatch(code):
            raise DataError(f"{where}: `coupon_code` must be 3-40 letters, digits, - or _, got {code!r}")
        if PLACEHOLDER_RE.search(code):
            raise DataError(f"{where}: `coupon_code` looks like a placeholder, not a live code: {code!r}")
    if len(set(codes)) != len(codes):
        raise DataError(f"{where}: `coupon_code` lists a code twice")
    return codes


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
        if cid in ("index", "go"):
            raise DataError(f"{where}: `id` {cid!r} is reserved")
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
        kind = by_id[raw["category"]]["kind"]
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
        if "user_benefit" in raw:
            _text(where, "user_benefit", raw["user_benefit"])
            if EMPTY_BENEFIT_RE.match(raw["user_benefit"]):
                raise DataError(f"{where}: `user_benefit` says the reader gets nothing; leave the field out instead")
            if kind != "affiliate":
                raise DataError(f"{where}: only an affiliate entry can have a `user_benefit`")
        entry["coupon_codes"] = []
        if "coupon_code" in raw:
            if kind != "affiliate":
                raise DataError(f"{where}: only an affiliate entry can have a `coupon_code`")
            entry["coupon_codes"] = _codes(where, raw["coupon_code"])
        out.append(entry)

    shown = []
    for cat in cats:
        cat["entries"] = [e for e in out if e["category"] == cat["id"] and e["status"] == "active"]
        if cat["entries"]:
            shown.append(cat)
        elif cat["kind"] == "affiliate" and any(e["category"] == cat["id"] for e in out):
            continue  # every link withdrawn: the page goes, the URLs stay in the feed's `discontinued` list
        else:
            raise DataError(f"category {cat['id']!r} has no active entry; remove it or add one")
    return {"categories": shown, "entries": out, "kinds": {c["id"]: c["kind"] for c in cats}}


def load(path: Path = DATA) -> dict:
    with path.open(encoding="utf-8") as fh:
        return validate(yaml.safe_load(fh))


# --------------------------------------------------------------------------- rendering


def _flat(text: str) -> str:
    return " ".join(text.split())


def _sentence(text: str) -> str:
    text = _flat(text)
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."


def _repo_links(repos: list[str]) -> str:
    return ", ".join(f"[{r}](https://github.com/GeiserX/{r})" for r in repos)


def _page(cat: dict) -> str:
    return f"{cat['id']}.md"


def _link(e: dict) -> str:
    return f"[{e['name']}]({e['url']})"


def _code_text(e: dict) -> str:
    """`ZETQINFOOMAB`, or `OWNGENOME` or `SERGIO`."""
    return " or ".join(f"`{c}`" for c in e["coupon_codes"])


def _offer(e: dict) -> str:
    """The benefit in bold, then the code: **10% off paid plans** with code `G962413`. Empty when neither."""
    parts = []
    if e.get("user_benefit"):
        parts.append(f"**{_flat(e['user_benefit'])}**")
    if e["coupon_codes"]:
        parts.append(f"with code {_code_text(e)}" if parts else f"Code {_code_text(e)}")
    return " ".join(parts)


def _deals(model: dict) -> list[dict]:
    """Affiliate entries that give the reader something: a discount, a credit or a code."""
    return [e for c in model["categories"] if c["kind"] == "affiliate" for e in c["entries"]
            if e.get("user_benefit") or e["coupon_codes"]]


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _deals_table(model: dict) -> list[str]:
    rows = ["| What you get | Provider |", "|---|---|"]
    rows += [f"| {_cell(_offer(e))} | {_cell(_link(e))} |" for e in _deals(model)]
    return rows


def _support_names(model: dict) -> str:
    names = [e["name"] for c in model["categories"] if c["kind"] == "support" for e in c["entries"]]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def render_readme_block(model: dict) -> str:
    lines = ["### Discounts & credits", "", *_deals_table(model)]
    for cat in model["categories"]:
        lines += ["", f"### {cat['title']}", ""]
        if cat["kind"] == "support":
            lines += ["A star on GitHub helps other people find the projects.", ""]
        for e in cat["entries"]:
            offer = _offer(e)
            if offer:
                line = f"- {offer}: {_link(e)}. {_sentence(e['best_for'])}"
            else:
                line = f"- {_link(e)}: {_sentence(e['best_for'])}"
            if e.get("notes"):
                line += f" {_sentence(e['notes'])}"
            lines.append(line)
    return "\n".join(lines)


def render_docs_list(model: dict) -> str:
    lines = [f"- [{c['page_title']}]({SITE_URL}{c['id']}/)" for c in model["categories"]]
    lines.append(f"- [JSON feed]({SITE_URL}referrals.json)")
    return "\n".join(lines)


def _front_matter(title: str, description: str, extra: list[str] | None = None) -> list[str]:
    lines = [
        "---",
        f"title: {json.dumps(_flat(title), ensure_ascii=False)}",
        f"description: {json.dumps(_flat(description), ensure_ascii=False)}",
    ]
    if extra:
        lines.extend(extra)
    lines.append("---")
    return lines


def render_category(cat: dict) -> str:
    out = [
        *_front_matter(cat["search_title"], cat["description"]),
        "",
        f"# {cat['page_title']}",
        "",
        _sentence(cat["intro"]),
    ]
    if cat["kind"] == "support":
        out += ["", f"A star on [GitHub]({REPO_URL}) helps other people find the projects. Every referral link on "
                    "the [other pages](index.md) supports them too."]
    for e in cat["entries"]:
        out += ["", f"## {e['name']}", ""]
        offer = _offer(e)
        if offer:
            out += [f"{offer}.", ""]
        out.append(_sentence(e["best_for"]))
        if e["repos"]:
            out += ["", f"**Used with:** {_repo_links(e['repos'])}"]
        if e.get("notes"):
            out += ["", f"**Note:** {_sentence(e['notes'])}"]
        out += ["", f"[Go to {e['name']}]({e['url']}){{ .md-button }}"]
    if cat["kind"] != "support":
        out += ["", SMALL_PRINT]
    return "\n".join(out) + "\n\n" + GENERATED_NOTE + "\n"


def render_index(model: dict) -> str:
    cats = model["categories"]
    out = [
        *_front_matter(INDEX_SEARCH_TITLE, INDEX_DESCRIPTION, ["hide:", "  - navigation"]),
        "",
        f"# {TITLE}",
        "",
        '<p align="center">',
        f'  <img src="images/banner.svg" alt="{NAME}" width="100%">',
        "</p>",
        "",
        "Curated tools, discounts and promo codes from across the GeiserX projects: what each one gets you, what it "
        "is good for and which projects it goes with.",
        "",
        "## Discounts & credits",
        "",
        *_deals_table(model),
        "",
        "## Browse by category",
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
        "## Machine-readable feed",
        "",
        f"[referrals.json](referrals.json) holds every active link with its category, what it gets you and the "
        f"GeiserX repos it is used with. Other projects read it to check that the links they show are current. "
        f"The source is [data/referrals.yml]({SOURCE_URL}).",
        "",
        "## Support",
        "",
        f"[Support](support.md) lists the direct ways to back the GeiserX projects: {_support_names(model)}.",
        "",
        "## License",
        "",
        f"The data and the site are [CC0-1.0]({REPO_URL}/blob/main/LICENSE): copy them freely.",
        "",
        SMALL_PRINT,
        "",
        GENERATED_NOTE,
        "",
    ]
    return "\n".join(out)


def render_json(model: dict) -> str:
    """The feed. `referrals` holds only affiliate links, the list affiliate-audit.py reads to tell an affiliate URL
    from a plain one; `projects` and `support` hold the rest. `discontinued` lists the affiliate links taken off,
    so the audit can flag a repo that still shows one."""
    cats = model["categories"]
    kind = model["kinds"]
    groups = {"affiliate": [], "project": [], "support": []}
    discontinued = []
    for e in model["entries"]:
        if e["status"] != "active":
            if kind[e["category"]] == "affiliate":
                discontinued.append({"id": e["id"], "url": e["url"], "status": e["status"]})
            continue
        item = {
            "id": e["id"],
            "name": e["name"],
            "category": e["category"],
            "user_benefit": _flat(e["user_benefit"]) if e.get("user_benefit") else None,
            "coupon_codes": e["coupon_codes"],
            "url": e["url"],
            "best_for": _flat(e["best_for"]),
            "repos": e["repos"],
            "status": e["status"],
        }
        if e.get("notes"):
            item["notes"] = _flat(e["notes"])
        groups[kind[e["category"]]].append(item)
    doc = {
        "schema_version": 1,
        "name": NAME,
        "source": SOURCE_URL,
        "site": SITE_URL,
        "disclosure": DISCLOSURE,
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
        "referrals": groups["affiliate"],
        "projects": groups["project"],
        "support": groups["support"],
        "discontinued": discontinued,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def _active_entries(model: dict) -> list[dict]:
    return [e for e in model["entries"] if e["status"] == "active"]


def render_redirect_html(entry: dict, kind: str = "affiliate") -> str:
    url = html.escape(entry["url"], quote=True)
    name = html.escape(entry["name"], quote=True)
    body = [f'  <p>Redirecting to <a href="{url}" rel="sponsored noopener noreferrer">{name}</a>...</p>']
    if kind == "affiliate":
        body.append(f"  <p>{SMALL_PRINT}</p>")
    return "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8">',
        "  <title>Redirecting...</title>",
        '  <meta name="robots" content="noindex, nofollow">',
        f'  <link rel="canonical" href="{url}">',
        f'  <meta http-equiv="refresh" content="0; url={url}">',
        "</head>",
        "<body>",
        *body,
        "</body>",
        "</html>",
        GENERATED_NOTE,
        "",
    ])


def render_caddy_redirects(model: dict) -> str:
    lines = [
        "# Generated from data/referrals.yml by scripts/generate.py. Edit the data, not this file.",
        "# Import this snippet inside the go.geiser.cloud site block.",
        "",
    ]
    for e in _active_entries(model):
        eid, url = e["id"], e["url"]
        lines += [
            f"handle /{eid} {{",
            f"\tredir {url} 302",
            "}",
            f"handle /{eid}/ {{",
            f"\tredir {url} 302",
            "}",
        ]
    lines += [
        "handle {",
        f"\tredir {SITE_URL} 302",
        "}",
        "",
    ]
    return "\n".join(lines)


def render_routes_json(model: dict) -> str:
    kind = model["kinds"]
    routes = {}
    for e in _active_entries(model):
        eid = e["id"]
        routes[eid] = {
            "name": e["name"],
            "category": e["category"],
            "kind": kind[e["category"]],
            "url": e["url"],
            "go_url": f"{GO_BASE_URL}{eid}",
            "pages_url": f"{SITE_URL}go/{eid}/",
        }
    doc = {
        "schema_version": 1,
        "base_url": GO_BASE_URL,
        "pages_base_url": f"{SITE_URL}go/",
        "fallback": SITE_URL,
        "routes": routes,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def render_nav(model: dict) -> str:
    lines = ["nav = [", '  { "Home" = "index.md" },']
    lines += [f'  {{ "{c["page_title"]}" = "{_page(c)}" }},' for c in model["categories"]]
    lines.append("]")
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
    readme = splice(readme, "disclosure", SMALL_PRINT)
    files = {
        root / "README.md": splice(readme, "links", render_readme_block(model)),
        root / "zensical.toml": splice((root / "zensical.toml").read_text(encoding="utf-8"), "nav",
                                       render_nav(model), comment="toml"),
        root / "docs" / "index.md": render_index(model),
        root / "docs" / "referrals.json": render_json(model),
        root / "docs" / "go" / "routes.json": render_routes_json(model),
        root / "generated" / "go.geiser.cloud.caddy": render_caddy_redirects(model),
    }
    for cat in model["categories"]:
        files[root / "docs" / _page(cat)] = render_category(cat)
    for e in _active_entries(model):
        kind = model["kinds"][e["category"]]
        files[root / "docs" / "go" / e["id"] / "index.html"] = render_redirect_html(e, kind)
    return files


def _stale_redirects(files: dict[Path, str], root: Path = ROOT) -> list[Path]:
    go_dir = root / "docs" / "go"
    if not go_dir.is_dir():
        return []
    return sorted(p for p in go_dir.glob("*/index.html") if p not in files)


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
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    for extra in _stale_redirects(files, ROOT):
        stale.append(extra.relative_to(ROOT))
        if not args.check:
            extra.unlink()
            try:
                extra.parent.rmdir()
            except OSError:
                pass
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
