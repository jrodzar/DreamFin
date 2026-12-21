# -*- coding: utf-8 -*-
"""A stream the server refuses stops with a message instead of a black screen.

Seen on a receiver (2026-12-15, OpenATV 6.4 to 8.0): when the server answers
the image's player with an error - 401 to a token it does not take, 500 for a
title it cannot prepare - the screen stays black, nothing is said, and no
event reaches the plugin. So a few seconds into a playback the plugin asks
the server for the address it handed over, the way the player asks, and an
error given twice running stops the playback with a message.

Two halves, tested apart:

- EmbyLibrary.streamRefusal, against the in-process mock server: what it
  asks for, with which headers, how much of the answer it reads, and what it
  makes of each answer. Only an answer from the server is ever a refusal.
- the player's guard (startStreamGuard, checkStream, onStreamChecked) and
  the stop report, compiled out of DP_Player.py - which cannot be imported
  offline - and run on a small stand-in for the screen.
"""
from __future__ import absolute_import

import ast
import os
import re
import socket
import sys
import time
import unittest

from tests import helpers
from tests.embymock import MockEmby

STREAM_CUT = "cut"  # __common__.STREAM_CUT: what is told for a server that hangs up

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
PLAYER = os.path.join(SRC, "DP_Player.py")

TOKEN = "0123456789abcdef0123456789abcdef"
QUERY = "DeviceId=box&PlaySessionId=p1&api_key=%s&ApiKey=%s" % (TOKEN, TOKEN)
PLAYLIST_TYPE = "application/x-mpegURL"

MEDIA = "/Videos/7/main.m3u8"
MASTER = "/Videos/7/master.m3u8"
FIRST = "/Videos/7/hls1/main/0.ts"
SECOND = "/Videos/7/hls1/main/1.ts"
FILE = "/Videos/7/stream"

MEDIA_BODY = (
	"#EXTM3U\n#EXT-X-PLAYLIST-TYPE:VOD\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:6\n#EXT-X-MEDIA-SEQUENCE:0\n"
	"#EXTINF:6.0000, nodesc\nhls1/main/0.ts?%s\n#EXTINF:6.0000, nodesc\nhls1/main/1.ts?%s\n#EXT-X-ENDLIST\n" % (QUERY, QUERY))
MASTER_BODY = (
	"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=20640000,CODECS=\"mp4a.40.2\"\nmain.m3u8?%s\n" % QUERY)


def _only_once(test, mock, path):
	test.assertEqual(len(mock.requests_for(path)), 1, "%s was asked for %d times" % (path, len(mock.requests_for(path))))


# ---------------------------------------------------------------------------
# what the backend asks the server, and what it makes of the answer
# ---------------------------------------------------------------------------
class RefusalTestCase(unittest.TestCase):
	SERVER = "emby"

	def setUp(self):
		self.mock = MockEmby().start()
		self.addCleanup(self.mock.stop)
		self.lib = helpers.make_emby_instance(self.mock, serverType=self.SERVER)
		self.lib.g_accessToken = TOKEN
		self.base = "http://%s" % self.mock.address

	def url(self, path, query=QUERY):
		return "%s%s?%s" % (self.base, path, query)

	def playlist(self, path=MEDIA, body=MEDIA_BODY):
		self.mock.add_raw(path, PLAYLIST_TYPE, body)

	def segment(self, path=FIRST):
		self.mock.add_raw(path, "video/mp2t", "G" * 1880)

	def asked(self):
		return [record["path"] for record in self.mock.requests]


class TestAStreamTheServerServes(RefusalTestCase):
	def test_a_playlist_and_its_first_segment(self):
		self.playlist()
		self.segment()
		self.assertIs(self.lib.streamRefusal(self.url(MEDIA)), False)
		self.assertEqual(self.asked(), [MEDIA, FIRST])

	def test_a_master_playlist_is_followed_to_the_first_segment(self):
		self.playlist(MASTER, MASTER_BODY)
		self.playlist()
		self.segment()
		self.assertIs(self.lib.streamRefusal(self.url(MASTER)), False)
		self.assertEqual(self.asked(), [MASTER, MEDIA, FIRST])

	def test_a_file_played_as_it_is(self):
		self.mock.add_raw(FILE, "video/x-matroska", "x" * 4096)
		self.assertIs(self.lib.streamRefusal(self.url(FILE, "static=true&" + QUERY)), False)
		self.assertEqual(self.asked(), [FILE])

	def test_the_segment_is_asked_for_with_the_query_the_playlist_gives_it(self):
		self.playlist()
		self.segment()
		self.lib.streamRefusal(self.url(MEDIA))
		record = self.mock.requests_for(FIRST)[0]
		self.assertEqual(record["query"].get("PlaySessionId"), ["p1"])
		self.assertEqual(record["query"].get("ApiKey"), [TOKEN])
		self.assertEqual(record["query"].get("api_key"), [TOKEN])


class TestItAsksAsThePlayerAsks(RefusalTestCase):
	"""The image's player sends the address and nothing else. A request that
	carried the plugin's headers got 200 from a server that gave the player
	401 (Jellyfin 12, 2026-12-15) - it would say "served" of a black screen."""

	def test_no_header_of_the_plugin_goes_out(self):
		self.playlist()
		self.segment()
		self.lib.streamRefusal(self.url(MEDIA))
		self.assertEqual(len(self.mock.requests), 2)
		for record in self.mock.requests:
			names = set(record["headers"])
			self.assertEqual(names - set(["host", "accept-encoding"]), set(),
				"%s was asked for with %s" % (record["path"], sorted(names)))
			for value in record["headers"].values():
				self.assertNotIn(TOKEN, value)

	def test_the_plugins_own_requests_do_carry_them(self):
		# the control: the same server, asked the way the plugin asks
		self.playlist()
		self.lib.doRequest(self.url(MEDIA))
		self.assertIn("x-emby-token", self.mock.requests[-1]["headers"])

	def test_a_subtitle_address_after_the_video_is_not_part_of_it(self):
		self.playlist()
		self.segment()
		handed = self.url(MEDIA) + "&e2subtitletrack=0&suburi=" + self.base + "/Videos/7/7/Subtitles/3/Stream.srt"
		self.assertIs(self.lib.streamRefusal(handed), False)
		self.assertNotIn("suburi", self.mock.requests_for(MEDIA)[0]["raw"])
		self.assertEqual(self.asked(), [MEDIA, FIRST])

	def test_only_the_status_of_a_segment_is_read(self):
		# 64 MB announced and none of it sent while the request is out
		self.playlist()
		release = self.mock.add_stalled(FIRST, "video/mp2t", 64 * 1024 * 1024)
		self.addCleanup(release.set)
		began = time.time()
		self.assertIs(self.lib.streamRefusal(self.url(MEDIA)), False)
		self.assertLess(time.time() - began, 3, "the body of the segment was waited for")

	def test_only_the_status_of_a_file_is_read(self):
		release = self.mock.add_stalled(FILE, "video/x-matroska", 64 * 1024 * 1024)
		self.addCleanup(release.set)
		began = time.time()
		self.assertIs(self.lib.streamRefusal(self.url(FILE, "static=true&" + QUERY)), False)
		self.assertLess(time.time() - began, 3, "the body of the file was waited for")

	def test_it_leaves_nothing_on_the_instance(self):
		# it runs in a worker thread while the main loop reads these
		self.mock.add_error(MEDIA, 401)
		self.lib.lastStatus, self.lib.lastError = "status of another request", "error of another request"
		self.assertEqual(self.lib.streamRefusal(self.url(MEDIA)), 401)
		self.assertEqual(self.lib.lastStatus, "status of another request")
		self.assertEqual(self.lib.lastError, "error of another request")


