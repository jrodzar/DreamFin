# -*- coding: utf-8 -*-
"""A text subtitle picked for a title, in Streamed playback: the player is
handed the track as a SubRip file of its own, next to the original file.

The image's player (servicemp3) takes everything after "&suburi=" in the
address as the address of a subtitle file, and both servers serve any text
track - ASS or SubRip, inside the file or next to it - as
/Videos/<id>/<source>/Subtitles/<Index>/Stream.srt, without a token and with
every cue on its time (measured on Emby 4.10 and Jellyfin, 2026-12-12). That
is the only way an ASS track reaches the screen on OpenATV 7.6 and 8.0, which
no longer list them for a title played from an address.

What these tests pin is the address - when a subtitle file is added to it, for
which track, and that without a pick it stays exactly what it was - and what
the player does with such a title: it switches nothing off as it starts, and
a few seconds in it switches the file on unless the image already has.

The server is asked for the file first, the way the player will ask: handed
the address of a file the server refuses, the image plays the film all the
same and shows the film's own default text track - another subtitle than the
one picked (seen on OpenATV 7.0, 2026-12-13). Such a title plays without a
subtitle file. A server that is merely slow is not taken for one that refuses:
the first request for a track makes it read the track out of the film (10 s
for a 7 GB film, measured).

And the dialog behind the TEXT key, where the pick is made: its first row
takes the pick back, the cursor starts on the track that is picked, and its
hint says where a pick counts, and its window is headed by the plugin where
the image would head it with its own "Choice Box".

DP_Player and DP_View cannot be imported offline, so their handlers are
compiled from the source and run against stand-ins, as
tests/test_dts_to_ac3.py does.
"""
from __future__ import absolute_import

import ast
import os
import sys
import unittest

from tests import helpers
from tests.test_dts_to_ac3 import (AUTH_PATH, DtsTestCase, DIRECT, MOVIE_ID, OTHER_ID, PLAYER, PO, SRC,
	_audio, _player_source, _po_entries, _source, _TEXT_TYPES, _Timer, _title, _video)

helpers.setup_environment()

from src import DP_EmbyLibrary  # noqa: E402
from src.DP_EmbyLibrary import EXTERNAL_SUBTITLE_MARKER  # noqa: E402

# what the server answers for a text track asked for as a SubRip file
SRT = "1\n00:00:05,005 --> 00:00:09,005\nsubtitle 00:05\n"


def _text(index, codec, title, language="spa", flag=True, external=False):
	stream = {"Type": "Subtitle", "Codec": codec, "Index": index, "Language": language,
		"DisplayTitle": title, "IsDefault": False, "IsForced": False, "IsExternal": external}
	if flag is not None:
		stream["IsTextSubtitleStream"] = flag
	return stream


def emby_title(itemId=MOVIE_ID):
	"""Emby's order: video, audio, then the subtitle tracks."""
	return _title(itemId, _source("src-0", [
		_video("h264"),
		_audio(1, "ac3", "Spanish AC3 5.1", default=True, language="spa"),
		_text(2, "ass", "Spanish (ASS)"),
		_text(3, "subrip", "Catalan (SUBRIP)", language="cat"),
		_text(4, "pgssub", "English (PGSSUB)", language="eng", flag=False)], defaultAudio=1))


def jellyfin_title(itemId=MOVIE_ID):
	"""Jellyfin lists the files that sit next to the video FIRST: Index 0."""
	return _title(itemId, _source("src-0", [
		_text(0, "subrip", "Catalan - SUBRIP - External", language="cat", external=True),
		_text(1, "ass", "English - ASS - External", language="eng", external=True),
		_video("h264", index=2),
		_audio(3, "ac3", "Spanish AC3 5.1", default=True, language="spa")], defaultAudio=3))


class SubtitleTestCase(DtsTestCase):

	OPTION = False  # 'Convert DTS audio to AC3' off unless a test says so

	def setUp(self):
		super(SubtitleTestCase, self).setUp()
		self.answers = set()  # subtitle files whose answer the test itself set

	def subtitlePath(self, index, itemId=MOVIE_ID, source="src-0"):
		return "/Videos/%s/%s/Subtitles/%s/Stream.srt" % (itemId, source, index)

	def serve(self, detail):
		"""The title, and every subtitle track of it as a file the server hands
		over - unless the test said what the server answers for that file."""
		super(SubtitleTestCase, self).serve(detail)
		for source in detail["MediaSources"]:
			for stream in source["MediaStreams"]:
				if stream["Type"] != "Subtitle":
					continue
				path = self.subtitlePath(stream["Index"], detail["Id"], source["Id"])
				if path not in self.answers:
					self.mock.add_raw(path, "text/plain", SRT)

	def refuses(self, index, status, itemId=MOVIE_ID, source="src-0"):
		path = self.subtitlePath(index, itemId, source)
		self.answers.add(path)
		self.mock.add_error(path, status)

	def answersWith(self, index, body, delay=None, itemId=MOVIE_ID, source="src-0"):
		path = self.subtitlePath(index, itemId, source)
		self.answers.add(path)
		self.mock.add_raw(path, "text/plain", body, delay=delay)

	def asked(self, index, itemId=MOVIE_ID, source="src-0"):
		"""The requests the server got for that subtitle file."""
		return self.mock.requests_for(self.subtitlePath(index, itemId, source))

	def askedForAnySubtitle(self):
		return [r for r in self.mock.requests if "/Subtitles/" in r["path"]]

	def plain(self, itemId=MOVIE_ID):
		"""The address Streamed playback has always played."""
		return self.lib.appendTokenToUrl(DIRECT % itemId)

	def subtitleFile(self, index, itemId=MOVIE_ID, source="src-0"):
		return self.lib.getContentUrl("/Videos/%s/%s/Subtitles/%s/Stream.srt" % (itemId, source, index))

	def assertHandsOver(self, playerData, index, itemId=MOVIE_ID, source="src-0"):
		self.assertEqual(playerData["playUrl"],
			self.plain(itemId) + EXTERNAL_SUBTITLE_MARKER + "&suburi=" + self.subtitleFile(index, itemId, source))
		self.assertIs(playerData["externalSubtitle"], True)

	def assertNoSubtitleFile(self, playerData, itemId=MOVIE_ID):
		self.assertEqual(playerData["playUrl"], self.plain(itemId), "the address is not the one it always was")
		self.assertIs(playerData["externalSubtitle"], False)


