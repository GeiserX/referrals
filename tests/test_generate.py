"""Tests for scripts/generate.py. Each validation rule has a case that must fail, so a rule that
stops working turns the suite red instead of passing quietly."""
from __future__ import annotations

import copy
import json
import shutil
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


def test_no_placeholder_or_http_anywhere_in_feed():
    feed = json.loads((ROOT / "docs" / "referrals.json").read_text(encoding="utf-8"))
    for e in feed["entries"]:
        for key in ("url", "plain_url"):
            assert e[key].startswith("https://"), e
            assert "pending" not in e[key].lower(), e


def test_every_affiliate_entry_has_a_distinct_plain_link():
    feed = json.loads((ROOT / "docs" / "referrals.json").read_text(encoding="utf-8"))
    affiliates = [e for e in feed["entries"] if e["affiliate"]]
    assert affiliates
    for e in affiliates:
        assert e["url"] != e["plain_url"]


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
        (lambda d: entry(d, "railway").pop("best_for"), "non-empty"),
        (lambda d: entry(d, "railway").update(category="nope"), "unknown category"),
        (lambda d: entry(d, "railway").update(status="maybe"), "status"),
        (lambda d: entry(d, "railway").update(colour="red"), "unknown keys"),
        (lambda d: entry(d, "railway").update(id="Railway_1"), "kebab-case"),
        (lambda d: entry(d, "railway").update(plain_url=entry(d, "railway")["url"]), "must differ"),
        (lambda d: entry(d, "railway").update(plain_url="https://render.com"), "same site"),
        (lambda d: entry(d, "railway").update(repos="LynxPrompt"), "repos"),
        (lambda d: entry(d, "railway").update(repos=["LynxPrompt", "LynxPrompt"]), "twice"),
        (lambda d: entry(d, "railway").update(coupon_code="has space"), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code="AB"), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code=123456), "coupon_code"),
        (lambda d: entry(d, "railway").update(coupon_code="TODO123"), "placeholder"),
        (lambda d: entry(d, "patreon").update(coupon_code="SAVE10"), "only an affiliate"),
        (lambda d: d["categories"].append(copy.deepcopy(d["categories"][0])), "duplicate category id"),
        (lambda d: d["categories"][0].update(kind="shop"), "kind"),
        (lambda d: d["categories"][0].update(id="index"), "reserved"),
        (lambda d: d["categories"][0].update(icon="server"), "icon"),
        (lambda d: d.update(schema_version=2), "schema_version"),
        (lambda d: d.update(extra=1), "unknown top-level"),
        (lambda d: d.update(entries=[]), "non-empty list"),
        (lambda d: [e.update(status="inactive") for e in d["entries"] if e["category"] == "finance"], "no active entry"),
    ],
)
def test_validation_rejects(mutate, message):
    data = raw()
    mutate(data)
    with pytest.raises(generate.DataError, match=message):
        generate.validate(data)


def test_inactive_entry_disappears_from_every_output():
    data = raw()
    entry(data, "koinly")["status"] = "inactive"
    model = generate.validate(data)
    assert "koinly.io" not in generate.render_category(next(c for c in model["categories"] if c["id"] == "finance"))
    assert "koinly" not in generate.render_json(model)
    assert "koinly.io" not in generate.render_readme_block(model)


# --------------------------------------------------------------------------- rendering


def test_disclosure_comes_before_the_first_affiliate_link():
    model = generate.validate(raw())
    for cat in model["categories"]:
        page = generate.render_category(cat)
        if cat["kind"] != "affiliate":
            continue
        first_link = min(page.index(e["url"]) for e in cat["entries"])
        assert 0 < page.index("**Disclosure.**") < first_link, cat["id"]
    block = generate.render_readme_block(model)
    assert block.index("**Disclosure.**") < block.index("https://www.hostinger.com")
    assert "<sub>" not in block and "<details>" not in block


def test_every_page_is_linked_from_index_and_in_nav():
    model = generate.validate(raw())
    index = generate.render_index(model)
    nav = generate.render_nav(model)
    pages = [f"{c['id']}.md" for c in model["categories"]] + ["disclosure.md", "referrals.json"]
    for page in pages:
        assert f"({page})" in index, page
    for page in pages[:-1]:
        assert f'"{page}"' in nav, page


def test_pages_have_one_h1_first():
    model = generate.validate(raw())
    pages = [generate.render_category(c) for c in model["categories"]] + [generate.render_disclosure(model)]
    for page in pages:
        headings = [line for line in page.splitlines() if line.startswith("# ")]
        assert len(headings) == 1
        assert page.startswith("# ")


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


def test_splice_needs_exactly_one_marker_pair():
    with pytest.raises(generate.DataError):
        generate.splice("no markers here", "links", "x")
    text = "a\n<!-- BEGIN GENERATED: links -->\nold\n<!-- END GENERATED: links -->\nb"
    assert generate.splice(text, "links", "new") == "a\n<!-- BEGIN GENERATED: links -->\nnew\n<!-- END GENERATED: links -->\nb"


# --------------------------------------------------------------------------- coupons and benefits come first


def test_coupon_codes_reach_every_output():
    model = generate.validate(raw())
    coupons = {e["id"]: e["coupon_code"] for e in model["entries"] if e.get("coupon_code")}
    assert coupons["dante-labs"] == "OWNGENOME"
    assert coupons["hostinger-vps"] == "ZETQINFOOMAB"
    feed = json.loads(generate.render_json(model))
    by_id = {e["id"]: e for e in feed["entries"]}
    for eid, code in coupons.items():
        assert by_id[eid]["coupon_code"] == code
        assert f"`{code}`" in generate.render_readme_block(model)
        assert f"`{code}`" in generate.render_index(model)
        assert f"`{code}`" in generate.render_disclosure(model)
    assert by_id["koinly"]["coupon_code"] is None
    # The benefit and the code come before the links in every feed entry.
    keys = list(by_id["dante-labs"])
    assert keys.index("user_benefit") < keys.index("coupon_code") < keys.index("url")


def test_benefit_and_code_come_before_the_links_on_each_page():
    model = generate.validate(raw())
    for cat in model["categories"]:
        if cat["kind"] != "affiliate":
            continue
        page = generate.render_category(cat)
        for e in cat["entries"]:
            section = page[page.index(f"## {e['name']}"):]
            assert section.index("**What you get:**") < section.index(e["url"])
            if e.get("coupon_code"):
                assert section.index(f"**Code at checkout:** `{e['coupon_code']}`") < section.index(e["url"])


def test_deals_table_skips_nothing_extra_and_sits_before_the_category_lists():
    model = generate.validate(raw())
    block = generate.render_readme_block(model)
    deals = block[block.index("### Discounts, credits and codes"):block.index("### Cloud, VPS")]
    assert "Dante Labs" in deals and "Hostinger" in deals
    assert "Koinly" not in deals and "Vast.ai" not in deals and "pCloud" not in deals
    # each direct affiliate link in the README table has its plain link beside it
    assert "| Plain link |" in deals and "[dantelabs.com](https://dantelabs.com)" in deals


def test_deals_skip_nothing_extra_written_across_lines():
    data = raw()
    entry(data, "vast-ai")["user_benefit"] = "Nothing\nextra"
    ids = {e["id"] for e in generate._deals(generate.validate(data))}
    assert "vast-ai" not in ids


def test_coupon_code_with_a_trailing_newline_is_refused():
    data = raw()
    entry(data, "railway")["coupon_code"] = "SAVE10\n"
    with pytest.raises(generate.DataError, match="coupon_code"):
        generate.validate(data)