class TestAStreamTheServerRefuses(RefusalTestCase):
	def test_the_address_itself(self):
		self.mock.add_error(MEDIA, 401)
		self.segment()
		self.assertEqual(self.lib.streamRefusal(self.url(MEDIA)), 401)
		self.assertEqual(self.asked(), [MEDIA])

	def test_the_first_segment(self):
		# what a title Emby cannot prepare looks like: the playlist is fine
		self.playlist()
		self.mock.add_error(FIRST, 500)
		self.assertEqual(self.lib.streamRefusal(self.url(MEDIA)), 500)
		_only_once(self, self.mock, FIRST)

	def test_the_playlist_a_master_leads_to(self):
		self.playlist(MASTER, MASTER_BODY)
		self.mock.add_error(MEDIA, 404)
		self.assertEqual(self.lib.streamRefusal(self.url(MASTER)), 404)
		self.assertEqual(self.asked(), [MASTER, MEDIA])

	def test_the_segment_behind_a_master(self):
		self.playlist(MASTER, MASTER_BODY)
		self.playlist()
		self.mock.add_error(FIRST, 500)
		self.assertEqual(self.lib.streamRefusal(self.url(MASTER)), 500)

	def test_a_file_played_as_it_is(self):
		self.mock.add_error(FILE, 404)
		self.assertEqual(self.lib.streamRefusal(self.url(FILE, "static=true&" + QUERY)), 404)

	def test_every_error_status_counts(self):
		for status in (400, 401, 403, 404, 410, 500, 502, 503):
			self.mock.add_error(MEDIA, status)
			self.assertEqual(self.lib.streamRefusal(self.url(MEDIA)), status)

	def test_an_error_behind_a_redirect(self):
		self.mock.add_redirect(MEDIA, "/elsewhere/main.m3u8?%s" % QUERY)
		self.mock.add_error("/elsewhere/main.m3u8", 403)
		self.assertEqual(self.lib.streamRefusal(self.url(MEDIA)), 403)


class TestAServerThatDoesNotSay(RefusalTestCase):
	"""None, never a refusal: a slow server is not one that refuses, and the
	player gets its own go at it."""

	def short_timeout(self, seconds=0.4):
		import src.DP_EmbyLibrary as library
		before = library.STREAM_CHECK_TIMEOUT
		library.STREAM_CHECK_TIMEOUT = seconds
		self.addCleanup(setattr, library, "STREAM_CHECK_TIMEOUT", before)

	def test_nobody_listens(self):
		probe = socket.socket()
		probe.bind(("127.0.0.1", 0))
		port = probe.getsockname()[1]
		probe.close()
		self.assertIsNone(self.lib.streamRefusal("http://127.0.0.1:%d%s?%s" % (port, MEDIA, QUERY)))

	def test_the_playlist_does_not_come_in_time(self):
		self.short_timeout()
		self.mock.add_raw(MEDIA, PLAYLIST_TYPE, MEDIA_BODY, delay=1.5)
		self.assertIsNone(self.lib.streamRefusal(self.url(MEDIA)))

	def test_the_segment_does_not_come_in_time(self):
		# the first segment of a conversion that is slow to start
		self.short_timeout()
		self.playlist()
		self.mock.add_raw(FIRST, "video/mp2t", "G" * 188, delay=1.5)
		self.assertIsNone(self.lib.streamRefusal(self.url(MEDIA)))

	def test_an_answer_that_is_no_playlist(self):
		self.mock.add_raw(MEDIA, "text/html", "<html>sign in</html>")
		self.assertIsNone(self.lib.streamRefusal(self.url(MEDIA)))
		self.assertEqual(self.asked(), [MEDIA])

	def test_a_playlist_that_lists_nothing(self):
		self.playlist(body="#EXTM3U\n#EXT-X-ENDLIST\n")
		self.assertIsNone(self.lib.streamRefusal(self.url(MEDIA)))

	def test_a_redirect_that_never_ends(self):
		self.mock.add_redirect(MEDIA, MEDIA + "?" + QUERY)
		self.assertIsNone(self.lib.streamRefusal(self.url(MEDIA)))
		self.assertLessEqual(len(self.mock.requests_for(MEDIA)), 5)

	def test_playlists_that_lead_to_playlists_without_end(self):
		self.playlist(MASTER, MASTER_BODY)
		self.playlist(MEDIA, "#EXTM3U\nmaster.m3u8?%s\n" % QUERY)
		self.assertIsNone(self.lib.streamRefusal(self.url(MASTER)))
		self.assertLessEqual(len(self.mock.requests), 3)

	def test_what_is_not_an_address_is_not_asked_for(self):
		for handed in ("", None, "/media/hdd/movie/film.mkv", "file:///media/hdd/film.ts"):
			self.assertIsNone(self.lib.streamRefusal(handed))
		self.assertEqual(self.mock.requests, [])