class TestWithoutAPick(SubtitleTestCase):

	def test_the_address_is_what_it_always_was(self):
		self.assertNoSubtitleFile(self.play(emby_title()))

	def test_and_the_title_plays_as_the_original_file(self):
		self.assertPlaysTheOriginalFile(self.play(emby_title()))


class TestATextTrackPicked(SubtitleTestCase):

	def test_a_subrip_track_is_handed_over_as_a_file(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.assertHandsOver(self.play(detail), 3)

	def test_an_ass_track_too_as_subrip(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Spanish (ASS)")
		self.assertHandsOver(self.play(detail), 2)

	def test_the_title_still_plays_as_the_original_file(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.assertPlaysTheOriginalFile(self.play(detail))

	def test_the_subtitle_address_is_the_last_thing_and_ends_in_srt(self):
		# the player takes all that follows "&suburi=" as the subtitle's
		# address and reads the kind of file from how it ends
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		url = self.play(detail)["playUrl"]
		self.assertEqual(url.count("&suburi="), 1)
		self.assertTrue(url.endswith("/Stream.srt"), url)

	def test_the_token_stays_out_of_the_subtitle_address(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		video, subtitle = self.play(detail)["playUrl"].split("&suburi=")
		# both names the servers read it under (tests/test_token_in_addresses.py)
		self.assertIn("api_key=", video)
		self.assertIn("ApiKey=", video)
		self.assertNotIn("api_key", subtitle.lower())
		self.assertNotIn("apikey", subtitle.lower())
		self.assertNotIn("?", subtitle)

	def test_the_marker_comes_before_the_subtitle_address(self):
		# OpenATV 8.0 strips it from the address of the video; behind
		# "&suburi=" it would be part of the subtitle's
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		video, subtitle = self.play(detail)["playUrl"].split("&suburi=")
		self.assertTrue(video.endswith(EXTERNAL_SUBTITLE_MARKER), video)
		self.assertEqual(EXTERNAL_SUBTITLE_MARKER, "&e2subtitletrack=0")

	def test_index_zero_is_a_track_like_any_other(self):
		# Jellyfin: a file next to the video is Index 0
		detail = jellyfin_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan - SUBRIP - External")
		self.assertHandsOver(self.play(detail), 0)

	def test_it_is_the_servers_index_not_the_row_of_the_dialog(self):
		detail = jellyfin_title()
		self.serve(detail)
		self.pick_subtitle(detail, "English - ASS - External")
		self.assertHandsOver(self.play(detail), 1)

	def test_a_server_that_does_not_flag_text_tracks_is_read_by_codec(self):
		detail = emby_title()
		for stream in detail["MediaSources"][0]["MediaStreams"]:
			stream.pop("IsTextSubtitleStream", None)
		self.serve(detail)
		self.pick_subtitle(detail, "Spanish (ASS)")
		self.assertHandsOver(self.play(detail), 2)

	def test_embys_name_for_a_side_car_file(self):
		# Emby calls a .srt next to the video "srt", one inside it "subrip"
		detail = _title(MOVIE_ID, _source("src-0", [
			_video("h264"),
			_audio(1, "ac3", "Spanish AC3 5.1", default=True, language="spa"),
			_text(2, "srt", "Catalan (SRT)", language="ca", flag=None, external=True)], defaultAudio=1))
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SRT)")
		self.assertHandsOver(self.play(detail), 2)


class TestWhenNoFileIsHandedOver(SubtitleTestCase):

	def test_a_picture_track(self):
		# PGS and VobSub are pictures: no SubRip file to be had
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "English (PGSSUB)")
		self.assertNoSubtitleFile(self.play(detail))

	def test_a_picture_track_on_a_server_that_does_not_flag_them(self):
		detail = emby_title()
		for stream in detail["MediaSources"][0]["MediaStreams"]:
			stream.pop("IsTextSubtitleStream", None)
		self.serve(detail)
		self.pick_subtitle(detail, "English (PGSSUB)")
		self.assertNoSubtitleFile(self.play(detail))

	def test_the_pick_of_another_title(self):
		first, second = emby_title(), emby_title(OTHER_ID)
		self.serve(first)
		self.pick_subtitle(first, "Catalan (SUBRIP)")
		self.assertNoSubtitleFile(self.play(second), OTHER_ID)

	def test_a_version_that_does_not_have_the_track(self):
		detail = _title(MOVIE_ID,
			_source("src-0", [_video("h264"), _audio(1, "ac3", "Spanish AC3 5.1", default=True, language="spa"),
				_text(2, "subrip", "Catalan (SUBRIP)", language="cat")], defaultAudio=1),
			_source("src-1", [_video("hevc"), _audio(1, "ac3", "Spanish AC3 5.1", default=True, language="spa")],
				defaultAudio=1))
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.assertNoSubtitleFile(self.play(detail, version=1))

	def test_the_version_that_has_it_gets_its_own_source_in_the_address(self):
		detail = _title(MOVIE_ID,
			_source("src-0", [_video("h264"), _audio(1, "ac3", "Spanish AC3 5.1", default=True, language="spa")],
				defaultAudio=1),
			_source("src-1", [_video("hevc"), _audio(1, "ac3", "Spanish AC3 5.1", default=True, language="spa"),
				_text(2, "subrip", "Catalan (SUBRIP)", language="cat")], defaultAudio=1))
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.assertHandsOver(self.play(detail, version=1), 2, source="src-1")

	def test_a_trailer(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.assertNoSubtitleFile(self.play(detail, extra=True))

	def test_an_address_that_is_not_a_stream(self):
		# Direct Local hands the player a path: nothing to add a query to
		self.assertEqual(self.lib.withExternalSubtitle("/media/hdd/film.mkv", MOVIE_ID, "3"), "/media/hdd/film.mkv")

	def test_a_path_with_a_question_mark_in_it(self):
		path = "/media/hdd/who?.mkv"
		self.assertEqual(self.lib.withExternalSubtitle(path, MOVIE_ID, "3"), path)

	def test_an_address_without_a_query(self):
		url = "http://ignored/Videos/1/stream.mkv"
		self.assertEqual(self.lib.withExternalSubtitle(url, MOVIE_ID, "3"), url)

	def test_an_address_that_already_carries_one(self):
		url = "http://ignored/Videos/1/stream.mkv?Static=true&suburi=http://ignored/x.srt"
		self.assertEqual(self.lib.withExternalSubtitle(url, MOVIE_ID, "3"), url)


class TestThePickTakenBack(SubtitleTestCase):

	def test_the_address_is_what_it_always_was_again(self):
		# what a 'no subtitle' row of the dialog would hand back
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.lib.setSubtitleById("srv", None, None)
		self.assertNoSubtitleFile(self.play(detail))

	def test_a_second_pick_replaces_the_first(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.pick_subtitle(detail, "Spanish (ASS)")
		self.assertHandsOver(self.play(detail), 2)

	def test_it_is_still_there_the_next_time_the_title_is_played(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.play(detail)
		self.assertHandsOver(self.play(detail), 3)


class TestDirectLocalIsNotTouched(SubtitleTestCase):

	PLAYBACK = "2"

	def test_no_subtitle_file_travels_in_the_address(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		playerData = self.play(detail)

		self.assertNoSubtitleFile(playerData)
		self.assertEqual(playerData["playbackType"], "2")


class TestTranscodedPlaybackIsNotTouched(SubtitleTestCase):

	PLAYBACK = "1"

	def test_the_subtitle_goes_into_the_request_as_it_always_did(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		playerData = self.play(detail)

		self.assertEqual(self.master_requests()[0]["query"].get("SubtitleStreamIndex"), ["3"])
		self.assertNotIn("suburi", playerData["playUrl"])
		self.assertNotIn("e2subtitletrack", playerData["playUrl"])
		self.assertIs(playerData["externalSubtitle"], False)

	def test_a_pick_taken_back_leaves_the_request_without_a_subtitle(self):
		# the mode where a pick already counted, and could not be undone
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.lib.setSubtitleById("srv", None, None)
		self.play(detail)

		self.assertNotIn("SubtitleStreamIndex", self.master_requests()[0]["query"])


class TestADtsTitleBeingConverted(SubtitleTestCase):

	OPTION = True

	def dts_with_subtitles(self):
		return _title(MOVIE_ID, _source("src-0", [
			_video("h264"),
			_audio(1, "dts", "English DTS 5.1", default=True),
			_text(2, "subrip", "Catalan (SUBRIP)", language="cat")], defaultAudio=1))

	def test_the_stream_is_asked_for_without_the_subtitle_as_before(self):
		detail = self.dts_with_subtitles()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		playerData = self.play(detail)

		q = self.assertConverts(playerData)
		self.assertNotIn("SubtitleStreamIndex", q)
		self.assertNotIn("suburi", playerData["playUrl"])
		self.assertNotIn("e2subtitletrack", playerData["playUrl"])
		self.assertIs(playerData["externalSubtitle"], False)
		self.assertEqual(self.askedForAnySubtitle(), [])


class TestTheServerIsAskedForTheFileFirst(SubtitleTestCase):

	def picked(self, title="Catalan (SUBRIP)"):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, title)
		return detail

	def test_a_file_the_server_hands_over_is_handed_on(self):
		detail = self.picked()
		self.assertHandsOver(self.play(detail), "3")
		self.assertEqual(len(self.asked(3)), 1, "asked once, and for the track that was picked")
		self.assertEqual(len(self.askedForAnySubtitle()), 1)

	def test_it_is_asked_the_way_the_player_will_ask_without_a_token(self):
		detail = self.picked()
		self.play(detail)
		request = self.asked(3)[0]
		self.assertEqual(request["method"], "GET")
		self.assertEqual(request["query"], {})
		self.assertNotIn("x-emby-token", request["headers"])
		token = self.lib.g_accessToken
		self.assertTrue(token)
		for name, value in request["headers"].items():
			self.assertNotIn(token, value, name)
			self.assertNotIn("Token=", value, name)

	def test_a_file_the_server_refuses_is_not_handed_over(self):
		for status in (500, 404, 401, 403):
			self.lib.setSubtitleById("srv", None, None)
			self.mock.reset_requests()
			self.refuses(3, status)
			detail = self.picked()
			playerData = self.play(detail)
			self.assertNoSubtitleFile(playerData)
			self.assertPlaysTheOriginalFile(playerData)
			self.assertEqual(len(self.asked(3)), 1, "HTTP %d: asked once, no second try" % status)

	def test_an_empty_file_is_not_handed_over(self):
		"""Emby answers 200 with nothing in it for a track that is not there."""
		for body in ("", "\n\n", "  \r\n"):
			self.lib.setSubtitleById("srv", None, None)
			self.answersWith(3, body)
			self.assertNoSubtitleFile(self.play(self.picked()))

	def test_a_server_that_does_not_answer_in_time_is_not_taken_for_a_no(self):
		"""The first request for a track makes the server read it out of the
		film: the player gets its own go at it."""
		before = DP_EmbyLibrary.SUBTITLE_CHECK_TIMEOUT
		DP_EmbyLibrary.SUBTITLE_CHECK_TIMEOUT = 0.3
		self.addCleanup(setattr, DP_EmbyLibrary, "SUBTITLE_CHECK_TIMEOUT", before)
		self.answersWith(3, SRT, delay=1.5)
		detail = self.picked()
		self.assertHandsOver(self.play(detail), "3")
		self.assertEqual(len(self.asked(3)), 1, "a slow answer is waited for once, not asked for again")

	def test_the_wait_is_a_few_seconds_and_no_more(self):
		self.assertGreaterEqual(DP_EmbyLibrary.SUBTITLE_CHECK_TIMEOUT, 5)
		self.assertLessEqual(DP_EmbyLibrary.SUBTITLE_CHECK_TIMEOUT, 10)

	def test_a_refusal_does_not_touch_the_login(self):
		logins = len(self.mock.requests_for(AUTH_PATH))
		token = self.lib.g_accessToken
		self.refuses(3, 401)
		self.assertNoSubtitleFile(self.play(self.picked()))
		self.assertEqual(len(self.mock.requests_for(AUTH_PATH)), logins)
		self.assertEqual(self.lib.g_accessToken, token)

	def test_the_next_play_asks_again(self):
		"""A file refused once is not refused for good."""
		self.refuses(3, 500)
		detail = self.picked()
		self.assertNoSubtitleFile(self.play(detail))
		self.mock.add_raw(self.subtitlePath(3), "text/plain", SRT)
		self.assertHandsOver(self.play(detail), "3")

	def test_the_other_tracks_are_not_asked_for(self):
		detail = self.picked()
		self.play(detail)
		self.assertEqual(self.asked(2), [])
		self.assertEqual(self.asked(4), [])

	def test_nothing_is_asked_when_no_file_would_be_handed_over(self):
		# no pick
		self.play(emby_title())
		self.assertEqual(self.askedForAnySubtitle(), [])
		# a picture track
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "English (PGSSUB)")
		self.play(detail)
		self.assertEqual(self.askedForAnySubtitle(), [])
		# an extra of the title
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.play(detail, extra=True)
		self.assertEqual(self.askedForAnySubtitle(), [])


class TestTranscodedPlaybackAsksForNoFile(SubtitleTestCase):

	PLAYBACK = "1"

	def test_no_subtitle_file_is_asked_for(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.play(detail)
		self.assertEqual(self.askedForAnySubtitle(), [])


class TestDirectLocalAsksForNoFile(SubtitleTestCase):

	PLAYBACK = "2"

	def test_no_subtitle_file_is_asked_for(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		try:
			self.play(detail)
		except Exception:
			pass  # what Direct Local does with a title is not this test's business
		self.assertEqual(self.askedForAnySubtitle(), [])


# ---------------------------------------------------------------------------
# the player
# ---------------------------------------------------------------------------
HANDLERS = ("startSubtitles", "startExternalSubtitleCheck", "stopExternalSubtitleCheck", "checkExternalSubtitle")
CONSTANTS = ("EXTERNAL_SUBTITLE_FIRST_MS", "EXTERNAL_SUBTITLE_RETRY_MS", "EXTERNAL_SUBTITLE_TRIES")

# rows of the image's track list: (kind, number, format, -, language)
THE_FILE = (2, 0, 4, 0, "")
INSIDE_THE_VIDEO = (2, 1, 4, 0, "spa")
DVB = (0, 0, 1, 0, "spa")


def _compile_handlers(namespace):
	"""HANDLERS of DP_Player as plain functions compiled against the stand-ins
	in namespace plus the module's own CONSTANTS, and the class attributes the
	real class sets to a literal."""
	tree = ast.parse(_player_source(), filename=PLAYER)
	scope = dict(namespace)
	for node in tree.body:
		if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
				and node.targets[0].id in CONSTANTS:
			scope[node.targets[0].id] = ast.literal_eval(node.value)
	classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DP_Player"]
	if not classes:
		raise AssertionError("class DP_Player not found in DP_Player.py")
	found, attributes = {}, {}
	for node in classes[0].body:
		if isinstance(node, ast.FunctionDef) and node.name in HANDLERS:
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
	missing = [name for name in HANDLERS + CONSTANTS if name not in found and name not in scope]
	if missing:
		raise AssertionError("DP_Player has no %s" % ", ".join(missing))
	return found, attributes, scope


class _Tracks(object):
	"""What the image's subtitle service answers."""

	def __init__(self, rows):
		self.rows = rows

	def getSubtitleList(self):
		if isinstance(self.rows, Exception):
			raise self.rows
		return self.rows


class _PlayerLibrary(object):

	def getSelectedEmbeddedSubtitleData(self):
		return None


class _PlayerTest(unittest.TestCase):

	def setUp(self):
		self.timers = []
		self.enabled = []  # every track the player switched on
		self.disabled = 0
		self.watchers = 0
		self.tracks = _Tracks([])
		test = self

		def _eTimer():
			test.timers.append(_Timer())
			return test.timers[-1]

		handlers, attributes, scope = _compile_handlers({
			"eTimer": _eTimer,
			"printl": lambda *args, **kwargs: None,
		})
		self.first, self.retry = scope["EXTERNAL_SUBTITLE_FIRST_MS"], scope["EXTERNAL_SUBTITLE_RETRY_MS"]
		self.tries = scope["EXTERNAL_SUBTITLE_TRIES"]

		def enableSubtitleNow(player, track):
			test.enabled.append(track)
			player.selected_subtitle = track

		def disableSubtitleNow(player):
			test.disabled += 1
			player.selected_subtitle = None

		def startSubtitleWatcher(player):
			test.watchers += 1

		members = dict(attributes,
			getCurrentServiceSubtitle=lambda player: test.tracks,
			enableSubtitleNow=enableSubtitleNow,
			disableSubtitleNow=disableSubtitleNow,
			startSubtitleWatcher=startSubtitleWatcher)
		members.update(handlers)
		self.player = type("_Player", (object,), members)()
		self.player.plexInstance = _PlayerLibrary()
		self.player.subtitleData = None  # what the list screens hand the player
		self.player.selected_subtitle = None

	@property
	def timer(self):
		return self.timers[-1]

	def start(self, externalSubtitle):
		self.player.externalSubtitle = externalSubtitle
		self.player.startSubtitles()


class TestATitleWithoutASubtitleFileStartsAsBefore(_PlayerTest):

	def test_the_class_starts_without_one(self):
		self.assertIs(self.player.externalSubtitle, False)
		self.assertIsNone(self.player.externalSubtitleTimer)

	def test_subtitles_are_switched_off_and_nothing_is_looked_for(self):
		self.start(False)

		self.assertEqual(self.disabled, 1)
		self.assertEqual(self.timers, [])
		self.assertEqual(self.enabled, [])

	def test_the_check_of_the_title_before_is_dropped(self):
		self.start(True)
		old = self.timer
		self.start(False)

		self.assertEqual(old.stopped, 1)
		self.assertIsNone(self.player.externalSubtitleTimer)
		old.fire()  # a tick that was already on its way
		self.assertEqual(self.enabled, [])


class TestATitleWithASubtitleFileStarts(_PlayerTest):

	def test_nothing_is_switched_off(self):
		# OpenATV 7.2 switches the file on by itself, 8.0 on the marker in
		# the address: switching subtitles off here would undo that
		self.start(True)
		self.assertEqual(self.disabled, 0)

	def test_one_single_shot_timer_a_few_seconds_in(self):
		self.start(True)

		self.assertEqual(len(self.timers), 1)
		self.assertEqual(self.timer.started, [(self.first, True)])
		self.assertEqual(self.timer.callback, [self.player.checkExternalSubtitle])
		self.assertGreaterEqual(self.first, 3000)

	def test_nothing_is_switched_on_before_it_fires(self):
		self.tracks = _Tracks([THE_FILE])
		self.start(True)
		self.assertEqual(self.enabled, [])

	def test_starting_the_next_title_drops_the_old_timer(self):
		self.start(True)
		old = self.timer
		self.start(True)

		self.assertEqual(old.stopped, 1)
		self.assertEqual(len(self.timers), 2)
		self.assertIsNot(self.timer, old)


class TestTheFileIsSwitchedOn(_PlayerTest):

	def test_when_the_image_left_it_off(self):
		# OpenATV 7.6 lists the file and leaves it off
		self.tracks = _Tracks([THE_FILE, INSIDE_THE_VIDEO])
		self.start(True)
		self.timer.fire()

		self.assertEqual(self.enabled, [THE_FILE])

	def test_it_is_the_first_text_track_wherever_it_is_in_the_list(self):
		self.tracks = _Tracks([DVB, INSIDE_THE_VIDEO, THE_FILE])
		self.start(True)
		self.timer.fire()

		self.assertEqual(self.enabled, [THE_FILE])

	def test_over_a_track_the_image_picked_by_itself(self):
		# the pick made in the plugin wins over the image's own by language
		self.tracks = _Tracks([THE_FILE, INSIDE_THE_VIDEO])
		self.start(True)
		self.player.selected_subtitle = INSIDE_THE_VIDEO
		self.timer.fire()

		self.assertEqual(self.enabled, [THE_FILE])

	def test_once_and_never_again(self):
		self.tracks = _Tracks([THE_FILE])
		self.start(True)
		self.timer.fire()
		self.timer.fire()  # a tick that was already on its way

		self.assertEqual(self.enabled, [THE_FILE])
		self.assertEqual(self.timer.started, [(self.first, True)], "the timer was started again")
		self.assertIsNone(self.player.externalSubtitleTimer)
		self.assertEqual(self.disabled, 0)


class TestTheImageHasItOnAlready(_PlayerTest):

	def test_it_is_left_alone(self):
		# switching a track that is on off and on again is what the image
		# does not always survive
		self.tracks = _Tracks([THE_FILE, INSIDE_THE_VIDEO])
		self.start(True)
		self.player.selected_subtitle = THE_FILE
		self.timer.fire()

		self.assertEqual(self.enabled, [])
		self.assertEqual(self.disabled, 0)
		self.assertIsNone(self.player.externalSubtitleTimer)

	def test_whatever_the_rest_of_the_row_says(self):
		self.tracks = _Tracks([THE_FILE])
		self.start(True)
		self.player.selected_subtitle = [2, 0, 2, 0, "und", "a title"]
		self.timer.fire()

		self.assertEqual(self.enabled, [])


class TestWhileTheImageHasNoTrackList(_PlayerTest):

	def test_it_looks_again_a_little_later(self):
		self.start(True)
		self.timer.fire()

		self.assertEqual(self.enabled, [])
		self.assertEqual(self.timer.started, [(self.first, True), (self.retry, True)])

	def test_and_switches_the_file_on_when_it_shows_up(self):
		self.start(True)
		self.timer.fire()
		self.tracks = _Tracks([THE_FILE])
		self.timer.fire()

		self.assertEqual(self.enabled, [THE_FILE])

	def test_a_list_without_the_file_is_no_list(self):
		# only the tracks inside the video: the file was not read yet
		self.tracks = _Tracks([DVB, INSIDE_THE_VIDEO])
		self.start(True)
		self.timer.fire()

		self.assertEqual(self.enabled, [])
		self.assertEqual(len(self.timer.started), 2)

	def test_no_subtitle_service_at_all(self):
		self.tracks = None
		self.start(True)
		self.timer.fire()

		self.assertEqual(self.enabled, [])
		self.assertEqual(len(self.timer.started), 2)

	def test_a_list_that_cannot_be_read(self):
		self.tracks = _Tracks(RuntimeError("no service"))
		self.start(True)
		self.timer.fire()

		self.assertEqual(self.enabled, [])
		self.assertEqual(len(self.timer.started), 2)

	def test_it_gives_up_after_a_while(self):
		self.start(True)
		for _ in range(self.tries + 3):
			self.timer.fire()

		self.assertEqual(len(self.timer.started), self.tries, "it went on looking")
		self.assertIsNone(self.player.externalSubtitleTimer)
		self.assertEqual(self.enabled, [])
		self.assertEqual(self.disabled, 0)
		self.assertLessEqual(self.first + (self.tries - 1) * self.retry, 60000, "it looks for over a minute")

	def test_a_file_that_shows_up_after_that_is_not_touched(self):
		self.start(True)
		for _ in range(self.tries):
			self.timer.fire()
		self.tracks = _Tracks([THE_FILE])
		self.timer.fire()

		self.assertEqual(self.enabled, [])


class TestLeavingThePlayer(_PlayerTest):

	def test_the_timer_is_stopped_and_a_late_tick_does_nothing(self):
		self.tracks = _Tracks([THE_FILE])
		self.start(True)
		timer = self.timer
		self.player.stopExternalSubtitleCheck()

		self.assertEqual(timer.stopped, 1)
		self.assertIsNone(self.player.externalSubtitleTimer)
		timer.fire()
		self.assertEqual(self.enabled, [])

	def test_stopping_what_was_never_started_is_fine(self):
		self.player.stopExternalSubtitleCheck()
		self.assertEqual(self.timers, [])

	def test_the_player_stops_it_as_it_leaves(self):
		# spelt out there, as the copy guard is: tests/test_session_reports.py
		# runs that method against a stand-in that has no other handler
		text = _player_source().decode("utf-8")
		leaving = text[text.index("\tdef leavePlayerConfirmed("):text.index("# we stop playback here")]
		self.assertIn("self.externalSubtitleTimer.stop()\n\t\t\tself.externalSubtitleTimer = None",
			leaving.replace("\r\n", "\n"))

	def test_the_player_reads_what_the_library_says(self):
		text = _player_source().decode("utf-8")
		self.assertIn("self.externalSubtitle = bool(self.playbackData.get('externalSubtitle'))", text)
		self.assertEqual(text.count("self.startSubtitles()"), 1)


# ---------------------------------------------------------------------------
# the dialog behind the TEXT key
# ---------------------------------------------------------------------------
VIEW = os.path.join(SRC, "DP_View.py")
DIALOG = ("getSubtitleList", "choiceBoxHeading", "displaySubtitleMenu", "displaySubtitleMenuCallback",
	"displayAudioMenu")
HEADING = "Subtitles"
AUDIO_HEADING = "Audio tracks"  # not "Audio": that is the server's name for a kind of track, and is compared against
NO_SUBTITLES = "No subtitles"
HINT_OPENING = "Subtitle Functions\n\n"


def _view_tree():
	with open(VIEW, "rb") as handle:
		return ast.parse(handle.read(), filename=VIEW)


def _compile_dialog(namespace):
	"""DIALOG of DP_View as plain functions compiled against namespace."""
	scope, found = dict(namespace), {}
	for node in _view_tree().body:
		if not (isinstance(node, ast.ClassDef) and node.name == "DP_View"):
			continue
		for item in node.body:
			if isinstance(item, ast.FunctionDef) and item.name in DIALOG:
				if sys.version_info >= (3, 8):
					module = ast.Module(body=[item], type_ignores=[])
				else:
					module = ast.Module(body=[item])
				exec(compile(module, VIEW, "exec"), scope)
				found[item.name] = scope[item.name]
	missing = [name for name in DIALOG if name not in found]
	if missing:
		raise AssertionError("DP_View has no %s" % ", ".join(missing))
	return found


def _marked_strings():
	"""Every literal handed to _() in DP_View."""
	found = []
	for node in ast.walk(_view_tree()):
		if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" and node.args):
			continue
		value = getattr(node.args[0], "s", getattr(node.args[0], "value", None))
		if isinstance(value, _TEXT_TYPES):
			found.append(value)
	return found


class _ChoiceBox(object):
	"""A ChoiceBox that says nothing about what it takes."""


class _ChoiceBoxWithAHeading(object):
	"""OpenATV's, 6.4 to 8.0: a heading of its own among what it takes."""

	def __init__(self, session, title="", list=None, keys=None, selection=0, skin_name=None, text="",
			reorderConfig="", windowTitle=None, allow_cancel=True, titlebartext="Choice Box"):
		pass


class _ChoiceBoxWithoutAHeading(object):
	"""An image whose ChoiceBox knows no heading: handed one, it would fail
	with a TypeError as TEXT is pressed."""

	def __init__(self, session, title="", list=None, keys=None, selection=0, skin_name=None):
		windowTitle = title  # a name used inside is not an argument
		self.heading = windowTitle


class _Session(object):

	def __init__(self):
		self.opened = []  # (callback, screen, keyword arguments)

	def openWithCallback(self, callback, screen, **kwargs):
		self.opened.append((callback, screen, kwargs))


class _Listview(object):

	def __init__(self):
		self.entry = None

	def getCurrent(self):
		return self.entry


def default_title(itemId=MOVIE_ID):
	"""A title whose file says which subtitle track is its default one."""
	detail = emby_title(itemId)
	detail["MediaSources"][0]["MediaStreams"][3]["IsDefault"] = True  # Catalan (SUBRIP)
	return detail


class TestTheDialog(SubtitleTestCase):

	def setUp(self):
		super(TestTheDialog, self).setUp()
		test = self

		class _Singleton(object):

			def getBackendInstance(self):
				return test.lib

		handlers = _compile_dialog({
			"Singleton": _Singleton,
			"ChoiceBox": _ChoiceBox,
			"PY2": sys.version_info[0] == 2,
			"printl": lambda *args, **kwargs: None,
			"_": lambda text: "<%s>" % text,  # what gettext was asked for
		})
		self.session = _Session()
		self.listview = _Listview()
		members = dict(handlers, subtitlesList=None, __getitem__=lambda view, name: {"listview": test.listview}[name])
		self.view = type("_View", (object,), members)()
		self.view.session = self.session

	def open(self, detail):
		"""The cursor on that title, TEXT pressed -> (rows, row the cursor starts on, callback)"""
		self.serve(detail)
		self.listview.entry = (None, {"ratingKey": detail["Id"], "server": "srv"})
		self.view.subtitlesList = None  # what moving the cursor does
		self.view.displaySubtitleMenu()
		callback, screen, kwargs = self.session.opened[-1]
		self.assertIs(screen, _ChoiceBox)
		return kwargs["list"], kwargs["selection"], callback

	def names(self, rows):
		return [row[0] if isinstance(row[0], str) else row[0].decode("utf-8") for row in rows]

	def test_the_first_row_is_no_subtitles_then_one_row_a_track(self):
		rows, _, _ = self.open(emby_title())

		self.assertEqual(self.names(rows),
			["<%s>" % NO_SUBTITLES, "Spanish (ASS)", "Catalan (SUBRIP)", "English (PGSSUB)"])

	def test_that_row_belongs_to_the_title_and_has_no_track_behind_it(self):
		rows, _, _ = self.open(emby_title())

		self.assertEqual(rows[0][1], MOVIE_ID)
		self.assertIsNone(rows[0][3])
		self.assertIsNone(rows[0][5])

	def test_the_title_of_the_dialog_is_the_hint(self):
		self.open(emby_title())
		title = self.session.opened[-1][2]["title"]
		self.assertTrue(title.startswith("<" + HINT_OPENING), title)

	def test_without_a_pick_the_cursor_is_on_no_subtitles(self):
		_, cursor, _ = self.open(emby_title())
		self.assertEqual(cursor, 0)

	def test_also_when_the_file_marks_a_track_as_its_default_one(self):
		# the mark stays on its row; the cursor says what is picked here
		rows, cursor, _ = self.open(default_title())

		self.assertEqual(cursor, 0)
		self.assertIn("Catalan (SUBRIP) => enabled", self.names(rows))

	def test_the_cursor_starts_on_the_picked_track(self):
		detail = emby_title()
		rows, _, callback = self.open(detail)
		callback(rows[1])
		rows, cursor, _ = self.open(detail)

		self.assertEqual(self.names(rows)[cursor], "Spanish (ASS)")

	def test_the_pick_wins_over_the_default_track_of_the_file(self):
		detail = default_title()
		rows, _, callback = self.open(detail)
		callback(rows[1])
		rows, cursor, _ = self.open(detail)

		self.assertEqual(self.names(rows)[cursor], "Spanish (ASS)")

	def test_the_pick_of_another_title_does_not_move_the_cursor(self):
		first, second = emby_title(), emby_title(OTHER_ID)
		rows, _, callback = self.open(first)
		callback(rows[2])
		_, cursor, _ = self.open(second)

		self.assertEqual(cursor, 0)

	def test_a_pick_made_here_reaches_the_address(self):
		detail = emby_title()
		rows, _, callback = self.open(detail)
		callback(rows[2])

		self.assertHandsOver(self.play(detail), 3)

	def test_no_subtitles_takes_the_pick_back(self):
		detail = emby_title()
		rows, _, callback = self.open(detail)
		callback(rows[2])
		rows, _, callback = self.open(detail)
		callback(rows[0])

		_, cursor, _ = self.open(detail)
		self.assertEqual(cursor, 0)
		self.assertNoSubtitleFile(self.play(detail))

	def test_a_pick_taken_back_does_not_leave_the_cursor_on_the_default_track(self):
		detail = default_title()
		rows, _, callback = self.open(detail)
		callback(rows[1])
		rows, _, callback = self.open(detail)
		callback(rows[0])

		_, cursor, _ = self.open(detail)
		self.assertEqual(cursor, 0)

	def test_no_subtitles_with_nothing_picked_changes_nothing(self):
		detail = emby_title()
		rows, _, callback = self.open(detail)
		callback(rows[0])

		self.assertNoSubtitleFile(self.play(detail))

	def test_leaving_the_dialog_keeps_the_pick(self):
		detail = emby_title()
		rows, _, callback = self.open(detail)
		callback(rows[2])
		_, _, callback = self.open(detail)
		callback(None)

		self.assertHandsOver(self.play(detail), 3)


class TestTheWindowIsHeadedByThePlugin(SubtitleTestCase):
	"""OpenATV up to 7.2 heads a ChoiceBox with its own "Choice Box" - which
	its Spanish catalogue words "Elige receptor" - unless it is handed a
	heading. Where the image takes one, the dialog hands over its own."""

	def opened(self, choiceBox, dialog="displaySubtitleMenu"):
		test = self

		class _Singleton(object):

			def getBackendInstance(self):
				return test.lib

		handlers = _compile_dialog({
			"Singleton": _Singleton,
			"ChoiceBox": choiceBox,
			"PY2": sys.version_info[0] == 2,
			"printl": lambda *args, **kwargs: None,
			"_": lambda text: "<%s>" % text,
		})
		session, listview = _Session(), _Listview()
		members = dict(handlers, subtitlesList=None, __getitem__=lambda view, name: {"listview": listview}[name])
		view = type("_View", (object,), members)()
		view.session = session
		detail = emby_title()
		self.serve(detail)
		listview.entry = (None, {"ratingKey": detail["Id"], "server": "srv"})
		view.displayAudioMenuCallback = None  # only handed on, never called here
		getattr(view, dialog)()
		callback, screen, kwargs = session.opened[-1]
		self.assertIs(screen, choiceBox)
		return kwargs

	def test_where_the_image_takes_a_heading_it_gets_the_plugins(self):
		kwargs = self.opened(_ChoiceBoxWithAHeading)
		self.assertEqual(kwargs["windowTitle"], "<%s>" % HEADING)

	def test_and_what_it_is_handed_is_what_that_choicebox_takes(self):
		kwargs = self.opened(_ChoiceBoxWithAHeading)
		_ChoiceBoxWithAHeading(None, **kwargs)

	def test_where_the_image_takes_none_it_gets_none(self):
		kwargs = self.opened(_ChoiceBoxWithoutAHeading)
		self.assertNotIn("windowTitle", kwargs)
		_ChoiceBoxWithoutAHeading(None, **kwargs)

	def test_a_choicebox_that_cannot_be_asked_gets_none(self):
		self.assertNotIn("windowTitle", self.opened(_ChoiceBox))

	def test_the_rest_of_what_the_dialog_hands_over_is_the_same_either_way(self):
		withHeading = self.opened(_ChoiceBoxWithAHeading)
		without = self.opened(_ChoiceBoxWithoutAHeading)
		self.assertEqual(sorted(without), ["list", "selection", "title"])
		self.assertEqual(sorted(withHeading), ["list", "selection", "title", "windowTitle"])
		for name in without:
			self.assertEqual(withHeading[name], without[name], name)

	def test_the_audio_dialog_is_headed_the_same_way(self):
		"""Its twin: the same ChoiceBox, the same "Elige receptor" over it."""
		kwargs = self.opened(_ChoiceBoxWithAHeading, "displayAudioMenu")
		self.assertEqual(kwargs["windowTitle"], "<%s>" % AUDIO_HEADING)
		_ChoiceBoxWithAHeading(None, **kwargs)
		self.assertEqual(len(kwargs["list"]), 1, "the one audio track of the title")

	def test_and_gets_none_where_the_image_takes_none(self):
		kwargs = self.opened(_ChoiceBoxWithoutAHeading, "displayAudioMenu")
		self.assertEqual(sorted(kwargs), ["list", "selection", "title"])
		_ChoiceBoxWithoutAHeading(None, **kwargs)

	def test_the_headings_are_marked_strings(self):
		for heading in (HEADING, AUDIO_HEADING):
			self.assertEqual(_marked_strings().count(heading), 1, heading)

	def test_the_headings_are_translated_where_the_plugin_has_translations_of_its_own(self):
		"""Left to the image's catalogue, a heading is how "Elige receptor"
		got on the screen."""
		for name in ("es.po", "de.po", "fr.po", "cs.po"):
			entries = dict(_po_entries(os.path.join(PO, name)))
			for heading in (HEADING, AUDIO_HEADING):
				self.assertIn(heading, entries, name)
				self.assertTrue(entries[heading].strip(), name)
				self.assertNotEqual(entries[heading], heading, name)


class TestTheLibrarySaysWhichRowIsPicked(SubtitleTestCase):

	def rows(self, detail):
		self.serve(detail)
		return self.lib.getSubtitleById("srv", detail["Id"])

	def test_nothing_is_before_a_pick(self):
		for row in self.rows(emby_title()):
			self.assertIs(self.lib.isPickedSubtitle(row["id"], row["partid"]), False)

	def test_the_picked_row_and_no_other(self):
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")

		picked = [row["language"] for row in self.rows(detail) if self.lib.isPickedSubtitle(row["id"], row["partid"])]
		self.assertEqual(picked, ["Catalan (SUBRIP)"])

	def test_a_row_that_is_no_track_is_never_the_pick(self):
		self.assertIs(self.lib.isPickedSubtitle(None, None), False)
		detail = emby_title()
		self.serve(detail)
		self.pick_subtitle(detail, "Catalan (SUBRIP)")
		self.assertIs(self.lib.isPickedSubtitle(None, None), False)
		self.assertIs(self.lib.isPickedSubtitle("99", "src-0"), False)


class TestTheDialogSaysWhereAPickCounts(unittest.TestCase):
	"""The hint of the dialog said a pick only counts with 'direct local or
	transcoding'. A text subtitle now counts in Streamed playback as well, and
	a hint that says otherwise sends the user away from the one key that does
	it. The hint is a msgid: rewording it orphans every translation of the old
	wording without a sound, so a catalogue that carries the hint must carry
	THIS one."""

	def _hint(self):
		found = [text for text in _marked_strings() if text.startswith(HINT_OPENING)]
		self.assertEqual(len(found), 1, "the subtitle dialog and its hint, once")
		return found[0]

	def test_the_hint_names_the_playback_type_as_the_view_does(self):
		self.assertIn("'Streamed'", self._hint())
		self.assertIn("Streamed", _marked_strings())

	def test_the_hint_no_longer_promises_direct_local(self):
		self.assertNotIn("direct local", self._hint().lower())

	def test_no_catalogue_is_left_with_another_wording(self):
		hint = self._hint()
		carrying = []
		for name in sorted(os.listdir(PO)):
			if not name.endswith(".po"):
				continue
			for msgid, msgstr in _po_entries(os.path.join(PO, name)):
				if not msgid.startswith(HINT_OPENING):
					continue
				self.assertEqual(msgid, hint,
					"%s translates a wording of the subtitle hint that the dialog no "
					"longer uses: that translation can never be shown" % name)
				self.assertTrue(msgstr.strip(), "%s: the hint has no translation" % name)
				carrying.append(name)
		# a guard that stops seeing anything passes exactly like one that works
		self.assertEqual(carrying, ["de.po", "es.po", "fr.po"])

	def test_the_spanish_hint_names_the_playback_type_as_the_spanish_settings_do(self):
		entries = dict(_po_entries(os.path.join(PO, "es.po")))
		label = entries["Streamed"].strip()
		self.assertTrue(label and label != "Streamed", label)
		self.assertIn("'%s'" % label, entries[self._hint()])

	def test_the_row_is_a_marked_string_once(self):
		self.assertEqual(_marked_strings().count(NO_SUBTITLES), 1)

	def test_the_row_is_translated_where_the_plugin_has_translations_of_its_own(self):
		for name in ("es.po", "de.po", "fr.po"):
			entries = dict(_po_entries(os.path.join(PO, name)))
			self.assertIn(NO_SUBTITLES, entries, name)
			self.assertTrue(entries[NO_SUBTITLES].strip(), name)
			self.assertNotEqual(entries[NO_SUBTITLES], NO_SUBTITLES, name)


if __name__ == "__main__":
	unittest.main()
