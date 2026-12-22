# Callumpy's Home Assistant apps

Apps (formerly add-ons) for Home Assistant, kept current automatically.

[![Add this repository to your Home Assistant.][repo-badge]][repo-add]

Or add it by hand: **Settings → Apps → App store → ⋮ → Repositories**, then
`https://github.com/Callumpy/home-assistant-apps`.

## Apps

| App | What it is |
|---|---|
| [AdGuard Home](adguard/) | Network-wide ad and tracker blocking DNS. Based on the community app, tracking AdGuard Home releases automatically. [Docs](adguard/DOCS.md) |
| [Disk Health](disk-health/) | SMART health of SATA disks, for Prometheus and Grafana. [Docs](disk-health/DOCS.md) |

## How they stay up to date

- **New releases of the software an app packages** are picked up by
  [Renovate](https://docs.renovatebot.com/). CI builds each one, **starts it**
  and checks it works (for AdGuard Home: answers DNS over IPv4 and IPv6, web
  interface up, survives a restart), then publishes it. Patch and minor
  releases go out on their own; major ones wait for a person, since that's
  where start-up changes happen.
- **Disk Health's updates all wait for a person**, since it has low-level access
  to disks.
- **Apps based on another app** (see each app's `maintenance.yaml`) merge in
  their upstream's changes daily. Clean merges that pass the same tests go out
  on their own; clashes open a pull request.
- **Versions** are the packaged software's version plus a number counting our
  releases of it: `1.0.2.3` is the third release with AdGuard Home v1.0.2.
  Turn on auto-update for an app in Home Assistant to get them without asking.

Images are built for `amd64` and `aarch64` and published on GHCR.

**By hand: a base image major.** A new major of `ghcr.io/hassio-addons/base`
usually moves to a newer Alpine, where the pinned package versions don't
exist, so its Renovate PR fails CI. Fix it on that PR: point the Alpine
URLs and `alpine_3_xx` names in `.github/renovate.json` at the new Alpine
version and update the pins in the Dockerfile (upstream's own PR for the
same bump shows working versions). The upstream sync ignores pin lines, so
it won't bring that fix in.

## Security

- **Don't expose these apps to the internet** unless an app's docs say it's
  meant for it. DNS in particular has no reason to be reachable from outside
  your network.
- Report a security problem privately through
  [GitHub's private vulnerability reporting][security], not in an issue.

## Credits and licence

MIT, see [LICENSE.md](LICENSE.md). Apps based on someone else's keep their
copyright and credit: AdGuard Home is based on the
[Home Assistant Community App](https://github.com/hassio-addons/app-adguard-home)
by Franck Nijhof and contributors.

[repo-badge]: https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg
[repo-add]: https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FCallumpy%2Fhome-assistant-apps
[security]: https://github.com/Callumpy/home-assistant-apps/security/advisories/new