class TestOnJellyfinTheConversionIsLeftAlone(RefusalTestCase):
	"""Jellyfin keeps one conversion per User-Agent: a segment asked for with
	other headers than the player's started a second ffmpeg next to the
	player's (measured on 12.4, 2026-12-15). There the playlist is as far as
	the check goes; a file served as it is costs nothing and is asked for."""

	SERVER = "jellyfin"

	def test_no_segment_is_asked_for(self):
		self.playlist()
		self.mock.add_error(FIRST, 500)
		self.assertIs(self.lib.streamRefusal(self.url(MEDIA)), False)
		self.assertEqual(self.asked(), [MEDIA])

	def test_nor_behind_a_master_playlist(self):
		self.playlist(MASTER, MASTER_BODY)
		self.playlist()
		self.segment()
		self.assertIs(self.lib.streamRefusal(self.url(MASTER)), False)
		self.assertEqual(self.asked(), [MASTER, MEDIA])

	def test_a_playlist_it_refuses_is_a_refusal_all_the_same(self):
		self.mock.add_error(MEDIA, 401)
		self.assertEqual(self.lib.streamRefusal(self.url(MEDIA)), 401)

	def test_a_file_served_as_it_is_is_asked_for(self):
		self.mock.add_error(FILE, 404)
		self.assertEqual(self.lib.streamRefusal(self.url(FILE, "Static=true&" + QUERY)), 404)

	def test_a_stream_it_would_convert_is_not(self):
		self.mock.add_error("/Videos/7/stream.ts", 500)
		self.assertIsNone(self.lib.streamRefusal(self.url("/Videos/7/stream.ts", "VideoCodec=h264&" + QUERY)))
		self.assertEqual(self.mock.requests, [])


class TestAFileTheServerHangsUpOn(RefusalTestCase):
	"""Jellyfin 12.4 behind an HTTPS proxy, for a file it cannot open: it takes
	the request and closes the connection, every time, while it answers the
	headers of the same file (2026-12-16)."""
	SERVER = "jellyfin"

	def file(self):
		return self.lib.streamRefusal(self.url(FILE, "static=true&" + QUERY))

	def methods(self):
		return [(record["method"], record["path"]) for record in self.mock.requests]

	def test_is_told_apart(self):
		self.mock.add_hangup(FILE)
		self.assertEqual(self.file(), STREAM_CUT)
		self.assertEqual(self.methods(), [("GET", FILE), ("HEAD", FILE)])

	def test_a_reset_is_a_hang_up_too(self):
		self.mock.add_hangup(FILE, reset=True)
		self.assertEqual(self.file(), STREAM_CUT)

	def test_but_not_from_a_server_that_hangs_up_on_everything(self):
		self.mock.add_hangup(FILE, head=None)
		self.assertIsNone(self.file())

	def test_nor_from_one_that_does_not_know_the_file(self):
		for status in (400, 404, 405, 500, 503):
			self.mock.add_hangup(FILE, head=status)
			self.assertIsNone(self.file(), "HEAD answered %d" % status)

	def test_a_status_line_that_makes_no_sense_is_no_hang_up(self):
		self.mock.add_hangup(FILE, said=b"HTTP/1.1 whatever\r\n\r\n")
		self.assertIsNone(self.file())

	def test_nor_is_an_answer_that_is_not_http(self):
		# Python 2 takes it for HTTP/0.9, which had no status line
		self.mock.add_hangup(FILE, said=b"hello there\r\n\r\n")
		self.assertNotEqual(self.file(), STREAM_CUT)

	def test_however_this_python_spells_it(self):
		# 2.7.18 says it in words, the ones before it and Python 3 with ''
		library = sys.modules[type(self.lib).__module__]
		for line in ("", "No status line received - the server has closed the connection"):
			self.assertTrue(self.lib._hungUp(library.BadStatusLine(line)), repr(line))
		for other in (library.BadStatusLine("HTTP/1.1 whatever"), socket.timeout("timed out"), ValueError("boom")):
			self.assertFalse(self.lib._hungUp(other), repr(other))

	def test_both_requests_go_out_as_the_players_do(self):
		self.mock.add_hangup(FILE)
		self.file()
		for record in self.mock.requests:
			self.assertEqual(sorted(set(record["headers"]) - set(["host", "accept-encoding"])), [], record["method"])
			self.assertEqual(record["query"].get("ApiKey"), [TOKEN])

	def test_a_file_that_is_served_is_asked_for_once(self):
		self.mock.add_raw(FILE, "video/x-matroska", "x" * 4096)
		self.assertIs(self.file(), False)
		self.assertEqual(self.methods(), [("GET", FILE)])

	def test_a_playlist_it_hangs_up_on_says_nothing(self):
		self.mock.add_hangup(MEDIA)
		self.assertIsNone(self.lib.streamRefusal(self.url(MEDIA)))


class TestOnEmbyAFileItHangsUpOnIsTheSame(TestAFileTheServerHangsUpOn):
	SERVER = "emby"


class TestTheFileBehindAConversionOnJellyfin(RefusalTestCase):
	"""Jellyfin serves the playlists of a file it cannot open, and no segment
	can be asked for without a second conversion: the file itself is."""
	SERVER = "jellyfin"

	def setUp(self):
		RefusalTestCase.setUp(self)
		self.playlist()
		self.segment()

	def check(self):
		return self.lib.streamRefusal(self.url(MEDIA), self.url(FILE, "static=true&" + QUERY))

	def test_one_it_hangs_up_on(self):
		self.mock.add_hangup(FILE)
		self.assertEqual(self.check(), STREAM_CUT)
		self.assertEqual(self.mock.requests_for(FIRST), [], "a segment was asked for")

	def test_one_it_answers_500_for(self):
		self.mock.add_error(FILE, 500)
		self.assertEqual(self.check(), 500)

	def test_one_it_serves(self):
		self.mock.add_raw(FILE, "video/x-matroska", "x")
		self.assertIs(self.check(), False)
		self.assertEqual(self.asked(), [MEDIA, FILE])

	def test_only_its_first_byte_is_asked_for(self):
		self.mock.add_raw(FILE, "video/x-matroska", "x")
		self.check()
		headers = self.mock.requests_for(FILE)[0]["headers"]
		self.assertEqual(headers.get("range"), "bytes=0-0")
		self.assertEqual(sorted(set(headers) - set(["host", "accept-encoding", "range"])), [])

	def test_any_other_answer_says_nothing_about_the_conversion(self):
		# a proxy or a policy may keep the file to itself and the conversion
		# play all the same
		for status in (400, 401, 403, 404, 405, 416, 429, 502, 503, 504):
			self.mock.add_error(FILE, status)
			self.assertIs(self.check(), False, "the file answered %d" % status)

	def test_one_that_takes_too_long_is_asked_about_again(self):
		import src.DP_EmbyLibrary as library
		saved = library.STREAM_CHECK_TIMEOUT
		library.STREAM_CHECK_TIMEOUT = 0.4
		self.addCleanup(setattr, library, "STREAM_CHECK_TIMEOUT", saved)
		self.mock.add_raw(FILE, "video/x-matroska", "x", delay=1.5)
		self.assertIsNone(self.check())

	def test_a_playlist_it_refuses_is_the_answer(self):
		self.mock.add_error(MEDIA, 401)
		self.mock.add_raw(FILE, "video/x-matroska", "x")
		self.assertEqual(self.check(), 401)
		self.assertEqual(self.mock.requests_for(FILE), [])

	def test_with_no_file_to_ask_for_it_is_as_before(self):
		self.assertIs(self.lib.streamRefusal(self.url(MEDIA), ""), False)
		self.assertEqual(self.asked(), [MEDIA])


