# heatmind-site

The website of the game around [HeatMind Lab](https://github.com/Kwabratseur/moprecont), with the HeatMind wiki and the
documentation of moprecont.

| Address | What | Comes from |
|---|---|---|
| `/`, `/nl/` | The game, with a download per system | `texts.py`, the missions of [heatmind-game](https://github.com/Kwabratseur/heatmind-game), the newest release of moprecont |
| `/wiki/` | The HeatMind wiki | [HeatMind.wiki](https://github.com/Kwabratseur/HeatMind/wiki): edit it there |
| `/moprecont/` | Documentation of the engine | README and `docs/` of moprecont |

The workflow *site* builds everything after a change here and every night, so a new release or a changed wiki page shows up by
itself. A link to a page or heading that does not exist stops the build; the site then stays as it was.

When the game is in the official download, set `game_in_download` in `site.json` to `true`.

## Try it here

```bash
pip install -r requirements.txt
```

```bash
python build.py --wiki ../HeatMind.wiki --app ../moprecont --game ../heatmind-game
```

```bash
python -m http.server -d _site
```

## Under your own address, behind HAProxy

All links are relative, so a proxy in front of GitHub Pages is enough. Leave *Custom domain* in the settings of Pages empty:
with a domain there, GitHub sends every request back to the proxy.

```haproxy
resolvers dns
    parse-resolv-conf

backend heatmind_site
    http-request set-header Host kwabratseur.github.io
    http-request replace-path ^/(.*) /heatmind-site/\1
    http-response replace-header Location ^https?://kwabratseur\.github\.io/heatmind-site/(.*) /\1
    server pages kwabratseur.github.io:443 ssl verify required ca-file /etc/ssl/certs/ca-certificates.crt sni str(kwabratseur.github.io) check check-sni kwabratseur.github.io resolvers dns init-addr last,libc,none
```

MIT license; the font Figtree has its own (`static/font/LICENSE.txt`).
