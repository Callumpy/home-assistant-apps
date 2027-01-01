# Changelog

## 1.0.3.3

- Packages [v1.0.3](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.3)
- ⬆️ Update ghcr.io/hassio-addons/base Docker tag to v22.1.0 (#16)

## 1.0.3.2

- Packages [v1.0.3](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.3)
- ⬆️ Update ghcr.io/hassio-addons/base Docker tag to v22.0.1 (#13)
- chore(adguard): merge upstream changes up to 3ef6374

## 1.0.3.1

- Packages [v1.0.3](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.3)
- ⬆️ Update AdguardTeam/AdGuardHome to v1.0.3 (#7)
- docs: absolute links in what Home Assistant shows (#6)

## 1.0.2.2

- Packages [v1.0.2](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.2)
- ⬆️ Update ghcr.io/hassio-addons/base Docker tag to v22 (#3)

## 1.0.2.1

First release in this repository, based on the
[community app](https://github.com/hassio-addons/app-adguard-home) at
`067c420` (its v6.3.2 plus later fixes).

- AdGuard Home
  [v1.0.2](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.2)
  (the community app has v0.107.80). Fixes an easily triggered crash
  ([GHSA-8xv2-p3c9-j63f](https://github.com/AdguardTeam/AdGuardHome/security/advisories/GHSA-8xv2-p3c9-j63f)).
- Start AdGuard Home with `--web-addr`: v1.0 removed `--port` and `--host`.
- Don't listen on global IPv6 addresses unless `listen_on_global_ipv6` is on.
- Fix a fresh install listening on `127.0.0.1` only until its second start
  (also in the community app).