class TestOnEmbyTheSegmentIsEnough(RefusalTestCase):
	def test_the_file_is_not_asked_for(self):
		self.playlist()
		self.segment()
		self.mock.add_hangup(FILE)
		self.assertIs(self.lib.streamRefusal(self.url(MEDIA), self.url(FILE, "static=true&" + QUERY)), False)
		self.assertEqual(self.asked(), [MEDIA, FIRST])


class TestWhichFileIsHandedOver(unittest.TestCase):
	"""playLibraryMedia names the original file of a converted playback, and
	only when the server says that it is one plain file."""

	PLAIN = {"VideoType": "VideoFile", "Protocol": "File"}

	def handed(self, mode, **changes):
		mock = MockEmby().start()
		self.addCleanup(mock.stop)
		lib = helpers.make_emby_instance(mock, serverType="jellyfin")
		lib.g_accessToken = TOKEN
		source = dict({"Id": "s1", "Container": "mkv", "MediaStreams": []}, **dict(self.PLAIN, **changes))
		lib.streams = {"_item": {"Id": "7", "MediaSources": [source]}, "sourceIds": ["s1"], "videoData": {}}
		lib.g_selectedMediaIndex = 0
		lib.g_transcode = "true" if mode == "transcoded" else "false"
		lib._audioOnlyPlan = lambda extra=False: ("h264", "1") if mode == "copied" else None
		lib.transcode = lambda myId, url: "http://server.example/Videos/7/main.m3u8"
		lib.audioOnlyTranscode = lambda myId, plan: "http://server.example/Videos/7/main.m3u8"
		return lib.playLibraryMedia("7", "http://server.example/Videos/7/stream?static=true&MediaSourceId=s1", isExtraData=mode == "extra")["originalUrl"]

	def test_for_what_the_server_converts(self):
		for mode in ("transcoded", "copied"):
			url = self.handed(mode)
			self.assertTrue(url.startswith("http://server.example/Videos/7/stream?static=true&MediaSourceId=s1&"), url)
			self.assertIn("ApiKey=" + TOKEN, url)

	def test_of_the_version_that_is_converted(self):
		# the way the player goes: the options of the title, the version of the
		# picked row, the address of that same row
		mock = MockEmby().start()
		self.addCleanup(mock.stop)
		lib = helpers.make_emby_instance(mock, serverType="jellyfin")
		lib.g_accessToken = TOKEN
		lib.g_currentUserId = "u1"
		sources = [dict(self.PLAIN, Id=name, Name=name, Path="/films/%s.mkv" % name, Container="mkv", MediaStreams=[]) for name in ("first", "second")]
		lib.getMetadata = lambda *a, **k: None
		lib.getJson = lambda *a, **k: {"Id": "7", "Name": "Two of them", "Type": "Movie", "MediaSources": sources}
		converted = []
		lib.transcode = lambda myId, url: converted.append(lib.g_currentMediaSourceId) or "http://server.example/Videos/7/main.m3u8"
		lib.g_transcode = "true"
		lib._audioOnlyPlan = lambda extra=False: None
		_count, options, address = lib.getMediaOptionsToPlay("7", lib.g_address, False, myType="Video")
		self.assertEqual(len(options), 2)
		for row in options:
			lib.setSelectedVersion(row[7])
			url = lib.playLibraryMedia("7", lib.mediaType({"key": row[0], "file": row[1]}, address))["originalUrl"]
			self.assertIn("MediaSourceId=%s&" % converted[-1], url)
		self.assertEqual(sorted(converted), ["first", "second"])

	def test_not_for_what_is_played_as_it_is(self):
		self.assertEqual(self.handed("direct"), "")
		self.assertEqual(self.handed("extra"), "")

	def test_not_for_a_disc_folder_or_an_image(self):
		for kind in ("BluRay", "Dvd", "Iso", "HdDvd", "", None):
			self.assertEqual(self.handed("transcoded", VideoType=kind), "", repr(kind))

	def test_not_for_a_source_that_is_not_on_the_server(self):
		for protocol in ("Http", "Rtsp", "", None):
			self.assertEqual(self.handed("transcoded", Protocol=protocol), "", repr(protocol))


class TestBeforeTheServerIsKnownItIsTreatedAsJellyfin(TestOnJellyfinTheConversionIsLeftAlone):
	SERVER = "auto"


class TestOnEmbyAConvertedStreamIsAskedFor(RefusalTestCase):
	def test_a_stream_that_is_neither_playlist_nor_file(self):
		self.mock.add_error("/Videos/7/stream.ts", 500)
		self.assertEqual(self.lib.streamRefusal(self.url("/Videos/7/stream.ts", "VideoCodec=h264&" + QUERY)), 500)


# ---------------------------------------------------------------------------
# the player's guard
# ---------------------------------------------------------------------------
HANDLERS = ("startStreamGuard", "checkStream", "onStreamChecked")
CONSTANTS = ("STREAM_GUARD_MS", "STREAM_GUARD_TRIES", "STREAM_GUARD_REFUSALS")


def _player_source():
	with open(PLAYER, "rb") as handle:
		return handle.read()


