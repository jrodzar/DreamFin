DreamFin 0.1.32 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.32
-------------

Fixes around the mappings, and a Cancel that did not cancel. No new options.

- **"use for Mapping" compares whole folder names.** The key (3, then BLUE, in
  a library) makes a mapping out of the path of a file on the server and its
  path on the box: it drops the folders that both paths end in. It looked for
  each of those names as a piece of text, anywhere in the path. With a folder
  "music" on the server and "music.box" on the box, or with a folder that a
  path has twice, the mapping did not lead to the file. Now a name counts when
  it is the last one of both paths, and the whole of it. Mappings stored
  before stay as they are. DreamFin does not read the mappings when it plays:
  this changes what the key stores and what the Mappings screen lists.

- **Cancel cancels in the folder selector.** RED ("Cancel") and EXIT answered
  with the folder under the cursor, as GREEN ("Ok") does. "Add Entry" on the
  Mappings screen went on as if that folder had been chosen, and the folder
  rows of the general settings took it. Now nothing is added, and the row
  keeps the folder it had.

- **"Add Entry" on the Mappings screen goes straight to the folder selector.**
  An empty box, "Select folder", came up before it and could only be left
  again. The keyboard for the path of the server, which comes after, opened
  with examples typed in its field, and accepted as they were they became the
  mapping. The field starts empty now.

- **A mappings file damaged while the Mappings screen is open** no longer ends
  in an error. GREEN ("Add Entry") and RED ("Delete Entry") raised an
  exception. They now say "Something went wrong while opening mappings xml!",
  close the screen and leave the file as it is.

Checked on an Octagon SF8008. The package published here was installed under
OpenATV 8.0.1, 7.6.0 and 6.4: the key, on a title whose folder on the box has a
longer name than the one on the server; "Add Entry", left with RED and with
EXIT, with nothing typed and with something typed; RED with a damaged mappings
file; and a short playback from Emby 4.10 and from Jellyfin 12.4. A folder row
of the general settings, left with RED and with EXIT, only under 8.0.1. Before
that, under test version numbers, the changes were compared with the version
each image had (0.1.31 under 7.6.0, 0.1.29 under 6.4): the key on six titles,
"Add Entry" with RED and EXIT and, under 7.6.0, the damaged file. Not checked
on a box: a folder repeated in the path of the server (only in the tests on a
PC), the mappings of a Jellyfin server, other OpenATV versions, the BlueMod and
FHD skins, and a network mount (the files on the box were empty ones).

DreamFin 0.1.31 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.31
-------------

Three fixes around the mappings, and one option that did nothing is gone. No
new options.

- **A path with & " or < no longer breaks the mappings file.** A mapping pairs
  a folder of the server with a folder of the box. One of those characters in
  either path left a file that could not be read again: from then on the
  Mappings screen only answered "Something went wrong while opening mappings
  xml!". The paths are written safely now. Files written before are read as
  they are. A file that is already damaged is not repaired: it has to be
  deleted or fixed by hand.

- **"use for Mapping" works on Python 3.** The key (3, then BLUE, in a
  library) ended in an error before it did anything, on every image with
  Python 3. It adds its mapping now. With a mappings file that cannot be read
  it says so and leaves the file alone.

- **A new mapping gets an id of its own.** That key gave each of its mappings
  the id 1, and RED ("Delete Entry") on the Mappings screen deletes by id: it
  took them all at once. A new mapping now gets one more than the highest id
  its server has. Mappings that already share an id keep it, so RED still
  takes those together.

- **"Use Cache for Sections" and "Cache Folder Path" are gone from the
  settings**, and "Systemcheck" from the System menu. With the option on,
  each library list was saved to a file the first time it was opened, and
  nothing ever read that file back: the list came from the server every time.
  The screen behind "Systemcheck" had one function, deleting those files. A
  box that had the option on behaves like any other.

Checked on an Octagon SF8008 under OpenATV 6.4 and 7.6.0, against Emby 4.10.
Compared before and after: the settings and the System menu, with the option
on (the same list, and no file written), and the key (three mappings get the
ids 1, 2 and 3, a duplicate is refused, and a folder with & in its name is
read back). Looked at with the new version only: a file already damaged (the
key and the Mappings screen show the message and leave it as it was), and
the Mappings screen (RED takes one row when its id is its own and every row
of an id that is shared; "Add Entry" was tried once, under 7.6.0). The
package published here was not installed on a box itself: the same code was,
under a test version number. Not checked: other OpenATV versions, Jellyfin,
series and music, the BlueMod and FHD skins, and a network mount (the test
folders were on the box, and their files empty). Corrected on 2026-12-28:
this paragraph said "before and after" for all of it.

DreamFin 0.1.30 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.30
-------------

Two fixes: the search box of a section, and empty texts in the skins. No new
options.

- **EXIT in the search box stays in the menu.** "Search..." in the filters of
  a section opens a box to type in. EXIT in the box, or OK with nothing typed,
  opened a list all the same: the whole section, or the search before once
  more. And every visit to the box cost one more EXIT to leave the menu of the
  server. With no text the menu now stays as it is, and leaving takes the
  usual number of EXITs. This changes one habit: OK on an empty box used to
  list the whole section, and it does nothing now.

