# Contributing

This repo is a data set. Most changes are one entry in `data/referrals.yml`.

## Report a problem

Open an issue when a link is broken, a benefit is out of date, or a caveat is missing. Say which entry and what
you saw. A link that answers 403 to `curl` may still work: several shops sit behind a bot check, so open it in a
browser first.

## Change the data

1. Edit `data/referrals.yml`. The comment at the top shows the shape of an entry. What `plain_url` holds depends
   on the category's `kind`:
   - `affiliate`: the same site as `url`, with no referral code. The generator refuses another site.
   - `project` (CashPilot): `url` is the project's repository and `plain_url` is the page that lists the referral
     links it uses.
   - `support`: the same link as `url`, since a sponsorship link carries no code.
2. Regenerate and test:

   ```bash
   pip install -r scripts/requirements.txt
   python scripts/generate.py
   python -m pytest -q tests
   ```

3. Commit the data and the generated files together, and open a pull request. CI runs
   `python scripts/generate.py --check` and fails when they differ.

Never edit a generated file by hand: the README blocks between the `GENERATED` markers, the `nav` in
`zensical.toml`, the pages under `docs/` and `docs/referrals.json`.

## Rules

- Only links that belong to the GeiserX projects go here. A pull request that adds someone else's referral
  code is closed.
- No placeholder codes, secrets or account ids.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org).