def _compile_from_player(names, namespace, constants=()):
	"""names of DP_Player as plain functions compiled against the stand-ins in
	namespace plus the module's own constants, and the class attributes the
	real class sets to a literal."""
	tree = ast.parse(_player_source(), filename=PLAYER)
	scope = dict(namespace)
	for node in tree.body:
		if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
				and node.targets[0].id in constants:
			scope[node.targets[0].id] = ast.literal_eval(node.value)
	classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DP_Player"]
	if not classes:
		raise AssertionError("class DP_Player not found in DP_Player.py")
	found, attributes = {}, {}
	for node in classes[0].body:
		if isinstance(node, ast.FunctionDef) and node.name in names:
			if sys.version_info >= (3, 8):
				module = ast.Module(body=[node], type_ignores=[])
			else:
				module = ast.Module(body=[node])
			exec(compile(module, PLAYER, "exec"), scope)
			found[node.name] = scope[node.name]
		elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
			try:
				attributes[node.targets[0].id] = ast.literal_eval(node.value)
			except ValueError:
				pass
	missing = [name for name in tuple(names) + tuple(constants) if name not in found and name not in scope]
	if missing:
		raise AssertionError("DP_Player has no %s" % ", ".join(missing))
	return found, attributes, scope


def _method_source(name):
	"""The text of DP_Player.<name>, up to the next method."""
	text = _player_source().decode("utf-8")
	match = re.search(r"\n\tdef %s\(.*?(?=\n\tdef )" % re.escape(name), text, re.S)
	if not match:
		raise AssertionError("DP_Player has no %s" % name)
	return match.group(0)


class _MessageBox(object):
	TYPE_INFO = "info"


class _Timer(object):
	"""eTimer: what was asked of it, and fire() for the time going by."""

	def __init__(self):
		self.callback = []
		self.started = []  # (milliseconds, single shot)
		self.stopped = 0

	def start(self, ms, singleShot=False):
		self.started.append((ms, singleShot))

	def stop(self):
		self.stopped += 1

	def fire(self):
		for callback in list(self.callback):
			callback()


class _Library(object):

	def __init__(self):
		self.asked = []
		self.originals = []

	def streamRefusal(self, url, originalUrl):
		self.asked.append(url)
		self.originals.append(originalUrl)
		return "the answer"


HANDED = "http://server.example/Videos/7/main.m3u8?api_key=k&ApiKey=k"


class _GuardTest(unittest.TestCase):

	def setUp(self):
		self.shown = []  # (text, timeout) of every message box queued
		self.timers = []
		self.threads = []  # (work, onDone) handed to runInThread, not run yet
		self.left = []
		self.logged = []
		test = self

		class _Notifications(object):

			@staticmethod
			def AddNotification(screen, text, type=None, timeout=None):
				test.assertIs(screen, _MessageBox)
				test.assertEqual(type, _MessageBox.TYPE_INFO)
				test.shown.append((text, timeout))

		def _eTimer():
			test.timers.append(_Timer())
			return test.timers[-1]

		def _printl(text, parent=None, dmode="U", *args, **kwargs):
			if dmode in ("W", "E"):
				test.logged.append(str(text))

		handlers, attributes, scope = _compile_from_player(HANDLERS, {
			"Notifications": _Notifications,
			"MessageBox": _MessageBox,
			"eTimer": _eTimer,
			"runInThread": lambda work, onDone, screen=None: test.threads.append((work, onDone)),
			"printl": _printl,
			"STREAM_CUT": STREAM_CUT,
			"_": lambda text: text,
		}, CONSTANTS)
		self.ms, self.tries, self.refusals = (scope[name] for name in CONSTANTS)

		def leavePlayer(player):
			# what the real one comes down to: the stop report is written
			# while the player still knows what happened, then the guard goes
			test.left.append((player.transcodingSession, player.streamRefused))
			player.streamGuard = None

		members = dict(attributes, leavePlayer=leavePlayer)
		members.update(handlers)
		self.player = type("_Player", (object,), members)()
		self.player.plexInstance = _Library()
		self.player.transcodingSession = "playback-1"
		self.player.url = HANDED
		self.player.execing = True

	@property
	def timer(self):
		return self.timers[-1]

	def the_server_answers(self, status, error=None):
		"""The timer fires, the worker thread asks, the answer comes back."""
		before = len(self.threads)
		self.timer.fire()
		self.assertEqual(len(self.threads), before + 1, "the timer did not ask the server")
		work, onDone = self.threads[-1]
		self.assertEqual(work(), "the answer")
		onDone(status, error)

	def armed(self):
		"""How many times the guard's timer was set going."""
		return sum(len(timer.started) for timer in self.timers)

	def assertNothingHappened(self):
		self.assertEqual(self.shown, [])
		self.assertEqual(self.left, [])
		self.assertFalse(self.player.streamRefused)

	def assertStoppedWith(self, status):
		self.assertEqual(len(self.shown), 1, "expected one message, got %d" % len(self.shown))
		text, timeout = self.shown[0]
		self.assertIn("HTTP %s" % status, text)
		self.assertIn("playback was stopped", text)
		self.assertEqual(timeout, 20)
		self.assertEqual(self.left, [("playback-1", True)])


class TestTheGuardAsks(_GuardTest):

	def test_the_constants_are_what_the_docs_say(self):
		self.assertEqual((self.ms, self.tries, self.refusals), (4000, 3, 2))

	def test_one_single_shot_timer_a_few_seconds_in(self):
		self.player.startStreamGuard()
		self.assertEqual(len(self.timers), 1)
		self.assertEqual(self.timer.started, [(self.ms, True)])
		self.assertEqual(self.timer.callback, [self.player.checkStream])
		self.assertEqual(self.threads, [], "the server was asked on the main loop")

	def test_it_asks_in_a_worker_for_the_address_handed_to_the_player(self):
		self.player.startStreamGuard()
		self.timer.fire()
		self.assertEqual(len(self.threads), 1)
		self.assertEqual(self.player.plexInstance.asked, [], "the server was asked on the main loop")
		self.threads[0][0]()
		self.assertEqual(self.player.plexInstance.asked, [HANDED])

	def test_with_the_original_file_when_there_is_one(self):
		self.player.originalUrl = "http://server.example/Videos/7/stream?static=true"
		self.player.startStreamGuard()
		self.the_server_answers(False)
		self.assertEqual(self.player.plexInstance.originals, ["http://server.example/Videos/7/stream?static=true"])

	def test_and_with_none_when_there_is_not(self):
		self.player.startStreamGuard()
		self.the_server_answers(False)
		self.assertEqual(self.player.plexInstance.originals, [""])

	def test_a_new_start_stops_the_timer_of_the_one_before(self):
		self.player.startStreamGuard()
		first = self.timer
		self.player.startStreamGuard()
		self.assertEqual(first.stopped, 1)
		self.assertEqual(len(self.timers), 2)

	def test_a_new_start_forgets_the_refusal_of_the_one_before(self):
		self.player.startStreamGuard()
		self.the_server_answers(401)
		self.player.streamRefused = True
		self.player.startStreamGuard()
		self.assertFalse(self.player.streamRefused)
		self.the_server_answers(401)
		self.assertEqual(self.shown, [], "one refusal of this start, and it stopped")

	def test_a_file_on_the_box_is_not_asked_about(self):
		for local in ("/media/hdd/movie/film.mkv", "/media/net/films/film.ts"):
			self.player.url = local
			self.player.startStreamGuard()
			self.assertIsNone(self.player.streamGuard)
		self.assertEqual(self.timers, [])