- **The skins carry no empty texts.** An empty text on a widget is not the
  same as none: the image still fills it in, each version in its own way. On
  OpenATV 6.4 the player showed "Project-Id-Version: ..." and seven more
  technical lines under "Loading..." while a video loaded. On OpenATV 8.0.1
  with the BlueMod skin, the list of films came up without its title. Both
  are gone.

Checked on an Octagon SF8008, before and after, against Emby 4.10. The search
box: under OpenATV 6.4 and 7.6.0 with the sections grouped by kind and not
grouped, and under 8.0.1 grouped only. The skins: in HD under 6.4 and 8.0.1;
7.6.0 had neither problem and looks the same as before. Not checked: other
OpenATV versions, Jellyfin, the FHD skins, the search box with the BlueMod
skin, and searching in series and music.

DreamFin 0.1.29 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.29
-------------

Six fixes, most of them in the menu of a server. No new options.

- **EXIT while a list loads goes back one step, and stays there.** With a slow
  server, EXIT during the wait went back at once, but the answer still came
  and changed the list by itself; the next EXIT then left the whole menu. The
  late answer is ignored now. A second OK during the wait asked the server
  twice and cost one more EXIT to leave; it does nothing now.

- **The server menu says "Loading..." while it waits.** Nothing showed that
  the OK had been taken until the list came. The title says it now, and goes
  back to "Server Menu" with the answer. It is translated into Spanish; the
  other languages show it in English.

- **One EXIT leaves after an OK that brought nothing.** When a kind of section
  has nothing in it, a message says so. Each of those cost one more EXIT to
  leave the menu.

- **The keys work on an empty server menu.** With the sections not grouped by
  kind, a server that gives none leaves the menu empty. OK or a number key
  there ended in an uncaught error. They do nothing now, and EXIT leaves.

- **A port above 65535 is an offline server.** For a server set up by IP, the
  port setting took up to 65555, and entering that server ended in an uncaught
  error. The limit is 65535 now. A higher port already saved gets the usual
  question for a server that is offline.

- **An answer that comes after its screen was closed is dropped.** It used to
  end in an error in the log.

Checked on an Octagon SF8008 under OpenATV 6.4 and 7.6.0, against Emby 4.10,
except the last one, which only the tests on a PC cover. Not checked: OpenATV
7.2 and 8.0.1, Jellyfin, and EXIT while the filters of a section load.

DreamFin 0.1.28 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.28
-------------

- **Convert DTS audio to AC3 only for `.ts` and `.m2ts` files.** Some
  receivers play DTS sound out of an `.mkv` but not out of a `.ts`. With the
  option on, 0.1.27 had the server convert both. There is now a row under it,
  *Files to convert*: all files (the default, as before) or only `.ts` and
  `.m2ts` ones. With the second choice every other file plays as it is, with
  its original DTS track. A server saved with the option on keeps converting
  every file until you change that row. Suggested by jakub781.

- **DreamFin no longer opens google.com.** For a server set up by host name,
  DreamFin used to open google.com to find out whether the server could be
  reached. A server at home was called offline when google.com did not
  answer, and a server that was down passed the check and left an empty
  screen for a while. DreamFin now tries to connect to the server itself. If
  nothing answers in about 5 seconds it says so, and lets you try again.

- **Server settings: the OK key also updates the rows.** Some rows are only
  there when an option is on. Left and right showed and hid them at once, but
  after switching the option with OK they stayed as they were until the next
  left or right.

Checked on an Octagon SF8008 under OpenATV 6.4 and 7.6.0, against Emby 4.10
and Jellyfin 12.4. Not checked: OpenATV 7.2 and 8.0.1, an `.m2ts` file,
Jellyfin 10.x, and a receiver with no internet connection at all.

DreamFin 0.1.27 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.27
-------------

- **Jellyfin 12 plays in Transcoded playback.** Jellyfin 12 ships with its
  legacy authorization switched off, and then refuses the access token under
  the name DreamFin gave it in stream addresses: a black screen with no
  message, in every release up to 0.1.26. Files played as they are (Streamed)
  were not affected. Addresses now carry the token under both names, and Emby
  plays as before.

- **Convert DTS audio to AC3.** A new option in each server's settings, shown
  when *Playback Type* is *Streamed*, off by default. It is for receivers
  that play no sound on DTS tracks. When the track about to play is DTS and
  the video is H.264, HEVC or MPEG-2, DreamFin asks the server to copy the
  video untouched and convert only that track to AC3 5.1.

  The stream then carries a single audio track and no embedded subtitles. The
  track is the one picked with the Audio key before playing, else the
  server's default. With any other video codec the title plays as before,
  without the conversion. Should the server re-encode the video instead of
  copying it, playback stops with a message rather than loading the server.

