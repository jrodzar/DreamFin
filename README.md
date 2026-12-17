DreamFin — Emby/Jellyfin client for Enigma2
===========================================

DreamFin is a media client for Enigma2 receivers (OpenATV and friends) that
browses and plays your **Emby** and **Jellyfin** libraries on the TV. It is a
fork of [DreamPlex](https://github.com/oe-alliance/DreamPlex) — the Plex
client for Enigma2 — with the Plex backend replaced by an Emby/Jellyfin one,
reusing the mature DreamPlex user interface almost unchanged.

Runs on **both** OpenATV 6.4 (Python 2.7) and OpenATV 6.5+ / 7.x / **8.0**
(Python 3) — tested on 6.4, 7.0, 7.2, 7.6 and 8.0.1.

The plugin installs alongside DreamPlex — it is a separate package
(`enigma2-plugin-extensions-dreamfin`) with its own settings, skins and menu
entry, so you can keep both.

What it does
------------

* **Emby and Jellyfin, auto-detected.** Add a server by host name or IP; the
  plugin queries `/System/Info/Public` and figures out whether it is talking
  to Emby or Jellyfin. Each server type gets its own accent colour (see
  *Automatic theme* below).
* **Authentication that fits a set-top box.** Username/password login with the
  access token cached in the settings (a single silent re-auth on a 401), or
  paste a **server API key** that wins over everything else. Connections go
  over HTTPS on port 443/8920 with the host name kept for TLS SNI, so
  name-based reverse proxies work.
* **Full library browsing.** Movies, TV shows (seasons → episodes), music
  (artists → albums → tracks) and mixed folders. When a section has no
  server-provided sub-menu the plugin **synthesizes the filter menu on the
  client**:
  * Movies: All, Unwatched, Recently Added, Recently Released, On Deck,
    By Genre, By Year, By Decade, Search
  * Shows: All, Unwatched, Recently Added, On Deck, By Genre, By Year, Search
  * Music: All Artists, Recently Added, By Genre, Search

  Posters and backdrops are fetched at the size the skin needs (server-side
  resize), unwatched counts are shown, and genre/year/decade drill-downs and
  search hit the matching Emby/Jellyfin endpoints.
* **Direct play and transcoding.** Stream the original file, or let the server
  transcode to an HLS stream (h264 or, where the box decodes it, HEVC) when
  the source is too heavy. A version selector appears when an item has more
  than one media source, audio and subtitle tracks can be picked (with
  burn-in for image subtitles when transcoding), and trailers play where the
  server exposes them.
  For receivers that play no sound on DTS tracks, a per-server option
  (*Convert DTS audio to AC3*, Streamed playback) has the server convert
  just that track and copy the video untouched - for every file, or only for
  `.ts` and `.m2ts` ones, if the receiver plays DTS out of the others.
  In *Streamed* playback a text subtitle picked in the subtitle dialog
  (SubRip, ASS, ...) is handed to the receiver's player as a subtitle file of
  its own, so it shows without transcoding. Picture subtitles (PGS, VobSub)
  still need *Transcoded* playback, which burns them into the video, and a
  title whose DTS sound is being converted plays without the picked subtitle.
  Known limit on OpenATV 8.0.1: after a jump in the film the text of such a
  subtitle file can stay away for a while - the next line after one jump,
  40 seconds or more after two jumps close together (as far as it was
  watched). The image's own media player does the same with the same file and
  no plugin; a subtitle track inside the file, switched on in the receiver's
  own subtitle menu, kept showing after a jump there. On 7.6 the text was
  there after a single jump; nothing more about jumps was tried on the older
  images.
* **Watch state that round-trips.** Playback position is reported back to the
  server and the *resume* point comes back the next time you open the item;
  watched / unwatched toggles sync both ways; a library refresh is available
  from the context menu.
* **Automatic theme.** The whole UI recolours to match the server you last
  entered — **green for Emby, lilac for Jellyfin** (lilac is the fresh-install
  default). A one-line hint tells you the colours will follow on the next
  open. The brand mark is a fusion of the two ecosystems: the Jellyfin rounded
  triangle with the Emby play glyph, in a green→lilac gradient.

Installation
------------

Download the IPK of the
[latest release](https://github.com/jrodzar/DreamFin/releases/latest), or
build it yourself (any OS — only Python is needed, no cross-toolchain; the
package lands in `dist/`):

    py -3 tools/build_ipk.py        # Windows
    python3 tools/build_ipk.py      # Linux/macOS

Copy the IPK to the receiver and install it there:

    scp enigma2-plugin-extensions-dreamfin_*.ipk root@<box-ip>:/tmp/
    ssh root@<box-ip>
    opkg install /tmp/enigma2-plugin-extensions-dreamfin_*.ipk

Then restart the Enigma2 GUI. Works on OpenATV 6.4 (Python 2.7) and
OpenATV 6.5 through 8.0.1 (Python 3.9–3.14). The plugin needs the `six` module,
which both image generations ship by default; if it is ever missing:
`opkg install python-six` (6.4) or `opkg install python3-six` (6.5+).

Playback goes through the image's GStreamer player (service 4097), which
needs GStreamer's video sink for the receiver: the package
`gstreamer1.0-plugin-dvbmediasink`. Nearly every image ships it. Some do not -
for instance the OpenATV 8.0.1 images for Zgemma HiSilicon receivers built
after 31 October 2026, where the `servicehisilicon` plugin plays that service
and the sink is only needed if that plugin is removed or disabled.
If the sink is missing, DreamFin says so when you play something. To install
it:

    opkg update
    opkg install gstreamer1.0-plugin-dvbmediasink

and restart the GUI. DreamFin's own package installs nothing else with it:
installing or upgrading DreamFin never waits on another download.

A fresh 7.0 or 8.0 image carries no Emby/Jellyfin account, so add your server
from the plugin's settings after installing.

Setting up a server
-------------------

Open **DreamFin** from the main menu → *System* → add a server entry:

* **Server type** — leave on *auto* to detect Emby vs Jellyfin, or force one.
* **Address / port** — the host name or IP of your server, and its port
  (usually `443` for a reverse-proxied HTTPS server, `8096`/`8920` otherwise).
* **Username / password** — a normal server user; the token is cached after
  the first login.
* **API key (optional)** — a server API key, used instead of username/password
  when present.

Note on *Direct Local* playback: Emby/Jellyfin hide `MediaSources[].Path` from
non-admin users, so a non-admin login cannot resolve a local file path. Use an
**admin API key** if you rely on Direct Local; otherwise use *Streamed* or
*Transcoded*.

Troubleshooting logs: enable `debugMode` + `writeDebugFile` in the plugin
settings to write `dreamplex.log` under the plugin log folder (default
`/tmp/` if `/hdd` is not mounted); GUI crashlogs live in `/home/root/logs/`.

Development
-----------

An offline test suite is included — no receiver and no server needed, a mock
Emby/Jellyfin backend answers the requests:

    py -3 -m unittest discover -s tests          # Python 3
    <py27>/python -m unittest discover -s tests  # Python 2.7 portable
    py -3 tools/run_checks.py                     # byte-compile + py2 gate + skin-path lint + line endings
    py -3 tools/build_ipk.py                      # build the IPK into dist/

Both suites are expected green on Python 3 and Python 2.7 before every commit.

Skins
-----

The bundled skins descend from the DreamPlex skinning work — big thanks to the
skinners:

* Blockbuster — http://www.vuplus-support.org/wbb3/index.php?page=Thread&threadID=69568
* YouPlex-Blue/Green/Purple/Red, Plex_Experience — https://github.com/OpenViX/DreamPlexSkins

License and attribution
-----------------------

GPL-2.0-or-later (see `src/LICENSE.txt`), like the original. This is a
derivative work; the files keep their original `DP_*` names and copyright
headers on purpose, both to stay diffable against the upstream DreamPlex tree
and to honour the GPL's authorship requirements.

Lineage:

* **DreamPlex** was written by **DonDavici** (2012), ported to Python 3 and
  maintained by **jbleyel** and the **oe-alliance** / **OpenViX** teams, with
  parts based on **hippojay**'s plexbmc.
* **DreamFin** replaces the Plex backend with an Emby/Jellyfin one and adds the
  automatic per-server theme, keeping the DreamPlex UI. The Emby/Jellyfin
  backend, the offline test harness, the automatic theme and logos, and the
  on-receiver verification were implemented by **Claude** (Anthropic),
  directed by **jrodzar**. Every commit carries the corresponding
  `Co-Authored-By` trailer.

Statement of changes (relative to DreamPlex)
--------------------------------------------

* Removed the Plex backend (`DP_PlexLibrary.py`), the plex.tv account plumbing,
  the Companion/remote-agent and home-users code, and the autotools/GDM build
  scaffolding.
* Added `DP_EmbyLibrary.py`: a JSON transport (redirects, bounded timeouts,
  TLS with SNI in DNS mode), Emby/Jellyfin authentication and server-type
  detection, section and item parsers, a client-side synthesized filter menu,
  transcoding with a quality table and stream selection, and playback
  reporting / resume / watched state.
* Renamed the package, config namespace, gettext domain, on-disk paths and
  skin variant files from `dreamplex` to `dreamfin`.
* Added the automatic per-server accent theme (green Emby / lilac Jellyfin) and
  the fusion brand mark, plus the tooling that generates them.
* Refreshed the translation catalogs so the strings are server-neutral, and
  neutralised the Plex-specific wording that remained.
