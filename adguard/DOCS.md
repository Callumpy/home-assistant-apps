# AdGuard Home

[AdGuard Home][adguard] is a network-wide ad-and-tracker blocking DNS server
with parental control (adult content blocking) capabilities. Its purpose is to
let you control your entire network and all your devices, and it does not
require using a client-side program.

AdGuard Home provides a beautiful, easy and feature-rich web interface to
easily manage the filtering process and its settings.

## How this app differs from the community app

This app is based on the [Home Assistant Community App][upstream] by Franck
Nijhof and its contributors, and follows it closely. The differences:

- **It tracks AdGuard Home releases automatically.** Each new release is
  built, started and tested by CI, then published without waiting for a
  person. Patch and minor releases go out on their own; major ones are checked
  by hand first, since that's where start-up changes happen.
- **Changes to the community app are merged in daily**, so its fixes arrive
  here too.
- **It doesn't listen on global IPv6 addresses by default.** They come from
  your ISP's prefix, which can change while the app runs, and AdGuard Home
  only picks up addresses when it starts. Local (`fd00::/8`), link-local and
  IPv4 addresses are used as before. See the `listen_on_global_ipv6` option
  below.

**Versions** are the AdGuard Home version plus a fourth number counting this
app's releases of it: `1.0.2.3` is the third release with AdGuard Home v1.0.2.

### Moving from the community app

Apps from different repositories install side by side, so this is a move, not
an update. Your settings live in `AdGuardHome.yaml` in the app's data. With
the Advanced SSH & Web Terminal app (protection mode off, so it has `docker`;
on older Home Assistant versions the containers are named `addon_…` rather
than `app_…`):

1. Install this app, but don't start it yet.
1. Copy the settings out of the old app while it runs:
   `docker cp app_a0d7b954_adguard:/data/adguard/AdGuardHome.yaml /tmp/`
   (add `/data/adguard/data` too if you want to keep statistics and the query
   log).
1. Stop the old app. DNS is down from here until step 5, so pick a quiet
   moment.
1. Start this app once, so it creates its data folder, then stop it and copy
   the settings in:
   `docker cp /tmp/AdGuardHome.yaml app_76924f5e_adguard:/data/adguard/`
1. Start this app, check its log, and check that DNS answers.
1. Keep the old app installed (stopped) until you're happy: starting it again
   is the way back. Then uninstall it.

## Don't expose AdGuard Home to the internet

There's no reason to: your devices only need it on your local network. An
open DNS server on the internet is found and abused for amplification attacks
within hours, and the web interface is a login page to your whole network's
DNS. Don't forward port 53 or the web interface's port on your router. To get
your filtering away from home, connect to your home network over a VPN (such
as WireGuard) instead.

## Installation

The installation of this app is pretty straightforward and not different in
comparison to installing any other Home Assistant app.