- **Text subtitles show without transcoding.** A text subtitle (SubRip, ASS,
  ...) picked in the subtitle dialog now shows in *Streamed* playback. Until
  now a pick only counted when transcoding. The dialog also has a "No
  subtitles" row, and starts on the track picked for the title. Picture
  subtitles (PGS, VobSub) still need *Transcoded* playback, and a title whose
  DTS sound is being converted plays without the picked subtitle.

  Known limit on OpenATV 8.0.1: after a jump in the film the text can stay
  away for a while. The image's own media player does the same.

- **A message instead of a black screen when the server cannot send the
  video.** A few seconds into a playback DreamFin checks that the server is
  serving the stream. If the server answers with an error twice in a row, or
  Jellyfin closes the connection because it cannot read the file, playback
  stops and a message says so for 20 seconds. The title keeps its resume
  point and is not marked as watched. If the server merely takes long, or the
  network fails, nothing is stopped.

- **Resume points: three fixes.**
  - a report still on its way when a title was stopped could reach the server
    after the stop, and the server then stored a position about a minute too
    late;
  - answering "No" to the resume question and stopping before the old point
    brought the old point back;
  - a pause was never reported, so the server showed the title as playing and
    dropped it after a minute. A paused title now stays in the server's list
    of active sessions, and a transcode started for it keeps running, for as
    long as the pause lasts.

- **After leaving "System" in the main menu, OK opens the selected entry.** It
  used to open the server set to start automatically.

- **The page counter of a list no longer runs past the last page.** On every
  image but OpenATV 6.4 the lower half of each page counted as the next one,
  so a list of two pages could say "3/2".

- **Danish.** The catalogue held Spanish text. It is now empty: a receiver set
  to Danish shows the plugin in English until someone translates it.

Checked on an Octagon SF8008 under OpenATV 6.4, 7.2, 7.6.0 and 8.0.1, against
Emby 4.10 and Jellyfin 12.4. The DTS option was played there with H.264 and
HEVC video and with MPEG-2 from 576i to 1080p, in `.mkv` and `.ts` files; not
with a recording of a real broadcast in MPEG-2. The page counter was checked
off the receiver only. Not measured: Jellyfin 10.x and Emby older than 4.10.

The DTS option started as an idea and a first patch by jakub781.

DreamFin 0.1.26 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.26
-------------

- **Installing or upgrading DreamFin can no longer fail over the video
  sink.** 0.1.25 made the DreamFin package recommend
  `gstreamer1.0-plugin-dvbmediasink`, so that `opkg` would install it
  together with DreamFin. That works while the package can be downloaded.
  When it cannot - the feed does not answer, or the receiver's package lists
  are older than the feed and name a file that is no longer there - `opkg`
  gave up on the whole installation, and DreamFin was neither installed nor
  upgraded. Only receivers without the sink were affected: with the sink
  already installed, `opkg` downloads nothing.

  The recommendation is gone. DreamFin's package installs nothing else with
  it, as before 0.1.25. The message added in 0.1.25 stays: on a receiver
  without the sink, DreamFin names the missing package when you play
  something. To install it, run `opkg update` and then
  `opkg install gstreamer1.0-plugin-dvbmediasink`, and restart the interface.

Found by DreamPlex, which measured it on a freshly flashed Zgemma H8.2H Plus
running OpenATV 8.0.1, with the feed unreachable and with outdated package
lists.

DreamFin 0.1.25 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.25
-------------

- **A receiver without GStreamer's video sink now says what is missing.**
  DreamFin plays through the receiver's GStreamer player, which needs the
  package `gstreamer1.0-plugin-dvbmediasink` to put the picture on screen.
  The OpenATV 8.0.1 images for Zgemma HiSilicon receivers built after 31
  October 2026 no longer ship it: there the `servicehisilicon` plugin plays
  instead, and all is well until that plugin is removed or disabled. From
  then on every playback gave sound only, under the message "Your Box can't
  decode this video stream! GStreamer plugin H.265 ... decoder not
  available" - and it is not the codec. DreamFin now says: "The video cannot
  be shown: the package gstreamer1.0-plugin-dvbmediasink is missing on this
  receiver. Install it from the feed and restart the interface." The message
  stays for 30 seconds and comes once per playback.

- **Installing DreamFin brings the package along.** The DreamFin package now
  recommends it, so `opkg` installs it together with DreamFin - on a first
  install and on an upgrade - whenever the feed's package lists are loaded:
  run `opkg update` before `opkg install`. Without the lists DreamFin installs
  as before, and the message above tells you if the package is missing.

Checked on a freshly flashed Zgemma H8.2H Plus running OpenATV 8.0.1. As
shipped it plays. With `servicehisilicon` disabled it showed the new message,
and with the package installed it played again. That image runs Python 3.14.

DreamFin 0.1.24 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.24
-------------

