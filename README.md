<p align="center">
  <img src="docs/images/banner.svg" alt="GeiserX Referrals" width="100%">
</p>

<h1 align="center">GeiserX Referrals</h1>

<p align="center">
  <a href="https://github.com/GeiserX/referrals/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/GeiserX/referrals/ci.yml?style=flat-square&label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/GeiserX/referrals?style=flat-square" alt="License"></a>
</p>

GeiserX Referrals is the data set behind every affiliate, referral and sponsorship link in the GeiserX projects. One
YAML file feeds this README, a documentation site and a JSON feed, and every affiliate link sits beside a plain link
with no code.

## Features

- One file, `data/referrals.yml`, holds every active link; nothing else is edited by hand.
- Each entry states what the reader gets, what it is good for, and any caveat.
- Every affiliate link has a plain link to the same site with no referral code.
- A generator writes this README section, the site pages and the feed, and its `--check` mode fails CI on drift.
- The generator refuses duplicate ids, non-https URLs, placeholder codes and missing fields.
- A JSON feed at `referrals.json` lets other repos check that the links they show are current.
- The disclosure sits in normal text right before the links, as the FTC, EU and Spanish rules ask.

## Quick start

```bash
# Read the feed
curl -s https://geiserx.github.io/referrals/referrals.json | jq -r '.entries[] | "\(.name): \(.url)"'

# Add or change a link: edit data/referrals.yml, then regenerate
pip install -r scripts/requirements.txt
python scripts/generate.py
```

A new provider is one entry of about eight lines; the comment at the top of `data/referrals.yml` shows its shape.
`python scripts/generate.py --check` is what CI runs.

## Documentation

The site is at https://geiserx.github.io/referrals/.

<!-- BEGIN GENERATED: docs -->
- [Cloud, VPS, PaaS and GPU hosting](https://geiserx.github.io/referrals/hosting/)
- [Cloud storage and encrypted backups](https://geiserx.github.io/referrals/storage/)
- [Smart home and homelab hardware](https://geiserx.github.io/referrals/hardware/)
- [Media and seedboxes](https://geiserx.github.io/referrals/media/)
- [Finance, crypto tax and hardware wallets](https://geiserx.github.io/referrals/finance/)
- [Genomics and DNA sequencing](https://geiserx.github.io/referrals/genomics/)
- [Earn with CashPilot](https://geiserx.github.io/referrals/cashpilot/)
- [Support this project](https://geiserx.github.io/referrals/support/)
- [Disclosure](https://geiserx.github.io/referrals/disclosure/): what an affiliate link is here and the rules it follows
- [JSON feed](https://geiserx.github.io/referrals/referrals.json)
<!-- END GENERATED: docs -->

## Support this project

<!-- BEGIN GENERATED: links -->
Every link below funds the GeiserX projects. The [site](https://geiserx.github.io/referrals/) adds what each one is good for, the caveats, and a [JSON feed](https://geiserx.github.io/referrals/referrals.json).

**Disclosure.** The hosting, storage, hardware, media, finance and genomics links on this page are affiliate or referral links: if you sign up or buy through them, the maintainer earns a commission or a credit at no extra cost to you. Each one has a plain link beside it that carries no code.

### Discounts, credits and codes

What each link gets you. Where there is a code, type it at checkout so the discount applies.

| Provider | What you get | Code at checkout | Plain link |
|---|---|---|---|
| [Hostinger VPS](https://www.hostinger.com/vps-hosting?REFERRALCODE=ZETQINFOOMAB) | **20% off your first plan.** | `ZETQINFOOMAB` | [hostinger.com/vps-hosting](https://www.hostinger.com/vps-hosting) |
| [Railway](https://railway.com?referralCode=QfZlHJ) | **$20 of starter credit.** | No code | [railway.com](https://railway.com) |
| [Seeed Studio](https://www.seeedstudio.com/?ref=z9chjIn) | **Seeed's current promotions for referred buyers.** | `z9chjIn` | [seeedstudio.com](https://www.seeedstudio.com) |
| [CoinTracking](https://cointracking.info?ref=G962413) | **10% off paid plans.** | `G962413` | [cointracking.info](https://cointracking.info) |
| [Dante Labs](https://dantelabs.com?via=owngenome) | **10% off 30x whole-genome sequencing kits with code OWNGENOME or SERGIO.** | `OWNGENOME` | [dantelabs.com](https://dantelabs.com) |

### Cloud, VPS, PaaS and GPU hosting

- [Hostinger VPS](https://www.hostinger.com/vps-hosting?REFERRALCODE=ZETQINFOOMAB): **20% off your first plan**, code `ZETQINFOOMAB` ([plain link](https://www.hostinger.com/vps-hosting)).
- [Railway](https://railway.com?referralCode=QfZlHJ): **$20 of starter credit** ([plain link](https://railway.com)).
- [Vast.ai](https://cloud.vast.ai/?ref_id=452772): Renting GPUs by the hour for transcription, encoding and AI workloads ([plain link](https://vast.ai)).

### Cloud storage and encrypted backups

- [pCloud](https://partner.pcloud.com/r/159820): WebDAV backup target for Duplicacy and off-site storage for Telegram-Archive, Wayback-Archive and Paperless ([plain link](https://www.pcloud.com)).

### Smart home and homelab hardware

- [Seeed Studio](https://www.seeedstudio.com/?ref=z9chjIn): **Seeed's current promotions for referred buyers**, code `z9chjIn` ([plain link](https://www.seeedstudio.com)).
- [FreshMiners](https://freshminers.com/?ref=35): Network devices and homelab hardware shipped from the EU ([plain link](https://freshminers.com)).

### Media and seedboxes

- [RapidSeedbox](https://members.rapidseedbox.com/aff.php?aff=2342): Managed seedboxes with Jellyfin/Plex and high-speed transfers, for remote media automation ([plain link](https://www.rapidseedbox.com)).

### Finance, crypto tax and hardware wallets

- [Koinly](https://koinly.io/?via=FFF185D5): Crypto tax reports and portfolio tracking across exchanges and wallets ([plain link](https://koinly.io)).
- [CoinTracking](https://cointracking.info?ref=G962413): **10% off paid plans**, code `G962413` ([plain link](https://cointracking.info)).
- [Ledger](https://shop.ledger.com/?r=338845272f7e): A hardware wallet that keeps crypto keys off an online computer ([plain link](https://shop.ledger.com)).
- [BitBox](https://bitbox.swiss/?ref=zqjjajhn): An open-source hardware wallet made in Switzerland ([plain link](https://bitbox.swiss)).

### Genomics and DNA sequencing

- [Dante Labs](https://dantelabs.com?via=owngenome): **10% off 30x whole-genome sequencing kits with code OWNGENOME or SERGIO** ([plain link](https://dantelabs.com)).

### Earn with CashPilot

- [CashPilot](https://github.com/GeiserX/CashPilot): A dashboard for every earning app, server and payout in one place. It signs you up through [referral links](https://cashpilot.club/referrals/).

### Direct support

A star on GitHub helps other people find the projects.

- [GitHub Sponsors](https://github.com/sponsors/geiserx): A monthly or one-time sponsorship, with GitHub's own receipts.
- [Patreon](https://www.patreon.com/geiser): A monthly membership.
- [Buy Me a Coffee](https://www.buymeacoffee.com/geiser): A one-time tip, no account needed.
- [thanks.dev](https://thanks.dev/u/gh/geiserx): Funding shared out across the open-source projects your code depends on.
<!-- END GENERATED: links -->

## License

[CC0-1.0](LICENSE)