1. **Ensure your Home Assistant device has a
   [static IP and static external DNS servers!](https://developers.home-assistant.io/docs/operating-system/network)**
   This is important! You **WILL** end up having issues if you skip this step.
   - Change this setting in Network:
     [![Open your Home Assistant instance and manage your systems network configuration.](https://my.home-assistant.io/badges/network.svg)](https://my.home-assistant.io/redirect/network/)
     (_Settings → System → Network
     → Configure network interfaces → Your Interface → IPv4 → Static_)
   - Please note, setting a fixed IP in your router is **NOT** static.
1. Click the Home Assistant My button below to open the app on your Home
   Assistant instance.

   [![Open this app in your Home Assistant instance.][addon-badge]][addon]

1. Click the "Install" button to install the app.
1. Start the "AdGuard Home" app.
1. Check the logs of the "AdGuard Home" to see if everything went well.
1. Click the "OPEN WEB UI" button and log in with your Home Assistant account.
1. Ready to go!

## Configuration

**Note**: _Remember to restart the app when the configuration is changed._

Example app configuration:

```yaml
log_level: info
ssl: true
certfile: fullchain.pem
keyfile: privkey.pem
```

**Note**: _This is just an example, don't copy and paste it! Create your own!_

### Option: `log_level`

The `log_level` option controls the level of log output by the app and can
be changed to be more or less verbose, which might be useful when you are
dealing with an unknown issue. Possible values are:

- `trace`: Show every detail, like all called internal functions.
- `debug`: Shows detailed debug information.
- `info`: Normal (usually) interesting events.
- `notice`: Normal but significant events.
- `warning`: Exceptional occurrences that are not errors.
- `error`: Runtime errors that do not require immediate action.
- `fatal`: Something went terribly wrong. App becomes unusable.

Please note that each level automatically includes log messages from a
more severe level, e.g., `debug` also shows `info` messages. By default,
the `log_level` is set to `info`, which is the recommended setting unless
you are troubleshooting.

### Option: `ssl`

Enables/Disables SSL (HTTPS) on the app. Set it `true` to enable it,
`false` otherwise.

**Note**: _The SSL settings only apply to direct access and has no effect
on the Ingress service._

### Option: `certfile`

The certificate file to use for SSL.

**Note**: _The file MUST be stored in `/ssl/`, which is the default_

### Option: `keyfile`

The private key file to use for SSL.

**Note**: _The file MUST be stored in `/ssl/`, which is the default_

### Option: `leave_front_door_open`

Adding this option to the app configuration allows you to disable
authentication on the AdGuard Home by setting it to `true`.

**Note**: _We STRONGLY suggest, not to use this, even if this app is
only exposed to your internal network. USE AT YOUR OWN RISK!_

### Option: `safebrowsing_block_host`

The host name AdGuard Home answers with for requests blocked by its safe
browsing filter. By default, this is `standard-block.dns.adguard.com`, which
resolves to an external block page hosted by AdGuard, and therefore leaks the
blocked host name to that external service.

Set this to a host name of your own to keep those requests local, for
example when using a custom block page.

**Note**: _This setting is only applied when the option is set. Removing the
option again keeps the last configured value._

### Option: `parental_block_host`

The host name AdGuard Home answers with for requests blocked by its parental
control filter. By default, this is `family-block.dns.adguard.com`, which
resolves to an external block page hosted by AdGuard, and therefore leaks the
blocked host name to that external service.

Set this to a host name of your own to keep those requests local, for
example when using a custom block page.

**Note**: _This setting is only applied when the option is set. Removing the
option again keeps the last configured value._

### Option: `listen_on_global_ipv6`

Set to `true` to also listen on the host's global (internet) IPv6 addresses.
Off by default.

Global addresses come from your ISP's prefix. When the prefix changes (many
ISPs change it now and then, and moving ISP always does), AdGuard Home keeps
listening on the old address until the app restarts, so devices using the new
one get no answers. Local addresses (`fd00::/8`, set on the host or handed
out by your router), link-local addresses and IPv4 don't change like that,
and are always used. Point your router's DNS advertisements at one of those.

## Encryption Settings (Advanced Usage)

AdGuard Home allows the configuration of running DNS-over-HTTPS and
DNS-over-TLS locally. If you configure these options please ensure to restart
the app afterwards. Also to use DNS-over-HTTPS correctly please ensure to
configure SSL on the app as well as in AdGuard Home itself. Also consider
that the app and AdGuard Home cannot use the same port for SSL.

## Accessing the AdGuard Home API (Advanced Usage)

AdGuard Home ships an HTTP API, served under `/control`, which you can use to
query the app remotely, for example to analyze the query log from somewhere
else.

Ingress is not usable for this. It is built around a Home Assistant session
and rewrites the paths it proxies, so it is not something an external API
client can talk to. Use the direct web interface port instead, which is
disabled by default: set a port for `80/tcp` in the Network section of the app
configuration and restart the app. The API is then available on that port,
for example `http://<your-instance>:<port>/control/status`.

Take note of the authentication, because two layers are involved and they can
collide. NGINX sits in front of AdGuard Home and, by default, checks every
request to the direct port against Home Assistant using HTTP basic auth. That
same `Authorization` header is passed on to AdGuard Home, whose API also uses
basic auth. If you have users configured inside AdGuard Home, it does not
recognize your Home Assistant credentials and answers `401`, even though the
request made it past NGINX.

Two combinations work:

- Keep the Home Assistant check enabled and configure no users inside AdGuard
  Home. Your Home Assistant credentials get you through NGINX, and AdGuard
  Home does not ask for anything.
- Set `leave_front_door_open` to `true` and configure users inside AdGuard
  Home. NGINX stops checking, AdGuard Home's own basic auth applies, and your
  API client authenticates against AdGuard Home directly.

**Note**: _The warning on `leave_front_door_open` above is aimed at enabling
it while AdGuard Home itself has no users configured, which leaves the app
completely unauthenticated. Only expose this port on your local network._

### If Home Assistant has no password logins (single sign-on)

The Home Assistant check on the direct port asks for a Home Assistant username
and password. If you log in to Home Assistant only through single sign-on
(an OpenID Connect integration with password logins turned off), there's no
password for it to check, so nothing can get through.

What works instead:

1. Create users inside AdGuard Home (`users:` in `AdGuardHome.yaml`, with a
   bcrypt password hash; stop the app before editing it). A person's login,
   and a separate one for each API client, such as
   [adguardhome-sync](https://github.com/bakito/adguardhome-sync) keeping a
   second AdGuard Home in step with this one. Separate users mean one client's
   password can be changed without touching the others.
1. Set `leave_front_door_open` to `true`. The app stops asking for Home
   Assistant credentials on the direct port, and AdGuard Home's own login
   applies.
1. Turn off **Show in sidebar** on the app's Info tab. Once AdGuard Home has
   users, the sidebar panel (Ingress) no longer works: AdGuard Home redirects
   to its login page at `/login.html`, which inside the panel is Home
   Assistant's own address, so you land on the Home Assistant dashboard. Use
   the direct port instead.

Never turn on `leave_front_door_open` without users configured in AdGuard
Home: the direct port would then need no login at all.

## Changelog & Releases

What changed in each release is in the [changelog][changelog], which Home
Assistant also shows when it offers an update. How versions are numbered is
under "How this app differs from the community app" at the top.

<!-- Links in this file and README.md must be absolute: Home Assistant
     resolves relative ones against its own page, and its headings have no
     anchors. -->


## Support

[Open an issue][issue] on GitHub. Please don't ask the community app's
maintainers about this app: problems may be ours, not theirs.

## Authors & contributors

This app is based on the [Home Assistant Community App][upstream], set up by
[Franck Nijhof][frenck]; see [its contributors][contributors]. The changes in
this repository are by Callumpy.

## License

MIT License

Copyright (c) 2019-2026 Franck Nijhof

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

[addon-badge]: https://my.home-assistant.io/badges/supervisor_addon.svg
[addon]: https://my.home-assistant.io/redirect/supervisor_addon/?addon=76924f5e_adguard&repository_url=https%3A%2F%2Fgithub.com%2FCallumpy%2Fhome-assistant-apps
[adguard]: https://adguard.com/adguard-home/overview.html
[changelog]: https://github.com/Callumpy/home-assistant-apps/blob/main/adguard/CHANGELOG.md
[contributors]: https://github.com/hassio-addons/app-adguard-home/graphs/contributors
[frenck]: https://github.com/frenck
[issue]: https://github.com/Callumpy/home-assistant-apps/issues
[upstream]: https://github.com/hassio-addons/app-adguard-home