- **The SDR version also comes first when the HDR one would be transcoded.**
  An HDR version that the server transcodes does not reach the receiver as
  HDR. Emby, in particular, turns HLG into 8-bit video that still carries the
  HLG signalling, and receivers handle that badly: one draws a green line
  along the top of the picture, another shows it black. The same title copied
  unchanged, in 10 bits, plays fine. So when every HDR version of a title
  would be transcoded with the current settings - because of its resolution,
  its bitrate or its codec, compared with the quality chosen for the server -
  the "Select media to play" list now opens on the SDR version. When the HDR
  version can be played as it is (a higher quality setting, or direct
  playback), the order stays as before, and the HDR version can always be
  picked by hand.

- **An audio or subtitle choice no longer follows you into other titles.**
  The track picked with the AUDIO or TEXT buttons was remembered for the rest
  of the session and applied by number to every title played afterwards.
  Track numbers differ from file to file, so the next film could start in
  another language, with subtitles nobody asked for burned into the picture -
  which also made the server fall back to slower software encoding. A choice
  now belongs to the title it was made for, and finds the same track in
  whichever version of that title is played; a version without that track
  plays its default.

- **The AUDIO and TEXT lists show the selected title's tracks, each once.**
  After playing a film, the lists could show that film's tracks instead of
  the selected title's, and a title with several versions listed every track
  once per version.

Checked on a 4K receiver running OpenATV 7.0 against Emby: with the quality
set to 1920x1080 at 3 Mbps, a title with a 4K HLG and a 1080p version opened
on the 1080p one, and on the 4K HLG in direct playback. A film played after
choosing tracks on another one used its own default audio and no subtitles,
and a track chosen on that film itself was used.

DreamFin 0.1.23 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.23
-------------

- **The SDR version also comes first when the receiver could show HDR but
  will not.** Since 0.1.22, on a receiver that cannot show HDR, the "Select
  media to play" list puts the SDR versions of a title first: Emby does not
  convert HLG titles to SDR when it transcodes them, and the result plays
  black there. A 4K receiver that could show HDR may still not be doing it,
  with the same result. The SDR versions now also come first when:
  - HDR is switched off in the receiver's video settings: the HDMI HDR type
    set to SDR, or HLG and HDR10 support both forced off; or
  - the TV does not take HDR. DreamFin reads what the TV announces to the
    receiver over HDMI; when it cannot tell, nothing changes.

  When the receiver and the TV can both show HDR, the list keeps its usual
  order.

Checked on a 4K receiver running OpenATV 7.0: with an HDR monitor the list
kept the 4K HLG version first; with HDR switched off in its settings, and with
a monitor without HDR, it opened on the 1080p SDR version.

DreamFin 0.1.22 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.22
-------------

- **The version list says which versions are HDR, and receivers without HDR
  get the SDR one first.** When a title comes in several versions, the
  "Select media to play" list now names the HDR kind of each HDR version -
  HLG, HDR10, HDR10+ or DV (Dolby Vision) - next to its resolution and codec:
  "[4K / hevc / HLG / 4.39 GB]". SDR versions read as before. On a receiver
  that cannot show HDR, the SDR versions come first, so the list opens on one
  and a plain OK plays it; the HDR versions are still there to pick. DreamFin
  tells from what the receiver's image reports, and only a receiver that
  offers a 4K picture counts as able to show HDR.

  Why: when Emby transcodes an HLG title it never converts it to SDR, and a
  receiver without HDR shows the result black while the sound plays. The SDR
  version of the same title plays fine. Jellyfin does convert HLG.

Checked on a receiver running OpenATV 8.0.1 without HDR: the list opened on
the SDR version, the 4K one read "HLG", and OK played the SDR version.

DreamFin 0.1.21 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.21
-------------

- **The audio button - and the option and yellow buttons, which open the same
  screen - works during playback on OpenATV 7.6 and 8.0.** Pressing any of
  them while a film was playing brought up the crash window instead of the
  audio track selection. DreamFin's player borrowed a piece of the receiver's
  own software to handle that screen, and OpenATV removed it in May 2025, so
  the buttons failed on every receiver running OpenATV 7.6 or 8.0. Receivers
  on 7.5 or older were not affected. The player now handles that screen
  itself, and the audio track selection opens on all of them.
- **The yellow button no longer treats a film you only started as watched.**
  If you stopped a film a few seconds in, the yellow button offered "set
  'Unseen'" although the film was still unwatched - its marker said so.
  Pressing it marked the film unwatched again, so it took two presses to mark
  it seen. Emby counts every stop as a play, however short; the yellow button
  now goes by whether the film was actually watched, as its marker does.

Both were found on a receiver running OpenATV 8.0.1. The audio fix was checked
on it before release; that the option and yellow buttons crashed the same way,
and that the fix covers them, was confirmed afterwards on the same receiver
with DreamPlex, which shares this player code. The fix for the yellow button's
watched state is covered by tests that replay what the server answers after a
short playback.

DreamFin 0.1.20 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.20
-------------

- **A filtered list now opens at the top.** When the letter filter narrowed a
  list, the cursor kept its old position number, cut down to the length of the
  new list - so it landed on an arbitrary title, usually the last one after
  the red button had put you back deep in the whole list. The filtered list,
  and the whole list when you clear the filter with a space, now start on
  their first title. Clearing the filter with the red button still keeps the
  title you were on. The section menu, which filters on the same keys, behaves
  the same way.