class TestTheGuardActs(_GuardTest):

	def setUp(self):
		_GuardTest.setUp(self)
		self.player.startStreamGuard()

	def tearDown(self):
		self.assertEqual([line for line in self.logged if "stopping" not in line], [])

	def test_a_stream_that_is_served_ends_the_guard(self):
		self.the_server_answers(False)
		self.assertNothingHappened()
		self.assertIsNone(self.player.streamGuard)
		self.assertEqual(self.armed(), 1, "it went on asking about a stream that is served")

	def test_one_refusal_is_not_enough(self):
		self.the_server_answers(500)
		self.assertNothingHappened()
		self.assertEqual(self.timer.started, [(self.ms, True), (self.ms, True)])

	def test_two_refusals_running_stop_the_playback_with_a_message(self):
		self.the_server_answers(500)
		self.the_server_answers(500)
		self.assertStoppedWith(500)
		self.assertEqual(self.logged, ["the server answers the player with HTTP 500: stopping"])

	def test_the_message_names_the_status_of_the_last_answer(self):
		self.the_server_answers(500)
		self.the_server_answers(401)
		self.assertStoppedWith(401)

	def test_the_message_says_what_to_try_and_nothing_about_the_address(self):
		self.the_server_answers(401)
		self.the_server_answers(401)
		text = self.shown[0][0]
		self.assertIn("Try another playback type for this server.", text)
		for part in ("server.example", "api_key", "ApiKey", "http://", "main.m3u8"):
			self.assertNotIn(part, text)

	def test_a_refusal_then_served_is_no_refusal(self):
		self.the_server_answers(500)
		self.the_server_answers(False)
		self.assertNothingHappened()
		self.assertIsNone(self.player.streamGuard)
		self.assertEqual(self.player.streamGuardRefusals, 0, "the stop report would take the title for a refused one")

	def test_the_refusals_must_come_running(self):
		self.the_server_answers(500)
		self.the_server_answers(None)
		self.the_server_answers(500)
		self.assertNothingHappened()

	def test_no_answer_is_asked_again_a_few_times_and_then_left(self):
		for _attempt in range(self.tries):
			self.the_server_answers(None)
		self.assertNothingHappened()
		self.assertEqual(self.armed(), self.tries, "it goes on asking a server that does not say")

	def test_a_failed_request_is_no_answer(self):
		self.the_server_answers(None, error=Exception("boom"))
		self.the_server_answers(500, error=Exception("boom"))
		self.the_server_answers(500, error=Exception("boom"))
		self.assertNothingHappened()

	def test_what_is_no_error_status_stops_nothing(self):
		for odd in (True, 200, 206, 302, 399, "nonsense", [], 0):
			_GuardTest.setUp(self)
			self.player.startStreamGuard()
			self.the_server_answers(odd)
			self.the_server_answers(odd)
			self.assertNothingHappened()

	def test_a_dialog_of_ours_on_top_holds_the_stop_until_it_is_gone(self):
		self.the_server_answers(500)
		self.player.execing = False
		self.the_server_answers(500)
		self.the_server_answers(500)
		self.assertNothingHappened()
		self.player.execing = True
		self.the_server_answers(500)
		self.assertStoppedWith(500)

	def test_a_server_that_hangs_up_twice_stops_the_playback_too(self):
		self.the_server_answers(STREAM_CUT)
		self.assertNothingHappened()
		self.the_server_answers(STREAM_CUT)
		self.assertEqual(self.left, [("playback-1", True)])
		self.assertEqual(self.logged, ["the server hangs up instead of sending the file: stopping"])
		self.assertEqual(len(self.shown), 1)
		text, timeout = self.shown[0]
		self.assertEqual(timeout, 20)
		self.assertIn("The server closed the connection instead of sending the video", text)
		for part in ("HTTP", "%s", "cut", "server.example"):
			self.assertNotIn(part, text)

	def test_one_hang_up_and_then_the_file_is_nothing(self):
		self.the_server_answers(STREAM_CUT)
		self.the_server_answers(False)
		self.assertNothingHappened()
		self.assertEqual(self.player.streamGuardRefusals, 0)

	def test_a_hang_up_and_an_error_are_two_refusals(self):
		self.the_server_answers(STREAM_CUT)
		self.the_server_answers(500)
		self.assertStoppedWith(500)

	def test_a_hang_up_out_of_a_request_that_blew_up_is_no_answer(self):
		self.the_server_answers(STREAM_CUT, error=Exception("boom"))
		self.the_server_answers(STREAM_CUT, error=Exception("boom"))
		self.assertNothingHappened()

	def test_the_stop_report_is_told_before_the_player_leaves(self):
		# leavePlayer writes the stop report: by then it must know
		self.the_server_answers(404)
		self.the_server_answers(404)
		self.assertEqual(self.left, [("playback-1", True)])

	def test_an_answer_about_another_title_is_dropped(self):
		self.timer.fire()
		work, onDone = self.threads[-1]
		self.player.transcodingSession = "playback-2"
		onDone(500, None)
		onDone(500, None)
		self.assertNothingHappened()
		self.assertEqual(self.armed(), 1)

	def test_an_answer_after_the_player_left_is_dropped(self):
		self.the_server_answers(500)
		self.timer.fire()
		work, onDone = self.threads[-1]
		self.player.streamGuard = None  # what leavePlayerConfirmed leaves
		onDone(500, None)
		self.assertNothingHappened()

	def test_it_stops_once(self):
		self.the_server_answers(500)
		self.timer.fire()
		work, onDone = self.threads[-1]
		onDone(500, None)
		onDone(500, None)  # a second answer straggling in
		self.assertEqual(len(self.shown), 1)
		self.assertEqual(len(self.left), 1)


