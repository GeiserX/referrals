"""Tests for scripts/generate.py. Each validation rule has a case that must fail, so a rule that
stops working turns the suite red instead of passing quietly."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate  # noqa: E402

RAW = yaml.safe_load((ROOT / "data" / "referrals.yml").read_text(encoding="utf-8"))


def raw():
    return copy.deepcopy(RAW)


def entry(data, eid):
    return next(e for e in data["entries"] if e["id"] == eid)


# --------------------------------------------------------------------------- the real data


def test_real_data_validates():
    model = generate.validate(raw())
    assert len(model["entries"]) >= 10
    assert {c["id"] for c in model["categories"]} >= {
        "hosting", "storage", "hardware", "media", "finance", "genomics", "cashpilot", "support"}


def test_generated_files_are_current():
    assert generate.main(["--check"]) == 0


def feed_entries(feed):
    return feed["referrals"] + feed["projects"] + feed["support"]


def test_no_placeholder_or_http_anywhere_in_feed():
    feed = json.loads((ROOT / "docs" / "referrals.json").read_text(encoding="utf-8"))
    for e in feed_entries(feed) + feed["discontinued"]:
        assert e["url"].startswith("https://"), e
        assert "pending" not in e["url"].lower(), e


def test_feed_entries_carry_only_the_referral_link():
    feed = json.loads((ROOT / "docs" / "referrals.json").read_text(encoding="utf-8"))
    assert feed["referrals"]
    for e in feed_entries(feed):
        assert [k for k in e if k.endswith("url")] == ["url"], e


def test_current_entries_and_fits():
    model = generate.validate(raw())
    by_id = {e["id"]: e for e in model["entries"]}
    assert {"webdock", "monovm"} <= set(by_id)
    assert by_id["webdock"]["url"] == "https://webdock.io/?via=d447af"
    assert by_id["monovm"]["url"] == "https://dashboard.monovm.com/order?aff=2954&p=vps-hosting"
    assert by_id["hostinger-vps"]["user_benefit"] == "Up to 20% off your first 12+ month plan (new customers)"
    assert by_id["railway"]["user_benefit"] == "$20 credit when you upgrade to a paid plan"
    assert by_id["dante-labs"]["coupon_codes"] == ["OWNGENOME", "SERGIO"]
    # A datacenter VPS is the wrong place for CashPilot's bandwidth apps.
    assert "CashPilot" not in by_id["hostinger-vps"]["repos"]
    assert "CashPilot" not in by_id["vast-ai"]["repos"]
    assert {e["name"] for e in model["entries"] if e["category"] == "support"} == {
        "GitHub Sponsors", "Buy Me a Coffee", "thanks.dev"}


def test_every_active_entry_is_kept():
    model = generate.validate(raw())
    active = {e["id"] for c in model["categories"] for e in c["entries"]}
    assert active == {
        "hostinger-vps", "railway", "webdock", "cloudways", "monovm", "racknerd", "vast-ai", "vultr", "pcloud", "rapidseedbox", "seeed-studio",
        "freshminers", "bitaxe-de", "amazon-es", "unraid", "deeper-network", "gl-inet", "cointracking", "coinledger", "koinly", "bitbox", "ledger", "safepal", "keystone", "dante-labs", "familytreedna", "adguard-vpn",
        "adguard", "adguard-dns", "better-stack", "packetstream", "raycast", "cashpilot", "github-sponsors", "buy-me-a-coffee",
        "thanks-dev"}
    by_id = {e["id"]: e for e in model["entries"]}
    assert by_id["railway"]["url"].endswith("referralCode=QfZlHJ")
    assert by_id["coinledger"]["coupon_codes"] == ["CRYPTOTAX10"]
    assert by_id["raycast"]["user_benefit"] == "10% off Raycast Pro"
    assert by_id["vultr"]["url"] == "https://www.vultr.com/?ref=9941353-9J"
    assert by_id["keystone"]["url"] == "https://keyst.one/?rfsn=9448743.9f89a3"
    assert by_id["deeper-network"]["coupon_codes"] == ["SERGIO"]
    assert by_id["gl-inet"]["url"] == "https://www.awin1.com/cread.php?awinmid=80509&awinaffid=3201466"


# --------------------------------------------------------------------------- validation must go red


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d["entries"].append(copy.deepcopy(d["entries"][0])), "duplicate entry id"),
        (lambda d: entry(d, "railway").update(url="http://railway.com?referralCode=QfZlHJ"), "https URL"),
        (lambda d: entry(d, "railway").update(url="https://railway.com?referralCode=PENDING_RAILWAY"), "placeholder"),
        (lambda d: entry(d, "railway").update(url="railway.com"), "https URL"),
        (lambda d: entry(d, "railway").update(url="https://railway.com/?a= b"), "whitespace"),
        (lambda d: entry(d, "railway").update(user_benefit=""), "non-empty"),
        (lambda d: entry(d, "railway").update(user_benefit="Nothing more"), "leave the field out"),
        (lambda d: entry(d, "railway").update(user_benefit="None"), "leave the field out"),
        (lambda d: entry(d, "railway").update(user_benefit="No discount"), "leave the field out"),
        (lambda d: entry(d, "railway").update(user_benefit="No"), "leave the field out"),
        (lambda d: entry(d, "railway").update(user_benefit="No discounts for readers"), "leave the field out"),
        (lambda d: entry(d, "railway").update(user_benefit="No credit."), "leave the field out"),
        (lambda d: entry(d, "github-sponsors").update(user_benefit="A badge"), "only an affiliate"),
        (lambda d: entry(d, "railway").pop("best_for"), "non-empty"),
        (lambda d: entry(d, "railway").update(category="nope"), "unknown category"),
        (lambda d: entry(d, "railway").update(status="maybe"), "status"),
        (lambda d: entry(d, "railway").update(colour="red"), "unknown keys"),
        (lambda d: entry(d, "railway").update(id="Railway_1"), "kebab-case"),
        (lambda d: entry(d, "railway").update(mirror_url="https://railway.com"), "unknown keys"),
        (lambda d: entry(d, "railway").update(repos="LynxPrompt"), "repos"),
        (lambda d: entry(d, "railway").update(repos=["LynxPrompt", "LynxPrompt"]), "twice"),
        (lambda d: entry(d, "railway").update(coupon_code="has space"), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code="AB"), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code=123456), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code=[]), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code=["SAVE10", "SAVE10"]), "twice"),
        (lambda d: entry(d, "railway").update(coupon_code=["SAVE10", "has space"]), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code="TODO123"), "placeholder"),
        (lambda d: entry(d, "buy-me-a-coffee").update(coupon_code="SAVE10"), "only an affiliate"),
        (lambda d: d["categories"].append(copy.deepcopy(d["categories"][0])), "duplicate category id"),
        (lambda d: d["categories"][0].update(kind="shop"), "kind"),
        (lambda d: d["categories"][0].update(id="index"), "reserved"),
        (lambda d: d["categories"][0].update(id="go"), "reserved"),
        (lambda d: d["categories"][0].update(icon="server"), "icon"),
        (lambda d: d.update(schema_version=2), "schema_version"),
        (lambda d: d.update(extra=1), "unknown top-level"),
        (lambda d: d.update(entries=[]), "non-empty list"),
        (lambda d: [e.update(status="discontinued") for e in d["entries"] if e["category"] == "support"], "no active entry"),
    ],
)
def test_validation_rejects(mutate, message):
    data = raw()
    mutate(data)
    with pytest.raises(generate.DataError, match=message):
        generate.validate(data)


def test_affiliate_category_with_every_link_withdrawn_leaves_the_site_and_lists_its_urls():
    data = raw()
    for item in data["entries"]:
        if item["category"] == "genomics":
            item["status"] = "discontinued"
    model = generate.validate(data)
    assert "genomics" not in {c["id"] for c in model["categories"]}
    assert "genomics.md" not in generate.render_nav(model)
    assert "dantelabs.com" not in generate.render_index(model) + generate.render_readme_block(model)
    feed = json.loads(generate.render_json(model))
    assert "genomics" not in {c["id"] for c in feed["categories"]}
    assert [e["id"] for e in feed["discontinued"]] == ["dante-labs", "familytreedna"]


def test_feed_keeps_only_affiliate_links_in_referrals():
    feed = json.loads(generate.render_json(generate.validate(raw())))
    ids = {e["id"] for e in feed["referrals"]}
    assert "hostinger-vps" in ids and "koinly" in ids
    assert "github-sponsors" not in ids and "cashpilot" not in ids
    assert {e["id"] for e in feed["support"]} == {"github-sponsors", "buy-me-a-coffee", "thanks-dev"}
    assert [e["id"] for e in feed["projects"]] == ["cashpilot"]
    assert feed["discontinued"] == []


def test_discontinued_entry_leaves_every_page_and_is_listed_in_the_feed():
    data = raw()
    entry(data, "koinly")["status"] = "discontinued"
    model = generate.validate(data)
    assert "koinly.io" not in generate.render_category(next(c for c in model["categories"] if c["id"] == "finance"))
    assert "koinly.io" not in generate.render_readme_block(model)
    assert "koinly.io" not in generate.render_index(model)
    feed = json.loads(generate.render_json(model))
    assert "koinly" not in {e["id"] for e in feed_entries(feed)}
    assert feed["discontinued"] == [{"id": "koinly", "url": "https://koinly.io/?via=FFF185D5", "status": "discontinued"}]


# --------------------------------------------------------------------------- rendering


def _last_content_line(text: str) -> str:
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("<!-- ")]
    return lines[-1]


def test_disclosure_is_small_print_after_every_link():
    model = generate.validate(raw())
    note = generate.SMALL_PRINT
    for cat in model["categories"]:
        page = generate.render_category(cat)
        if cat["kind"] == "support":
            # Support holds no affiliate links, so it carries no affiliate note.
            assert generate.DISCLOSURE not in page
            continue
        assert page.count(generate.DISCLOSURE) == 1, cat["id"]
        assert _last_content_line(page) == note, cat["id"]
        assert page.index(note) > max(page.index(e["url"]) for e in cat["entries"]), cat["id"]
    index = generate.render_index(model)
    assert index.count(generate.DISCLOSURE) == 1
    assert _last_content_line(index) == note
    readme = generate.outputs(model)[ROOT / "README.md"]
    assert readme.count(generate.DISCLOSURE) == 1
    assert _last_content_line(readme) == note
    assert readme.index(note) > readme.index("## License")
    # The README tools block opens with the offers, not the note.
    assert generate.DISCLOSURE not in generate.render_readme_block(model)


def test_pages_lead_with_what_helps_the_reader():
    model = generate.validate(raw())
    index = generate.render_index(model)
    h2 = [l for l in index.splitlines() if l.startswith("## ")]
    assert h2[:2] == ["## Discounts & credits", "## Browse by category"]
    assert index.index("## Discounts & credits") < index.index('<div class="grid cards"')
    assert index.splitlines()[index.splitlines().index("---", 1) + 2] == f"# {generate.TITLE}"
    readme = generate.outputs(model)[ROOT / "README.md"]
    readme_h2 = [l for l in readme.splitlines() if l.startswith("## ")]
    assert readme_h2[0] == f"## {generate.TITLE}"
    above_tools = readme[:readme.index(f"## {generate.TITLE}")].lower()
    assert "<sub>" not in above_tools and "affiliate" not in above_tools and "referral link" not in above_tools
    assert generate.render_readme_block(model).startswith("### Discounts & credits\n")


def test_support_is_named_support_everywhere():
    model = generate.validate(raw())
    support = next(c for c in model["categories"] if c["kind"] == "support")
    assert support["page_title"] == "Support"
    support_lines = generate.render_category(support).splitlines()
    assert support_lines[support_lines.index("---", 1) + 2] == "# Support"
    assert '{ "Support" = "support.md" }' in generate.render_nav(model)
    assert "### Support\n" in generate.render_readme_block(model)
    assert "**[Support](support.md)**" in generate.render_index(model)
    for path, text in generate.outputs(model).items():
        low = text.lower()
        for phrase in ("support this project", "direct support", "using them supports"):
            assert phrase not in low, (path.name, phrase)


def test_every_page_is_linked_from_index_and_in_nav():
    model = generate.validate(raw())
    index = generate.render_index(model)
    nav = generate.render_nav(model)
    pages = [f"{c['id']}.md" for c in model["categories"]] + ["referrals.json"]
    for page in pages:
        assert f"({page})" in index, page
    for page in pages[:-1]:
        assert f'"{page}"' in nav, page


def test_pages_have_one_h1_first():
    model = generate.validate(raw())
    pages = [generate.render_category(c) for c in model["categories"]] + [generate.render_index(model)]
    for page in pages:
        lines = page.splitlines()
        headings = [line for line in lines if line.startswith("# ")]
        assert len(headings) == 1
        assert lines[0] == "---"
        assert lines[lines.index("---", 1) + 2].startswith("# ")


def test_output_is_deterministic():
    a = generate.outputs(generate.validate(raw()))
    b = generate.outputs(generate.validate(raw()))
    assert a == b


def test_no_banned_words_in_outputs():
    banned = ["seamless", "robust", "leverage", "elevate", "empower", "effortless", "cutting-edge",
              "blazing", "supercharge", "comprehensive", "dive in"]
    for path, text in generate.outputs(generate.validate(raw())).items():
        low = text.lower()
        for word in banned:
            assert word not in low, (path.name, word)


def test_check_mode_fails_on_a_stale_file(tmp_path, monkeypatch):
    for name in ("README.md", "zensical.toml"):
        shutil.copy(ROOT / name, tmp_path / name)
    shutil.copytree(ROOT / "docs", tmp_path / "docs")
    shutil.copytree(ROOT / "generated", tmp_path / "generated")
    (tmp_path / "data").mkdir()
    shutil.copy(ROOT / "data" / "referrals.yml", tmp_path / "data" / "referrals.yml")
    monkeypatch.setattr(generate, "ROOT", tmp_path)
    monkeypatch.setattr(generate, "DATA", tmp_path / "data" / "referrals.yml")
    monkeypatch.setattr(generate, "load", lambda path=tmp_path / "data" / "referrals.yml": generate.validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))))
    real_outputs = generate.outputs
    monkeypatch.setattr(generate, "outputs", lambda model: real_outputs(model, tmp_path))
    assert generate.main(["--check"]) == 0
    hosting = tmp_path / "docs" / "hosting.md"
    hosting.write_text(hosting.read_text(encoding="utf-8") + "hand edit\n", encoding="utf-8")
    assert generate.main(["--check"]) == 1
    assert generate.main([]) == 0
    assert generate.main(["--check"]) == 0
    # An orphaned redirect page is caught by --check and removed on regenerate.
    orphan = tmp_path / "docs" / "go" / "old-provider" / "index.html"
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_text("stale", encoding="utf-8")
    assert generate.main(["--check"]) == 1
    assert generate.main([]) == 0
    assert not orphan.exists()
    assert generate.main(["--check"]) == 0


def test_splice_needs_exactly_one_marker_pair():
    with pytest.raises(generate.DataError):
        generate.splice("no markers here", "links", "x")
    text = "a\n<!-- BEGIN GENERATED: links -->\nold\n<!-- END GENERATED: links -->\nb"
    assert generate.splice(text, "links", "new") == "a\n<!-- BEGIN GENERATED: links -->\nnew\n<!-- END GENERATED: links -->\nb"


# --------------------------------------------------------------------------- offers come first


def test_coupon_codes_reach_every_output():
    model = generate.validate(raw())
    coupons = {e["id"]: e["coupon_codes"] for e in model["entries"] if e["coupon_codes"]}
    assert coupons["hostinger-vps"] == ["ZETQINFOOMAB"]
    assert coupons["cointracking"] == ["G962413"]
    feed = json.loads(generate.render_json(model))
    by_id = {e["id"]: e for e in feed_entries(feed)}
    readme, index = generate.render_readme_block(model), generate.render_index(model)
    for eid, codes in coupons.items():
        assert by_id[eid]["coupon_codes"] == codes
        page = generate.render_category(next(c for c in model["categories"] if c["id"] == by_id[eid]["category"]))
        for code in codes:
            assert f"`{code}`" in readme and f"`{code}`" in index and f"`{code}`" in page
    assert by_id["koinly"]["coupon_codes"] == []
    assert by_id["koinly"]["user_benefit"] is None
    keys = list(by_id["dante-labs"])
    assert keys.index("user_benefit") < keys.index("coupon_codes") < keys.index("url")


def test_offer_comes_before_the_link_on_each_page():
    model = generate.validate(raw())
    for cat in model["categories"]:
        page = generate.render_category(cat)
        for e in cat["entries"]:
            section = page[page.index(f"## {e['name']}"):]
            if e.get("user_benefit"):
                assert section.index(f"**{e['user_benefit']}**") < section.index(e["url"])
            for code in e["coupon_codes"]:
                assert section.index(f"`{code}`") < section.index(e["url"])
            # the link sits on a clean call to action named after the provider
            assert f"[Go to {e['name']}]({e['url']})" in section


def test_entry_without_benefit_shows_what_it_is_good_for():
    model = generate.validate(raw())
    block = generate.render_readme_block(model)
    assert "- [Vast.ai](https://cloud.vast.ai/?ref_id=452772): On-demand GPUs by the hour" in block
    hosting = generate.render_category(next(c for c in model["categories"] if c["id"] == "hosting"))
    vast = hosting[hosting.index("## Vast.ai"):]
    assert vast.split("\n")[2].startswith("On-demand GPUs by the hour")


def test_used_with_only_when_there_are_repos():
    model = generate.validate(raw())
    hosting = generate.render_category(next(c for c in model["categories"] if c["id"] == "hosting"))
    monovm = hosting[hosting.index("## MonoVM"):hosting.index("## Vast.ai")]
    assert "Used with" not in monovm
    hostinger = hosting[hosting.index("## Hostinger VPS"):hosting.index("## Railway")]
    assert "**Used with:** [Archive-TG](https://github.com/GeiserX/Archive-TG)" in hostinger


@pytest.mark.parametrize("benefit", [
    "No setup fees for referred customers", "No-fee first year", "No credit card processing fees for referred customers"])
def test_fee_waiver_is_a_real_benefit(benefit):
    data = raw()
    entry(data, "railway")["user_benefit"] = benefit
    model = generate.validate(data)
    assert next(e for c in model["categories"] for e in c["entries"] if e["id"] == "railway")["user_benefit"] == benefit


def test_readme_puts_the_offer_before_the_link():
    model = generate.validate(raw())
    block = generate.render_readme_block(model)
    for e in generate._deals(model):
        for line in [l for l in block.splitlines() if f"]({e['url']})" in l]:
            assert line.index(f"`{e['coupon_codes'][0]}`" if e["coupon_codes"] else f"**{e['user_benefit']}**") \
                < line.index(e["url"])


def test_deals_table_lists_only_real_offers():
    model = generate.validate(raw())
    block = generate.render_readme_block(model)
    deals = block[block.index("### Discounts & credits"):block.index("### Cloud, VPS")]
    for name in ("Hostinger VPS", "Railway", "CoinTracking", "Dante Labs"):
        assert f"[{name}](" in deals
    for name in ("Koinly", "Vast.ai", "pCloud", "Webdock", "MonoVM"):
        assert name not in deals
    index = generate.render_index(model)
    # the home page table links each provider straight to its referral link
    assert "| [Dante Labs](https://dantelabs.com?via=owngenome) |" in index


def test_coupon_code_with_a_trailing_newline_is_refused():
    data = raw()
    entry(data, "railway")["coupon_code"] = "SAVE10\n"
    with pytest.raises(generate.DataError, match="coupon_code"):
        generate.validate(data)


# --------------------------------------------------------------------------- nothing self-defeating ships

# Built from fragments so this file does not contain the words it bans.
BANNED = [
    "plain" + "_url", "plain " + "link", "nothing " + "extra", "fits" + ":", "no " + "code",
    "non-" + "affiliate", "without " + "referral", "prefer not to be " + "referred",
    "patr" + "eon", "public" + "idad", "advert" + "isement", "advert" + "ising", "disclos" + "ure.md",
]
# CC0's legal text uses one of the banned words and cannot be edited.
NOT_SCANNED = {"LICENSE"}


def _tracked_text_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    for rel in out.decode().split("\0"):
        path = ROOT / rel
        if not rel or rel in NOT_SCANNED or not path.is_file():
            continue
        try:
            yield rel, path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


def test_banned_phrases_appear_in_no_generated_output():
    for path, text in generate.outputs(generate.validate(raw())).items():
        low = text.lower()
        for phrase in BANNED:
            assert phrase not in low, (path.name, phrase)


def test_banned_phrases_appear_in_no_tracked_file():
    files = dict(_tracked_text_files())
    assert "data/referrals.yml" in files and "README.md" in files
    for rel, text in files.items():
        low = text.lower()
        for phrase in BANNED:
            assert phrase not in low, (rel, phrase)


def test_banned_phrase_check_can_go_red():
    data = raw()
    entry(data, "railway")["best_for"] = "Use the pl" + "ain link if you like"
    page = generate.render_category(next(c for c in generate.validate(data)["categories"] if c["id"] == "hosting"))
    assert any(phrase in page.lower() for phrase in BANNED)


def test_deals_table_escapes_a_pipe_in_the_provider_name():
    data = raw()
    entry(data, "railway")["name"] = "Hosting | VPS"
    rows = generate._deals_table(generate.validate(data))
    row = next(r for r in rows if "railway.com" in r)
    assert "Hosting \\| VPS" in row
    assert row.replace("\\|", "").count("|") == 3


# --------------------------------------------------------------------------- redirect layer & telemetry


def test_redirect_pages_routes_and_caddy_cover_every_active_entry():
    model = generate.validate(raw())
    active = [e for e in model["entries"] if e["status"] == "active"]
    files = generate.outputs(model)
    routes_doc = json.loads(files[ROOT / "docs" / "go" / "routes.json"])
    caddy = files[ROOT / "generated" / "go.geiser.cloud.caddy"]

    assert routes_doc["base_url"] == "https://go.geiser.cloud/"
    assert routes_doc["pages_base_url"] == "https://geiserx.github.io/referrals/go/"
    assert routes_doc["fallback"] == "https://geiserx.github.io/referrals/"
    assert set(routes_doc["routes"]) == {e["id"] for e in active}

    for e in active:
        eid, url = e["id"], e["url"]
        html_path = ROOT / "docs" / "go" / eid / "index.html"
        assert html_path in files, eid
        page = files[html_path]
        assert "<title>Redirecting...</title>" in page
        assert '<meta name="robots" content="noindex, nofollow">' in page
        assert 'rel="sponsored noopener noreferrer"' in page
        assert "<script" not in page.lower()
        if model["kinds"][e["category"]] == "affiliate":
            assert generate.SMALL_PRINT in page, eid
            assert page.index(generate.SMALL_PRINT) > page.index(f'href="{url.replace("&", "&amp;")}"'), eid
        else:
            assert generate.DISCLOSURE not in page, eid
        assert f"handle /{eid} {{\n\tredir {url} 302\n}}" in caddy
        assert f"handle /{eid}/ {{\n\tredir {url} 302\n}}" in caddy
        assert routes_doc["routes"][eid]["url"] == url
        assert routes_doc["routes"][eid]["go_url"] == f"https://go.geiser.cloud/{eid}"
        assert routes_doc["routes"][eid]["pages_url"] == f"https://geiserx.github.io/referrals/go/{eid}/"

    assert f"handle {{\n\tredir {generate.SITE_URL} 302\n}}" in caddy


def test_redirect_html_escapes_ampersands():
    model = generate.validate(raw())
    monovm = next(e for e in model["entries"] if e["id"] == "monovm")
    page = generate.render_redirect_html(monovm)
    escaped = "https://dashboard.monovm.com/order?aff=2954&amp;p=vps-hosting"
    assert f'<link rel="canonical" href="{escaped}">' in page
    assert f'<meta http-equiv="refresh" content="0; url={escaped}">' in page
    assert f'<a href="{escaped}" rel="sponsored noopener noreferrer">MonoVM</a>' in page


def test_discontinued_entry_leaves_redirect_outputs():
    data = raw()
    entry(data, "koinly")["status"] = "discontinued"
    model = generate.validate(data)
    files = generate.outputs(model)
    assert (ROOT / "docs" / "go" / "koinly" / "index.html") not in files
    assert "koinly" not in json.loads(files[ROOT / "docs" / "go" / "routes.json"])["routes"]
    assert "handle /koinly " not in files[ROOT / "generated" / "go.geiser.cloud.caddy"]


def test_umami_and_outbound_telemetry_are_wired():
    override = (ROOT / "overrides" / "main.html").read_text(encoding="utf-8")
    assert "https://umami.geiser.cloud/script.js" in override
    assert 'data-website-id="a8721a86-d29b-42ca-b38e-fb0d7c158dc6"' in override
    assert 'data-domains="geiserx.github.io"' in override
    assert 'data-exclude-search="true"' in override
    assert 'data-exclude-hash="true"' in override

    toml_text = (ROOT / "zensical.toml").read_text(encoding="utf-8")
    assert 'custom_dir = "overrides"' in toml_text
    assert 'extra_javascript = ["javascripts/outbound-telemetry.js"]' in toml_text

    js = (ROOT / "docs" / "javascripts" / "outbound-telemetry.js").read_text(encoding="utf-8")
    assert len(js.splitlines()) < 30
    assert 'umami?.track("outbound-ref"' in js