Found by the DreamPlex project on a receiver running OpenATV 7.0, and checked
here on one before release.

DreamFin 0.1.19 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.19
-------------

- **The yellow button follows a title's watched state as soon as you come back
  from playing it.** In the library views the yellow button offers the
  opposite of the selected title's state: "set 'Seen'" on something you have
  not watched, "set 'Unseen'" on something you have. When you stop playing and
  return to the list, DreamFin asks the server for the title's new state and
  updates its marker - but the yellow button kept the state from before you
  pressed play, so a title that had just become watched still offered to be
  marked as seen. Moving the cursor away and back fixed it; now the button is
  right from the start.

Found on a receiver running OpenATV 7.0, and checked there again with the fix
in place.

DreamFin 0.1.18 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.18
-------------

Two fixes to the letter filter: the number keys that narrow a library view
down to the titles starting with one letter (press 4, then type the letter).

- **Seen and unseen markers set while the filter is on now stay put.** The
  filter shows a narrowed copy of the list, and marking a title changed only
  that copy. Once the filter was cleared the title was back with its old
  marker, although the server knew better - and so did the yellow button,
  which offered the opposite action on a row that looked the other way. The
  same happened to the marker a title gets when you stop watching it and come
  back to a filtered list. That refresh also had a quieter flaw: it remembered
  the title by its position in the list, so if the list changed in the few
  seconds it takes - a letter typed, the filter cleared - the marker, and the
  resume position with it, went to whichever title had moved into that
  position. It now keeps track of the title itself.

- **The red "turn filter mode off" button gives the whole list back.** It used
  to stop the letter input and leave the list filtered. The only way back to
  the full list was typing a space, which on OpenATV 7.0 is the second press of
  key 1. Key 0, the one most people would try, types a "0": nothing starts with
  it, and the list went empty with a "no data retrieved" message. Now the red
  button restores the whole list with the cursor on the title you were on, and
  a key that matches nothing simply leaves the list as it was. The section
  menu, which filters on the same keys, no longer empties itself either.

Both were found on a receiver running OpenATV 7.0, and checked there again
with the fix in place.

DreamFin 0.1.17 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.17
-------------

- **Backing out of a list no longer makes the next OK play something else, or
  crash the receiver.** When you go back a level — say, out of a series and its
  episodes, back to a list of recently added films and series — DreamFin put
  the right list back on screen, but kept working with the one you had just
  left. Pressing OK then looked your cursor position up in that old list. When
  the position happened to exist there, a different title started playing and
  nothing on screen said so; when it did not, the receiver's interface crashed
  and restarted. Both are gone: the list you see and the list DreamFin acts on
  are now always the same one.

- **The same mismatch reached a few other places**, and they are fixed with it:
  marking a title as seen or unseen right after going back could write into the
  old list and flip the screen back to it, and the letter filter could search
  the level you had just left instead of the one you were on.

The crash was caught on a receiver in the field, where its crash log pointed
straight at the list lookup. The quieter version — the wrong title playing
without any error — is the more worrying of the two, because nothing would
ever have reported it.

DreamFin 0.1.16 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.16
-------------

- **Opening the server settings and pressing save no longer risks breaking the
  plugin.** Saving always cleared the cached session, on the reasoning that the
  connection details might have changed. Usually that costs nothing — DreamFin
  logs in again and carries on. It is a different story when the server is set
  up with an API key. An API key is not tied to a user, so the user it acts as
  has to be remembered separately; clearing that left DreamFin with a perfectly
  valid key and no idea whose library to open. The only way back was to enter
  the account details again, which is a poor reward for changing the transcode
  quality. The cached session is now dropped only when the connection or account
  details actually changed.

- **An API key can no longer end up opening somebody else's library.** When
  DreamFin needed to work out which user an API key belonged to, it asked the
  server for its users and took the first one on the list. On a server with one
  user that is right by accident. On a shared server with an administrator key
  it is quietly wrong: the library opens, the names and posters are real, and
  nothing suggests they belong to another account. DreamFin now matches the
  username you configured, ignoring capitalisation, and refuses with an
  explanation when there is no match — the one exception being a server with a
  single user, where there is nothing to get wrong.

- **The messages when this fails now tell you what to do.** In particular, asking
  a server for its list of users is an administrator's privilege on Emby, so an
  ordinary account's key is turned away; instead of a flat "could not resolve a
  user", DreamFin now says so and points at the setting that fixes it. A forced
  re-login also stops discarding a user id that came from the configuration,
  since the key it belongs to has not changed.

Both problems were reported by a sister project that sets DreamFin up across a
number of receivers, where the second one had been kept from doing any harm by
luck alone: the keys in use are ordinary accounts', so the server turned the
request away rather than handing back a stranger's identity.

DreamFin 0.1.15 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.15
-------------