class TestTheGuardIsWiredIn(unittest.TestCase):
	"""play(), setPlayerData() and leavePlayerConfirmed() are too entangled
	with enigma2 to run offline: what they must say is checked in the text."""

	def test_play_starts_it_once_after_the_start_report_and_not_for_extras(self):
		body = _method_source("play")
		self.assertEqual(body.count("startStreamGuard("), 1)
		self.assertLess(body.index("reportPlaybackStart("), body.index("startStreamGuard("))
		guarded = body.split("if not self.isExtraData:", 1)[1]
		block = guarded.split("\n\n")[0]
		self.assertIn("\n\t\t\tself.startStreamGuard()\n", block + "\n")

	def test_whatever_the_playback_type(self):
		# it sits next to the copy guard, not inside its condition
		body = _method_source("play")
		self.assertIn("\t\t\t\tself.startCopyGuard()\n\t\t\tself.startStreamGuard()\n", body)

	def test_leaving_the_player_stops_it(self):
		body = _method_source("leavePlayerConfirmed")
		self.assertIn("\t\tif self.streamGuard is not None:\n\t\t\tself.streamGuard.stop()\n\t\t\tself.streamGuard = None\n", body)
		self.assertLess(body.index("self.handleProgress("), body.index("self.streamGuard = None"),
			"the stop report is written after the guard forgot")

	def test_the_start_report_and_the_held_reports_say_the_same_position(self):
		# worked out per title, before the guard that holds them there
		body = _method_source("play")
		self.assertEqual(body.count("self.startedAtMs = startMs"), 1)
		self.assertLess(body.index("startMs = int((self.resumeStamp or 0) * 1000) if self.resume else 0"), body.index("self.startedAtMs = startMs"))
		self.assertLess(body.index("self.startedAtMs = startMs"), body.index("self.startStreamGuard()"))
		self.assertIn("library.reportPlaybackStart(itemId, startMs, ", body)

	def test_the_position_the_title_came_with_is_kept_per_title(self):
		body = _method_source("setPlayerData")
		self.assertIn("self.positionBeforeMs = int(self.playbackData['resumeStamp'])", body)

	def test_the_message_is_one_literal_for_the_catalogue(self):
		body = _method_source("onStreamChecked")
		self.assertEqual(len(re.findall(r"_\(\"The server answered with an error \(HTTP %s\) instead of the video", body)), 1)
		self.assertIn("\") % str(status)\n", body)
		self.assertEqual(len(re.findall(r"_\(\"The server closed the connection instead of sending the video[^\"]*\"\)\n", body)), 1)

	def test_the_original_file_is_taken_per_title(self):
		# and a title that has none must not keep the one before
		body = _method_source("setPlayerData")
		self.assertIn("self.originalUrl = str(self.playbackData.get('originalUrl') or \"\")", body)


# ---------------------------------------------------------------------------
# the progress reports while nobody knows yet whether anything is being shown
class _Label(object):

	def __init__(self):
		self.text = None
		self.hidden = False

	def setText(self, text):
		self.text = text

	def hide(self):
		self.hidden = True


class _ProgressReports(object):
	"""sessionReports: each report goes out as it is handed in."""

	def sendProgress(self, playback, report):
		report()
		return True


class _ProgressLibrary(_Library):

	def __init__(self):
		_Library.__init__(self)
		self.progress = []

	def reportProgress(self, itemId, positionMs, isPaused, sourceId, playback):
		self.progress.append((positionMs, isPaused))


class TestTheProgressReports(_GuardTest):
	"""The clock of the plugin counts in front of a black screen too, and a few
	seconds of it are enough for a server to mark a short title as played (a
	title of 120 s at second 10, Emby 4.10 and Jellyfin 12.4, 2026-12-15). The
	stop report that puts things right comes too late for that."""

	def setUp(self):
		_GuardTest.setUp(self)
		test = self

		def _printl(text, parent=None, dmode="U", *args, **kwargs):
			if dmode in ("W", "E"):
				test.logged.append(str(text))

		found, _attributes, _scope = _compile_from_player(("updateTimeline",), {
			"sessionReports": _ProgressReports(),
			"printl": _printl,
			"time": lambda: 0,
			"localtime": lambda seconds=0: seconds,
			"strftime": lambda form, when: "ends at %s" % when,
		})
		self.label = _Label()
		self.clock = 0
		members = dict(found)
		members.update(
			getPlaybackPosition=lambda player: test.clock,
			getMediaDuration=lambda player: 120,
			__getitem__=lambda player, name: {"endingTime": test.label}[name])
		self.player.__class__ = type("_ReportingPlayer", (self.player.__class__,), members)
		self.player.plexInstance = _ProgressLibrary()
		self.player.id, self.player.mediaSourceId = "7", "source-7"
		self.player.multiUserServer = True
		self.player.calculateEndingTime = True
		self.player.SEEK_STATE_PAUSE, self.player.SEEK_STATE_PLAY = "paused", "playing"
		self.player.seekstate = "playing"

	def tick(self, clock):
		"""The ticker fires with the plugin's clock at clock seconds. -> the
		(position, paused) that went out"""
		before = len(self.player.plexInstance.progress)
		self.clock = clock
		self.assertTrue(self.player.updateTimeline(), "updateTimeline gave up")
		self.assertEqual(len(self.player.plexInstance.progress), before + 1,
			"the report did not go out: it is what keeps the session alive")
		return self.player.plexInstance.progress[-1]

	def test_until_the_server_says_they_stay_where_the_playback_started(self):
		self.player.startStreamGuard()
		self.assertEqual(self.tick(5), (0, False))
		self.assertEqual(self.tick(10), (0, False))

	def test_on_a_resume_that_is_the_resume_point(self):
		self.player.startedAtMs = 327000
		self.player.startStreamGuard()
		self.assertEqual(self.tick(5), (327000, False))

	def test_once_served_they_say_where_the_playback_is(self):
		self.player.startStreamGuard()
		self.the_server_answers(False)
		self.assertEqual(self.tick(5), (5000, False))

	def test_one_refusal_does_not_let_them_go(self):
		self.player.startStreamGuard()
		self.the_server_answers(500)
		self.assertEqual(self.tick(5), (0, False))

	def test_nor_the_refusal_that_stops_the_playback(self):
		self.player.startStreamGuard()
		self.the_server_answers(500)
		self.the_server_answers(500)
		self.assertStoppedWith(500)
		self.assertEqual(self.tick(10), (0, False))

	def test_a_refusal_then_served_lets_them_go(self):
		self.player.startStreamGuard()
		self.the_server_answers(500)
		self.the_server_answers(False)
		self.assertEqual(self.tick(10), (10000, False))

	def test_a_server_that_never_says_does_not_hold_them_for_good(self):
		self.player.startStreamGuard()
		for _attempt in range(self.tries - 1):
			self.the_server_answers(None)
			self.assertEqual(self.tick(10), (0, False))
		self.the_server_answers(None)
		self.assertEqual(self.tick(15), (15000, False))

	def test_nor_do_requests_that_fail(self):
		self.player.startStreamGuard()
		for _attempt in range(self.tries):
			self.the_server_answers(None, error=Exception("boom"))
		self.assertEqual(self.tick(15), (15000, False))

	def test_a_pause_meanwhile_is_told_all_the_same(self):
		self.player.startStreamGuard()
		self.player.seekstate = "paused"
		self.assertEqual(self.tick(3), (0, True))

	def test_the_ending_time_on_the_screen_does_not_wait(self):
		self.player.startStreamGuard()
		self.tick(5)
		self.assertEqual(self.label.text, "ends at 115")

	def test_a_file_on_the_box_is_never_held(self):
		self.player.url = "/hdd/movie/a.mkv"
		self.player.startStreamGuard()
		self.assertEqual(self.tick(5), (5000, False))

	def test_nor_a_player_put_back_over_a_playing_title(self):
		# it never goes through play(): no guard, no verdict to wait for
		self.assertEqual(self.tick(2000), (2000000, False))

	def test_the_next_title_starts_held_again(self):
		self.player.startStreamGuard()
		self.the_server_answers(False)
		self.assertEqual(self.tick(60), (60000, False))
		self.player.startStreamGuard()
		self.assertEqual(self.tick(5), (0, False))

	def test_a_file_on_the_box_after_a_title_that_was_held(self):
		self.player.startStreamGuard()
		self.player.url = "/hdd/movie/a.mkv"
		self.player.startStreamGuard()
		self.assertEqual(self.tick(5), (5000, False))