- **DreamFin's description in the plugin browser is translated at last.** It
  always came out in English no matter how good the translation was, and for a
  reason nothing in the catalogue could show: the receiver reads its list of
  plugins before DreamFin has had the chance to say where its own translations
  live, so anything looked up at that moment came back untouched. The plugin now
  points at its catalogue the first time it translates anything, which is early
  enough.

- **Three buttons in the library screen were never translatable.** The yellow
  "refresh Library", and one level down the red and green settings buttons. They
  went unnoticed for years for a rather human reason: their neighbours on the
  same row *were* translated, so the button bar read half in one language and
  half in the other — which looks like a translation somebody has not got round
  to, rather than text that was never offered for translation in the first
  place.

Both came from the DreamPlex project, DreamFin's upstream. The first was proved
on real hardware in a way worth recording: their plugin and this one sit next to
each other in the same list, so when theirs began showing Spanish and this one
still showed English, the same screen contained both the fix and the control.

DreamFin 0.1.14 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.14
-------------

- **The fast-scroll button reads in Spanish now.** The previous release taught
  that label to be translatable, and it was — but nobody had ever written the
  Spanish for it. The catalogue held the entry with the English text copied into
  it, which looks identical to a missing translation once it reaches the screen.
  It now says "FastScroll 'Sí'" and "FastScroll 'No'", matching the wording the
  settings screen was already using.

- **DreamFin's own description in the plugin browser** is translatable too. Of
  the three places that declare it, only one was marked.

A short one, and a lesson in disguise: a translation that exists is not a
translation that happened. Checking one properly means asking the packaged
catalogue what it hands back, not searching the source file for the phrase.

DreamFin 0.1.13 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.13
-------------

- **The blue and green buttons no longer revert to English when pressed.**
  Those labels are written in two different places — once when the screen is
  drawn, once when you press the button — and only the first was translated.
  The label appeared in your language and switched back to English on the first
  press. 0.1.12 fixed the drawing half of the blue one; this fixes the rest.

- **A subtitle check no longer depends on the language.** The test that
  recognises an external forced-subtitle track compared a label against fixed
  English text — and that label is translated for the screen, so the test could
  only ever hold in English. It carries a flag now, which no translation can
  rewrite.

Both came from the DreamPlex project, DreamFin's upstream, which shares this
code.

### A correction to this entry

These notes first said the subtitle fault stopped forced subtitles from
switching themselves on in Spanish and French, and called it the more serious of
the two. **That was wrong, and no user was affected.**

Reaching that code also requires the player to have downloaded an external
forced-subtitle file, and this plugin's Emby/Jellyfin backend never does that —
it is Plex machinery that was not carried over. The flag it checks is set to
false in the single place it is assigned, and appears nowhere else in the
source, so the branch cannot run at all, in any language.

The fix is still worth having: it removes a dependency on the translation
catalogue that would have caused exactly the described fault the day that
download is implemented. What was wrong was the claim about its impact, which
was inferred from the language alone without checking the second condition the
code requires. Reported by the DreamPlex project, and confirmed here.

DreamFin 0.1.12 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.12
-------------

- **The blue button in the library speaks your language now.** Its label
  pasted the current playback mode into the sentence *before* looking the
  sentence up, so the text it searched for changed with the mode and matched
  nothing in the language files. A finished Spanish translation of that label
  has shipped in every release since the fork without ever being shown.

  The clue was on screen the whole time and easy to walk past: the button read
  `playback mode 'Transcodificado'` — an English label wrapped around a
  translated value, because the mode names are listed separately and were
  being found correctly.

- **The rest of the plugin was swept for the same mistake.** Eleven places ask
  for something other than a fixed phrase to be translated; only the one above
  was actually broken. The others pass a library name that came from your
  server, where translation does nothing in either direction. The page counter
  was politely asking for "9" and "1/9" to be translated, and has stopped.

Second release in a row fixing a translation that was written years ago and
never reached the screen. This one came out of a remark from the DreamPlex
project, DreamFin's upstream, that theirs had the same fault in two places —
so we went looking for our second, and there it was.

DreamFin 0.1.11 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.11
-------------

- **The Wake on Lan message says what actually happens.** It used to promise
  that a spinner would run while the plugin waited for your server to boot.
  There is no spinner on that screen, and even if there were, the wait blocked
  the very thing that would have animated it. The wording now describes the
  wait itself — and mentions what 0.1.10 made true, that the receiver stays
  usable throughout.

- **That message can be translated at last.** The delay in seconds was pasted
  into the middle of the sentence *before* the plugin looked the sentence up,
  so the text it searched for changed with your settings and never matched
  anything in the language files. A finished Spanish translation has shipped in
  every release since the fork without ever appearing on screen. It does now.
  Other languages fall back to English for this one message, as they already
  did in practice.

A small release, and an honest one: it fixes what the plugin *said*, not what
it did.

DreamFin 0.1.10 — release notes
===============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.10
-------------

- **The remote works while a film is resuming.** Picking up where you left off
  used to lock the interface until it was done: the screen did not move and
  buttons did nothing. They were not being lost — there was simply nobody
  reading them, because the wait was running on the one thread the receiver
  uses for everything. On images where the receiver cannot report a playback
  position it was worse: nothing came back at all, and the interface stayed
  frozen until the receiver gave up on the plugin. The wait is a timer now.