# ---------------------------------------------------------------------------
# the stop report of a playback that showed nothing
# ---------------------------------------------------------------------------
class _Reports(object):
	"""sessionReports: what is queued runs when the test says so."""

	def __init__(self):
		self.queued = []
		self.closed = []

	def close(self, playback):
		self.closed.append(playback)

	def send(self, report):
		self.queued.append(report)

	def run(self):
		for report in self.queued:
			report()


class _ReportingLibrary(object):

	def __init__(self):
		self.stopped = []
		self.watched = []

	def reportStopped(self, itemId, positionMs, sourceId, playback):
		self.stopped.append((itemId, positionMs, sourceId, playback))

	def markWatched(self, itemId):
		self.watched.append(itemId)


class TestTheStopReport(unittest.TestCase):
	"""The plugin's clock counts whether or not anything is decoded. Left to
	it, a title the server refused came out of a black screen with a resume
	point a few seconds in - or lost the one it had."""

	def player(self, clock, duration, cameWithMs, resumeStamp, refused, refusals=0):
		self.reports = _Reports()
		self.logged = []
		test = self

		def _printl(text, parent=None, dmode="U", *args, **kwargs):
			test.logged.append(str(text))

		found, attributes, scope = _compile_from_player(("handleProgress",), {
			"sessionReports": self.reports,
			"printl": _printl,
		})
		members = dict(attributes)
		members.update(found)
		members.update(getPlaybackPosition=lambda player: clock, getMediaDuration=lambda player: duration)
		player = type("_Player", (object,), members)()
		player.plexInstance = _ReportingLibrary()
		player.transcodingSession = "playback-1"
		player.id, player.mediaSourceId = "7", "source-7"
		player.timelineWatcher = None
		player.resumeStamp = resumeStamp
		player.positionBeforeMs = cameWithMs
		player.streamRefused = refused
		player.streamGuardRefusals = refusals
		return player

	def stop(self, player):
		player.handleProgress()
		self.reports.run()
		self.assertEqual([line for line in self.logged if "no progress data" in line], [],
			"handleProgress blew up and swallowed it")
		self.assertEqual(len(player.plexInstance.stopped), 1)
		itemId, positionMs, sourceId, playback = player.plexInstance.stopped[0]
		self.assertEqual((itemId, sourceId, playback), ("7", "source-7", "playback-1"))
		return positionMs

	def test_a_refused_title_that_was_never_started_stays_at_zero(self):
		player = self.player(clock=9, duration=6000, cameWithMs=0, resumeStamp=0, refused=True)
		self.assertEqual(self.stop(player), 0)

	def test_a_refused_title_keeps_the_resume_point_it_came_with(self):
		player = self.player(clock=9, duration=6000, cameWithMs=327000, resumeStamp=327, refused=True)
		self.assertEqual(self.stop(player), 327000)

	def test_also_when_nothing_else_remembers_that_point(self):
		player = self.player(clock=9, duration=6000, cameWithMs=327000, resumeStamp=None, refused=True)
		self.assertEqual(self.stop(player), 327000)

	def test_a_refused_title_does_not_move_forward_with_the_clock(self):
		player = self.player(clock=46, duration=360, cameWithMs=0, resumeStamp=None, refused=True)
		self.assertEqual(self.stop(player), 0)

	def test_a_refused_short_clip_is_not_marked_watched(self):
		player = self.player(clock=9, duration=8, cameWithMs=0, resumeStamp=None, refused=True)
		self.stop(player)
		self.assertEqual(player.plexInstance.watched, [])

	def test_leaving_the_black_screen_before_the_second_refusal_is_the_same(self):
		player = self.player(clock=8, duration=120, cameWithMs=0, resumeStamp=None, refused=False, refusals=1)
		self.assertEqual(self.stop(player), 0)

	def test_and_marks_no_short_clip_watched_either(self):
		player = self.player(clock=8, duration=8, cameWithMs=0, resumeStamp=None, refused=False, refusals=1)
		self.stop(player)
		self.assertEqual(player.plexInstance.watched, [])

	def test_a_title_that_played_reports_where_it_was_as_before(self):
		player = self.player(clock=46, duration=6000, cameWithMs=0, resumeStamp=None, refused=False)
		self.assertEqual(self.stop(player), 46000)

	def test_and_is_marked_watched_at_its_end_as_before(self):
		player = self.player(clock=5900, duration=6000, cameWithMs=0, resumeStamp=None, refused=False)
		self.assertEqual(self.stop(player), 5900000)
		self.assertEqual(player.plexInstance.watched, ["7"])


if __name__ == "__main__":
	unittest.main()