- **Waking a server no longer freezes the box.** If your server is off and
  DreamFin offers to wake it, it waits for the machine to boot — a minute by
  default, up to three. That wait used to stop the whole interface for its full
  length. It no longer does. (The message still promises a spinner during the
  wait. There is no spinner, and there never was; the wording is left for
  another release.)

Both faults came from the DreamPlex project, DreamFin's upstream, which shares
this player code and found them while looking into a report sent the other way.
Checked on real hardware: with the fix in place, a button pressed while a film
was still resuming was accepted 1.4 seconds before the resume finished — which
the old code made impossible.

DreamFin 0.1.9 — release notes
==============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.9
------------

- **Resuming no longer gives up quietly.** If the receiver could not tell the
  plugin how long the media was, the routine that jumps to your saved point
  raised on a value that had never been set. The error was caught by the guard
  around the whole routine, so nothing was shown and nothing was logged beyond
  a warning — the film simply started from the beginning. It survives that
  answer now.

- The log line for a jump printed the name of an internal function instead of
  the position being sought. Only visible with debug logging on.

Small release: one latent fault and one log line. It exists because the
DreamPlex project — DreamFin's upstream, which shares this player code — was
told about the two faults fixed in 0.1.8, confirmed them, fixed them on their
side, and reported four findings back. This is one of them, plus one more that
turned up while checking theirs.

DreamFin 0.1.8 — release notes
==============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.8
------------

- **Your server knows where you are again.** DreamFin was not reporting
  playback progress at all: the ticker that sends it was created but never
  started, because starting it had been left to events that never happen on a
  streamed or transcoded playback. A whole film could play without the server
  learning anything — nothing on the dashboard, and no resume point when you
  came back. It now reports every five seconds, from the moment playback
  begins.

- **Jumping to a minute works.** Press BLUE (or RED) during playback, type a
  minute, press OK — and until now, while transcoding, absolutely nothing
  happened. No error, no message: the jump asked the decoder where it was
  before moving, and a transcoded stream never tells it. The jump now happens
  straight away, will not land past the end of the film, and leaving the
  dialog without typing anything is no longer a problem.

Both were checked on a real box against Emby and Jellyfin.

Skin
----

- The **server menu of the `default` skin** is now a vertical list, like the
  BlueMod skin, instead of a five-slot horizontal carousel: every library is
  on screen at once. The logo below the mini-TV was resized and centred, and
  the FHD variant received the same treatment plus its bottom bar.

DreamFin 0.1.7 — release notes
==============================

**DreamFin** is an Emby/Jellyfin client for Enigma2 forked from DreamPlex. It
reuses the DreamPlex user interface and replaces the Plex backend with an
Emby/Jellyfin one. See `README.md` for setup, lineage and attribution.

New in 0.1.7
------------

- **Nothing gets marked as watched behind your back.** While a media was still
  opening, the player read a play position that does not mean anything yet; a
  negative value made it think it had reached the end, and the item was
  scrobbled as seen without anybody having watched it.
- **The server now sees your progress while transcoding.** For a transcoded
  HLS stream the box has no position to report — it is asked on every tick and
  answers "don't know" every time — so the plugin keeps its own clock,
  correcting it against the decoder whenever that one does know. Playback shows
  up in the server's dashboard and the resume point is stored, both of which
  used to fail silently while transcoding.
- **Resuming starts the report where playback starts**, so a resumed film is no
  longer shown as restarted from the beginning until a later report catches up.
- **Each playback is its own session.** The id that ties the stream to its
  progress reports was the receiver's device id, which never changes, so every
  playback of a session looked like the same one.
- **A broken plugin can no longer stop the receiver from booting.** If anything
  fails while the box starts, DreamFin now disables itself for that boot and
  says so, instead of taking the whole interface down and leaving the receiver
  in a restart loop.
- **HEVC transcoding gets its own quality ladder.** Reusing the H.264 one spent
  the codec's efficiency on picture quality and left the frame where it was —
  3 Mbps still asked for 720p when HEVC comfortably holds more. The HEVC steps
  keep the same bitrates and buy a bigger picture instead, and two of them go
  past the 1080p ceiling that only H.264 needs (1440p and 2160p). The setting
  lists only the ladder of the codec you picked, and the steps say *up to*: the
  resolution you set is a ceiling, and what the server delivers within it
  depends on the source.

New in 0.1.6
------------

- **"Recently Added" in a TV library now groups by series.** It used to mix
  loose episodes from different shows; it now lists the shows themselves,
  most-recently-added first (a show moves up when it gains an episode), and
  selecting one opens its seasons — like the rest of the show list.
- **New content is flagged with an amber sparkle** to the right of the title,
  for every kind of item. A show or season carries the mark too, so you can
  follow the trail down to the newly added episode. "New" means recently
  *added* (not release date); the window is configurable in the settings
  (Off / 3 / 7 / 14 / 30 / 60 / 90 days, default 7 days).
- The **BlueMod** skin draws a poster placeholder behind the player poster, so
  the frame is not empty while the cover art loads.

Fixed in 0.1.5
--------------

- **Artwork no longer blanks out while scrolling.** Without the picture cache
  (the default) every row wrote its poster and backdrop to the same shared
  file, so scrolling — which fetches one image per row — made the concurrent
  downloads clobber each other and leave random blank or wrong artwork that
  only a re-visit fixed. Each item now caches to its own file (de-duplicated,
  reused on revisit, truncated downloads rejected), so posters and backdrops
  load reliably.
- The spinner's **"Loading…" caption** followed a hard-coded amber; it now uses
  the server accent (green for Emby, lilac for Jellyfin), like the counter next
  to it.

Fixed in 0.1.4
--------------

- **Search works again.** The search box padded the term with trailing spaces,
  which produced a request the server rejected — so a search always came back
  empty ("No data").
- **"Recently added" no longer hangs the plugin.** A query that already asks for
  a fixed number of items (recently added, on deck) was still paged through the
  whole library; on a library with tens of thousands of episodes it walked the
  lot and locked up on "Loading…". These are now fetched in a single request.
- **The subtitle menu (the TEXT button) no longer green-screens.** Opening it
  crashed on a method-name mismatch, a missing lookup and a subtitle row missing
  a field; all three are fixed and the forced-subtitle path with it.
- **"Recently added" and "Recently released" show the newest first again.** For
  movies, shows and music these lists were coming back in alphabetical order —
  the request carried two conflicting sort keys and the server kept the wrong
  one. They now sort by date as intended.
- **No crash on an item with no media.** Showing the technical badges of a
  metadata-only entry (a "coming soon" movie or episode with no file) no longer
  green-screens.

Fixed in 0.1.3
--------------

- No more green-screen crash when browsing the episodes of a series.
- "Recently added" loads again (the server's Latest endpoint 500'd when the
  pager appended a StartIndex).
- No crash when leaving the "Recently added" / mixed view, which can contain
  series as well as movies.
- General robustness pass on the show, mixed, movie and music views.

Fixed in 0.1.2
--------------

- TV shows and seasons now show their star rating (and cast). The rating only
  comes back in Emby's single-item detail response, and the per-item detail
  fetch that loads it was limited to playable rows — so series always showed
  empty rating stars, even when the show had a rating.

Fixed in 0.1.1
--------------

- The TV-show views no longer crash on items with no runtime. Series, seasons,
  artists and albums have no duration, and formatting that empty value used to
  raise an error that aborted the view refresh — which showed up as a green
  screen when browsing the series list and as series with no cover art and no
  metadata. Movies and episodes were unaffected.

What's in it
------------

- **Emby and Jellyfin**, auto-detected. Add a server by host name or IP and the
  plugin figures out which backend it is talking to; the UI recolours to match
  (green for Emby, lilac for Jellyfin, lilac by default).
- **Authentication** with username/password (token cached, single silent
  re-auth on 401) or a server **API key**. HTTPS on 443/8920 with TLS SNI kept
  for name-based reverse proxies.
- **Browsing** of movies, TV shows (seasons → episodes), music
  (artists → albums → tracks) and mixed folders, with a client-side synthesized
  filter menu (All / Unwatched / Recently Added / On Deck / By Genre / By Year /
  By Decade / Search), server-side artwork resizing and unwatched counts.
- **Playback**: direct streaming and HLS transcoding (h264 / HEVC), a version
  selector for multi-source items, audio/subtitle selection with burn-in for
  image subtitles when transcoding, and trailers where the server exposes them.
- **Watch state**: resume position round-trips with the server, progress is
  reported during playback, and watched / unwatched toggles sync both ways.
- Runs on **OpenATV 6.4 (Python 2.7)** and **6.5+ / 7.x / 8.0 (Python 3)**.

Known limitations
-----------------

- **Direct Local** playback needs an **admin API key**: Emby/Jellyfin hide
  `MediaSources[].Path` from non-admin users, so a non-admin login cannot
  resolve a local file path. Use *Streamed* or *Transcoded* otherwise.
- **HEVC direct decode** depends on the receiver: where the box cannot decode
  the source, use *Transcoded* (the server re-encodes to h264, or to HEVC where
  the box supports it).
- **Music** needs a music library on the server; on servers without one that
  section is empty.
- Playback controls follow the DreamPlex conventions: **STOP** ends playback
  (the EXIT-to-stop binding is off by default in the DreamFin settings).

Developed and verified against real **Emby 4.9** and **Jellyfin 10.11** servers
on an Octagon SF8008. Browsing, playback, transcoding and watch-state were
exercised in depth on **OpenATV 6.4** (Python 2.7) and **7.6** (Python 3); the
plugin is also installed and smoke-tested on **7.0** and **8.0-beta**. The
offline test suite (mock Emby/Jellyfin backend) is green on Python 2.7 and
Python 3.

----

The DreamPlex release history is preserved upstream at
https://github.com/oe-alliance/DreamPlex.
