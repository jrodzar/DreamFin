# -*- coding: utf-8 -*-
"""'Convert DTS audio to AC3' (per server, Streamed playback).

A box with no DTS decoder plays a streamed DTS title in silence. With the
option on, such a title is asked for as an HLS stream whose video the server
COPIES and whose DTS track it converts to AC3 (idea and first patch: jakub781,
issue #2). What these tests pin, all of it measured on real Emby and Jellyfin
servers on 2026-12-12:

  * the request - the source's own video codec with AllowVideoStreamCopy, and
    nothing that turns the copy into a re-encode (no size, no video bitrate,
    no subtitle index);
  * when it is made - Streamed only, the track about to play is DTS, and a
    video codec a box reads out of an MPEG-TS (Emby "copies" av1, vp9 and
    mpeg4 in there too);
  * for which files - every one, or only transport streams: there are boxes
    that play DTS out of an .mkv and not out of a .ts (issue #2, 2026-12-16);
  * which variant of the master playlist is played - for an HDR source
    Jellyfin lists the copy FIRST and two re-encoded SDR fall-backs after it;
  * the guard - a few seconds in, the player asks the server whether it
    really copies the video, and stops when it says it does not.

DP_Player cannot be imported offline, so its three handlers are compiled from
the source and run against stand-ins, as tests/test_plugin_error.py does.
"""
from __future__ import absolute_import

import ast
import io
import os
import re
import sys
import unittest

from tests import helpers
from tests.embymock import MockEmby

helpers.setup_environment()

from src.DP_EmbyLibrary import COPYABLE_VIDEO_CODECS  # noqa: E402

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
PLAYER = os.path.join(SRC, "DP_Player.py")
SERVER = os.path.join(SRC, "DP_Server.py")
PO = os.path.join(os.path.dirname(SRC), "po")

try:
	_TEXT_TYPES = (str, unicode)  # noqa: F821 - py2.7 only
except NameError:
	_TEXT_TYPES = (str,)

AUTH_PATH = "/Users/AuthenticateByName"
EMBY_UID = "user0000000000000000000000000001"
MOVIE_ID = "104906"
OTHER_ID = "222847"
DIRECT = "http://ignored/Videos/%s/stream.mkv?Static=true"

# what the servers answer (shape only: hand-written, no real ids in here)
ONE_VARIANT = ("#EXTM3U\n"
	"#EXT-X-STREAM-INF:BANDWIDTH=640000\n"
	"main.m3u8?VideoCodec=hevc&AllowVideoStreamCopy=true&v=copy\n")
# Emby, MPEG-2 source: one stream, and no CODECS attribute on it
MPEG2_MASTER = ("#EXTM3U\n"
	"#EXT-X-STREAM-INF:BANDWIDTH=640000\n"
	"main.m3u8?VideoCodec=mpeg2video&AllowVideoStreamCopy=true&v=copy\n")
# Jellyfin, HDR source: the stream that was asked for, then its SDR fall-backs
HDR_MASTER = ("#EXTM3U\n"
	"#EXT-X-STREAM-INF:BANDWIDTH=640000,VIDEO-RANGE=HLG,CODECS=\"hvc1.2.4.L150.B0,ac-3\"\n"
	"main.m3u8?VideoCodec=hevc&AllowVideoStreamCopy=true&v=copy\n"
	"#EXT-X-STREAM-INF:BANDWIDTH=640000,VIDEO-RANGE=SDR,CODECS=\"hvc1.1.4.L120.B0,ac-3\"\n"
	"main.m3u8?VideoCodec=hevc&AllowVideoStreamCopy=false&hevc-profile=main&v=sdr-hevc\n"
	"#EXT-X-STREAM-INF:BANDWIDTH=640000,VIDEO-RANGE=SDR,CODECS=\"avc1.424029,ac-3\"\n"
	"main.m3u8?VideoCodec=h264&AllowVideoStreamCopy=false&v=sdr-h264\n")


def _video(codec, index=0):
	return {"Type": "Video", "Codec": codec, "Index": index, "Width": 1920, "Height": 1080}


def _audio(index, codec, title, default=False, language="eng"):
	return {"Type": "Audio", "Codec": codec, "Index": index, "Language": language,
		"DisplayTitle": title, "IsDefault": default, "IsForced": False}


def _subtitle(index, title, language="eng"):
	return {"Type": "Subtitle", "Codec": "subrip", "Index": index, "Language": language,
		"DisplayTitle": title, "IsDefault": False, "IsForced": False}


def _source(sourceId, streams, defaultAudio=None):
	source = {"Id": sourceId, "Container": "mkv", "MediaStreams": streams}
	if defaultAudio is not None:
		source["DefaultAudioStreamIndex"] = defaultAudio
	return source


def _title(itemId, *sources):
	return {"Id": itemId, "Name": "T", "Type": "Movie", "UserData": {"PlayCount": 0}, "MediaSources": list(sources)}


def dts_title(videoCodec="hevc", itemId=MOVIE_ID):
	"""One version: DTS 5.1 by default, an AC3 track next to it, a subtitle."""
	return _title(itemId, _source("src-0", [
		_video(videoCodec),
		_audio(1, "dts", "English DTS 5.1", default=True),
		_audio(2, "ac3", "Spanish AC3 5.1", language="spa"),
		_subtitle(3, "English (SUBRIP)")], defaultAudio=1))


def ac3_first_title(itemId=MOVIE_ID):
	"""What most of the library looks like: AC3 by default, DTS as an extra."""
	return _title(itemId, _source("src-0", [
		_video("h264"),
		_audio(1, "ac3", "Spanish AC3 2.0", default=True, language="spa"),
		_audio(2, "dts", "English DTS 5.1"),
		_subtitle(3, "English (SUBRIP)")], defaultAudio=1))


class DtsTestCase(unittest.TestCase):
	"""A server entry with the option as OPTION says and playback type PLAYBACK."""

	OPTION = True
	PLAYBACK = "0"  # Streamed

	def setUp(self):
		self.mock = MockEmby().start()
		self.addCleanup(self.mock.stop)
		self.mock.add_json(AUTH_PATH, helpers.fixture_json("auth_ok_emby.json"), method="POST")
		self.mock.add_json("/System/Info/Public", helpers.fixture_json("system_info_public_emby.json"))
		self.mock.add_json("/Sessions/Playing", {}, method="POST")
		self.lib = helpers.make_emby_instance(self.mock, playbackType=self.PLAYBACK, dtsToAc3=self.OPTION)
		self.assertTrue(self.lib.authenticate())
		self.lib.setPlaybackType(self.PLAYBACK)
		self.master(ONE_VARIANT)

	def master(self, body, itemId=MOVIE_ID):
		self.mock.add_raw("/Videos/%s/master.m3u8" % itemId, "application/x-mpegURL", body)

	def serve(self, detail):
		self.mock.add_json("/Users/%s/Items/%s" % (EMBY_UID, detail["Id"]), detail)

	def pick_audio(self, detail, title):
		"""What the audio dialog does: list the tracks, hand back the picked row."""
		row = [r for r in self.lib.getAudioById("srv", detail["Id"]) if r["language"] == title][0]
		self.lib.setAudioById("srv", row["id"], row["partid"])

	def pick_subtitle(self, detail, title):
		row = [r for r in self.lib.getSubtitleById("srv", detail["Id"]) if r["language"] == title][0]
		self.lib.setSubtitleById("srv", row["id"], row["partid"])

	def play(self, detail, version=None, extra=False):
		self.serve(detail)
		self.lib.getMediaOptionsToPlay(detail["Id"], self.lib.g_address, False, myType="Video")
		if version is not None:
			self.lib.setSelectedVersion(version)
		return self.lib.playLibraryMedia(detail["Id"], DIRECT % detail["Id"], isExtraData=extra)

	def master_requests(self, itemId=MOVIE_ID):
		return self.mock.requests_for("/Videos/%s/master.m3u8" % itemId)

	def assertPlaysTheOriginalFile(self, playerData, itemId=MOVIE_ID):
		self.assertTrue(playerData["playUrl"].startswith(DIRECT % itemId), playerData["playUrl"])
		self.assertEqual(self.master_requests(itemId), [], "the server was asked for a stream")
		self.assertEqual(playerData["playbackType"], self.PLAYBACK)
		self.assertFalse(playerData["audioOnlyTranscode"])

	def assertConverts(self, playerData, itemId=MOVIE_ID):
		"""-> the query of the one request made"""
		requests = self.master_requests(itemId)
		self.assertEqual(len(requests), 1, "expected one stream request, got %d" % len(requests))
		self.assertIn("/Videos/%s/main.m3u8" % itemId, playerData["playUrl"])
		self.assertTrue(playerData["audioOnlyTranscode"])
		return requests[0]["query"]


class TestTheOptionIsOffByDefault(DtsTestCase):

	OPTION = False

	def test_a_new_server_entry_does_not_convert(self):
		self.assertIs(helpers.make_server_config().dtsToAc3.value, False)

	def test_a_dts_title_plays_as_it_always_did(self):
		self.assertPlaysTheOriginalFile(self.play(dts_title()))

	def test_and_is_reported_as_a_direct_stream(self):
		self.play(dts_title())
		self.lib.reportPlaybackStart(MOVIE_ID)
		self.assertEqual(self.mock.requests_for("/Sessions/Playing")[-1]["body"]["PlayMethod"], "DirectStream")


class TestAServerEntrySavedBeforeTheOptionExisted(DtsTestCase):

	def test_it_does_not_convert(self):
		class _Bare(object):
			pass

		self.play(dts_title())
		self.assertIsNotNone(self.lib._audioOnlyPlan())
		self.lib.g_serverConfig = _Bare()
		self.assertIsNone(self.lib._audioOnlyPlan())


class TestTheRequest(DtsTestCase):

	def test_video_copied_and_the_dts_track_converted(self):
		q = self.assertConverts(self.play(dts_title("hevc")))

		self.assertEqual(q.get("VideoCodec"), ["hevc"], "the copy needs the SOURCE's codec named")
		self.assertEqual(q.get("AllowVideoStreamCopy"), ["true"])
		self.assertEqual(q.get("AudioCodec"), ["ac3"])
		self.assertEqual(q.get("AllowAudioStreamCopy"), ["false"])
		self.assertEqual(q.get("AudioStreamIndex"), ["1"])
		self.assertEqual(q.get("AudioChannels"), ["6"])
		self.assertEqual(q.get("AudioBitrate"), ["640000"])
		self.assertEqual(q.get("SegmentContainer"), ["ts"])

	def test_interlaced_video_may_be_copied_too(self):
		# Emby re-encodes interlaced video (a 1080i TV recording) unless the
		# request says it may copy it; Jellyfin ignores the parameter
		q = self.assertConverts(self.play(dts_title("h264")))
		self.assertEqual(q.get("AllowInterlacedVideoStreamCopy"), ["true"])

	def test_an_h264_title_names_h264(self):
		q = self.assertConverts(self.play(dts_title("h264")))
		self.assertEqual(q.get("VideoCodec"), ["h264"])

	def test_the_codec_name_is_matched_whatever_its_case(self):
		detail = dts_title("HEVC")
		detail["MediaSources"][0]["MediaStreams"][1]["Codec"] = "DTS"
		q = self.assertConverts(self.play(detail))
		self.assertEqual(q.get("VideoCodec"), ["hevc"])

	def test_nothing_that_would_make_the_server_re_encode_the_video(self):
		q = self.assertConverts(self.play(dts_title()))
		for name in ("VideoBitrate", "MaxWidth", "MaxHeight", "SubtitleStreamIndex", "SubtitleMethod"):
			self.assertNotIn(name, q)

	def test_a_subtitle_picked_in_its_dialog_stays_out_of_the_request(self):
		# a burnt-in subtitle is a full video encode (measured on Jellyfin)
		detail = dts_title()
		self.serve(detail)
		self.pick_subtitle(detail, "English (SUBRIP)")

		q = self.assertConverts(self.play(detail))

		self.assertNotIn("SubtitleStreamIndex", q)
		self.assertNotIn("SubtitleMethod", q)

	def test_it_travels_under_the_playback_and_the_device_of_the_reports(self):
		playerData = self.play(dts_title())
		q = self.assertConverts(playerData)
		self.lib.reportPlaybackStart(MOVIE_ID)
		report = self.mock.requests_for("/Sessions/Playing")[-1]["body"]

		self.assertEqual(q.get("PlaySessionId"), [report["PlaySessionId"]])
		self.assertEqual(q.get("PlaySessionId"), [playerData["transcodingSession"]])
		self.assertEqual(q.get("DeviceId"), [self.lib.g_sessionID])
		self.assertEqual(q.get("MediaSourceId"), ["src-0"])
		self.assertEqual(report["MediaSourceId"], "src-0")

	def test_the_player_is_told_there_is_an_encode_to_stop(self):
		# playbackType "1" is what makes DP_Player stop the encode on leaving
		playerData = self.play(dts_title())
		self.assertEqual(playerData["playbackType"], "1")
		self.assertIn("api_key=", playerData["playUrl"])

	def test_the_server_is_told_it_is_a_transcode(self):
		self.play(dts_title())
		self.lib.reportPlaybackStart(MOVIE_ID)
		self.assertEqual(self.mock.requests_for("/Sessions/Playing")[-1]["body"]["PlayMethod"], "Transcode")


class TestWhichTrack(DtsTestCase):

	def test_ac3_by_default_and_dts_as_an_extra_plays_the_original_file(self):
		# the box gets every track of the file, as before
		self.assertPlaysTheOriginalFile(self.play(ac3_first_title()))

	def test_the_dts_track_picked_in_the_audio_dialog_is_converted(self):
		detail = ac3_first_title()
		self.serve(detail)
		self.pick_audio(detail, "English DTS 5.1")

		q = self.assertConverts(self.play(detail))

		self.assertEqual(q.get("AudioStreamIndex"), ["2"])
		self.assertEqual(q.get("VideoCodec"), ["h264"])

	def test_picking_the_other_track_of_a_dts_title_plays_the_original_file(self):
		detail = dts_title()
		self.serve(detail)
		self.pick_audio(detail, "Spanish AC3 5.1")

		self.assertPlaysTheOriginalFile(self.play(detail))

	def test_a_pick_made_for_another_title_does_not_count(self):
		other = ac3_first_title(itemId=OTHER_ID)
		self.serve(other)
		self.pick_audio(other, "English DTS 5.1")

		self.assertPlaysTheOriginalFile(self.play(ac3_first_title()))

	def test_the_servers_default_track_wins_over_the_files_flag(self):
		# DefaultAudioStreamIndex follows the user's language; IsDefault is
		# only what the file says
		detail = _title(MOVIE_ID, _source("src-0", [
			_video("hevc"),
			_audio(1, "ac3", "English AC3 5.1", default=True),
			_audio(2, "dts", "Spanish DTS 5.1", language="spa")], defaultAudio=2))

		q = self.assertConverts(self.play(detail))

		self.assertEqual(q.get("AudioStreamIndex"), ["2"])

	def test_without_a_server_default_the_flagged_track_counts(self):
		detail = _title(MOVIE_ID, _source("src-0", [
			_video("hevc"),
			_audio(1, "ac3", "English AC3 5.1"),
			_audio(2, "dts", "Spanish DTS 5.1", default=True, language="spa")]))

		q = self.assertConverts(self.play(detail))

		self.assertEqual(q.get("AudioStreamIndex"), ["2"])

	def test_with_nothing_flagged_it_is_the_first_track(self):
		dtsFirst = _title(MOVIE_ID, _source("src-0", [
			_video("hevc"), _audio(1, "dts", "DTS 5.1"), _audio(2, "ac3", "AC3 5.1")]))
		q = self.assertConverts(self.play(dtsFirst))
		self.assertEqual(q.get("AudioStreamIndex"), ["1"])

	def test_and_a_first_track_that_is_not_dts_plays_the_original_file(self):
		ac3First = _title(MOVIE_ID, _source("src-0", [
			_video("hevc"), _audio(1, "ac3", "AC3 5.1"), _audio(2, "dts", "DTS 5.1")]))
		self.assertPlaysTheOriginalFile(self.play(ac3First))

	def test_the_version_picked_in_its_dialog_is_the_one_looked_at(self):
		detail = _title(MOVIE_ID,
			_source("src-0", [_video("h264"), _audio(1, "ac3", "English AC3 5.1", default=True)], defaultAudio=1),
			_source("src-1", [_video("hevc"), _audio(1, "aac", "Commentary"), _audio(2, "dts", "English DTS 5.1", default=True)], defaultAudio=2))

		q = self.assertConverts(self.play(detail, version=1))

		self.assertEqual(q.get("MediaSourceId"), ["src-1"])
		self.assertEqual(q.get("VideoCodec"), ["hevc"])
		self.assertEqual(q.get("AudioStreamIndex"), ["2"])

	def test_and_the_other_version_of_that_title_plays_the_original_file(self):
		detail = _title(MOVIE_ID,
			_source("src-0", [_video("h264"), _audio(1, "ac3", "English AC3 5.1", default=True)], defaultAudio=1),
			_source("src-1", [_video("hevc"), _audio(1, "dts", "English DTS 5.1", default=True)], defaultAudio=1))

		self.assertPlaysTheOriginalFile(self.play(detail, version=0))

	def test_a_title_with_no_audio_at_all(self):
		self.assertPlaysTheOriginalFile(self.play(_title(MOVIE_ID, _source("src-0", [_video("hevc")]))))


class TestWhichVideo(DtsTestCase):

	def test_the_codecs_asked_for_are_the_ones_a_ts_carries(self):
		# widening this list is a decision: each name in it has to be one both
		# servers copy into MPEG-TS segments and a box plays from there
		self.assertEqual(sorted(COPYABLE_VIDEO_CODECS), ["h264", "hevc", "mpeg2video"])

	def test_an_mpeg2_title_names_mpeg2video(self):
		# the name both servers give MPEG-2 video in MediaStreams
		q = self.assertConverts(self.play(dts_title("mpeg2video")))
		self.assertEqual(q.get("VideoCodec"), ["mpeg2video"])
		self.assertEqual(q.get("AllowVideoStreamCopy"), ["true"])
		self.assertEqual(q.get("AudioCodec"), ["ac3"])
		self.assertEqual(q.get("SegmentContainer"), ["ts"])

	def test_an_mpeg2_title_is_the_one_that_needs_the_interlaced_copy(self):
		# asked without it, Emby answers HTTP 500 for interlaced MPEG-2: it
		# has no MPEG-2 encoder to fall back on (measured 2026-12-12)
		q = self.assertConverts(self.play(dts_title("mpeg2video")))
		self.assertEqual(q.get("AllowInterlacedVideoStreamCopy"), ["true"])

	def test_a_playlist_that_names_no_codecs_is_played_all_the_same(self):
		# Emby's master playlist for MPEG-2 video carries no CODECS attribute
		self.master(MPEG2_MASTER)
		playerData = self.play(dts_title("mpeg2video"))

		self.assertIn("v=copy", playerData["playUrl"])
		self.assertIn("/Videos/%s/main.m3u8" % MOVIE_ID, playerData["playUrl"])
		self.assertTrue(playerData["audioOnlyTranscode"])

	def test_video_no_box_reads_out_of_a_ts_plays_the_original_file(self):
		# Emby answers "copied" for av1, vp9 and mpeg4 too; vc1 was never
		# measured: there is no file to measure it with
		for codec in ("av1", "vp9", "mpeg4", "vc1"):
			self.mock.reset_requests()
			self.assertPlaysTheOriginalFile(self.play(dts_title(codec)))

	def test_a_title_with_no_video_stream(self):
		detail = _title(MOVIE_ID, _source("src-0", [_audio(1, "dts", "English DTS 5.1", default=True)], defaultAudio=1))
		self.assertPlaysTheOriginalFile(self.play(detail))


def _in(container, detail, path=None, version=0):
	"""The same title in another container, the way a server tells it."""
	source = detail["MediaSources"][version]
	source.pop("Container", None)
	if container is not None:
		source["Container"] = container
	if path is not None:
		source["Path"] = path
	return detail


class TestEveryFileUnlessToldOtherwise(DtsTestCase):

	def test_the_option_covers_every_container_by_default(self):
		self.assertEqual(helpers.make_server_config().dtsToAc3Files.value, "all")
		for itemId, container in (("901", "mkv"), ("902", "mpegts"), ("903", "mp4"), ("904", None)):
			self.master(ONE_VARIANT, itemId)
			self.assertConverts(self.play(_in(container, dts_title(itemId=itemId))), itemId)

	def test_an_entry_saved_before_there_was_a_choice_keeps_converting_them_all(self):
		class _Older(object):
			class dtsToAc3(object):
				value = True

		self.play(_in("mkv", dts_title()))
		self.lib.g_serverConfig = _Older()
		self.assertIsNotNone(self.lib._audioOnlyPlan())


class TestOnlyTransportStreams(DtsTestCase):
	"""'only .ts and .m2ts files': the others play as they are."""

	def setUp(self):
		DtsTestCase.setUp(self)
		self.lib.g_serverConfig.dtsToAc3Files.value = "ts"

	def test_a_transport_stream_by_either_servers_name_for_it(self):
		# the very same files: "mpegts" on Emby 4.10, "ts" on Jellyfin 12.4
		for itemId, container in (("911", "mpegts"), ("912", "ts"), ("913", "m2ts"), ("914", "mts"), ("915", "TS"), ("916", "ts,mpegts")):
			self.master(ONE_VARIANT, itemId)
			self.assertConverts(self.play(_in(container, dts_title(itemId=itemId))), itemId)

	def test_the_rest_play_the_original_file(self):
		for itemId, container in (("921", "mkv"), ("922", "mp4"), ("923", "mov,mp4,m4a,3gp,3g2,mj2"), ("924", "avi"), ("925", "mpeg")):
			self.assertPlaysTheOriginalFile(self.play(_in(container, dts_title(itemId=itemId))), itemId)

	def test_the_extension_speaks_when_the_server_names_no_container(self):
		for itemId, container, path in (("931", None, "/films/a film.ts"), ("932", "", "\\\\nas\\films\\A.Film.M2TS")):
			self.master(ONE_VARIANT, itemId)
			self.assertConverts(self.play(_in(container, dts_title(itemId=itemId), path)), itemId)
		for itemId, container, path in (("933", None, "/films/a film.mkv"), ("934", None, "/films.ts/a film"), ("935", None, None)):
			self.assertPlaysTheOriginalFile(self.play(_in(container, dts_title(itemId=itemId), path)), itemId)

	def test_and_only_then(self):
		self.assertPlaysTheOriginalFile(self.play(_in("mkv", dts_title(), "/films/a film.ts")))

	def test_it_goes_by_the_version_that_is_played(self):
		def both():
			return _title(MOVIE_ID,
				dict(_source("src-mkv", [_video("h264"), _audio(1, "dts", "DTS", default=True)], 1), Container="mkv"),
				dict(_source("src-ts", [_video("h264"), _audio(1, "dts", "DTS", default=True)], 1), Container="mpegts"))

		self.assertPlaysTheOriginalFile(self.play(both(), version=0))
		q = self.assertConverts(self.play(both(), version=1))
		self.assertEqual(q.get("MediaSourceId"), ["src-ts"])

	def test_it_still_takes_a_dts_track_and_a_video_to_copy(self):
		self.assertPlaysTheOriginalFile(self.play(_in("ts", ac3_first_title())))
		self.assertPlaysTheOriginalFile(self.play(_in("ts", dts_title("vc1", OTHER_ID))), OTHER_ID)


class TestOnlyTransportStreamsWithTheOptionOff(DtsTestCase):

	OPTION = False

	def test_nothing_is_converted(self):
		self.lib.g_serverConfig.dtsToAc3Files.value = "ts"
		self.assertPlaysTheOriginalFile(self.play(_in("ts", dts_title())))


class TestNeverForExtras(DtsTestCase):

	def test_a_trailer_plays_the_original_file(self):
		playerData = self.play(dts_title(), extra=True)
		self.assertTrue(playerData["playUrl"].startswith(DIRECT % MOVIE_ID))
		self.assertEqual(self.master_requests(), [])
		self.assertFalse(playerData["audioOnlyTranscode"])


class TestTranscodedPlaybackIsUntouched(DtsTestCase):

	PLAYBACK = "1"

	def test_it_is_still_the_full_transcode(self):
		self.master(HDR_MASTER)
		playerData = self.play(dts_title())

		requests = self.master_requests()
		self.assertEqual(len(requests), 1)
		q = requests[0]["query"]
		self.assertEqual(q.get("AudioCodec"), ["aac,mp3,ac3"])
		self.assertIn("VideoBitrate", q)
		self.assertNotIn("AllowVideoStreamCopy", q)
		self.assertFalse(playerData["audioOnlyTranscode"])
		self.assertEqual(playerData["playbackType"], "1")
		# and it goes on taking the LAST variant, as it always did
		self.assertIn("v=sdr-h264", playerData["playUrl"])


class TestDirectLocalIsUntouched(DtsTestCase):

	PLAYBACK = "2"

	def test_it_plays_the_file(self):
		self.assertPlaysTheOriginalFile(self.play(dts_title()))


class TestWhichVariant(DtsTestCase):
	"""The master playlist for an HDR source on Jellyfin lists three streams.
	Taking the last one - what the full transcode does - played a 416 pixel
	wide h264 re-encode of a 4K HLG title."""

	def test_the_stream_that_copies_the_video_is_the_one_played(self):
		self.master(HDR_MASTER)
		playerData = self.play(dts_title())

		self.assertIn("v=copy", playerData["playUrl"])
		self.assertIn("/Videos/%s/main.m3u8" % MOVIE_ID, playerData["playUrl"])
		self.assertIn("api_key=", playerData["playUrl"])

	def test_wherever_the_server_lists_it(self):
		lines = HDR_MASTER.splitlines()
		reordered = "\n".join([lines[0]] + lines[3:5] + lines[1:3] + lines[5:7]) + "\n"
		self.assertNotEqual(reordered, HDR_MASTER)
		self.master(reordered)

		self.assertIn("v=copy", self.play(dts_title())["playUrl"])

	def test_with_nothing_marked_as_a_copy_it_is_the_one_asked_for(self):
		# the first one is the answer to the request; the rest are fall-backs
		self.master("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nmain.m3u8?v=first\n"
			"#EXT-X-STREAM-INF:BANDWIDTH=1\nmain.m3u8?v=second\n")

		self.assertIn("v=first", self.play(dts_title())["playUrl"])

	def test_no_playlist_from_the_server_hands_over_the_request_itself(self):
		self.mock.add_error("/Videos/%s/master.m3u8" % MOVIE_ID, 500)
		playerData = self.play(dts_title())

		self.assertIn("/Videos/%s/master.m3u8" % MOVIE_ID, playerData["playUrl"])
		self.assertIn("AllowVideoStreamCopy=true", playerData["playUrl"])
		self.assertTrue(playerData["audioOnlyTranscode"])


class TestNothingIsLeftBehind(DtsTestCase):
	"""The answer is per playback: the title before must not decide for this one."""

	def test_a_plain_title_after_a_converted_one(self):
		first = self.play(dts_title())
		self.assertTrue(first["audioOnlyTranscode"])

		second = self.play(ac3_first_title(itemId=OTHER_ID))

		self.assertTrue(second["playUrl"].startswith(DIRECT % OTHER_ID))
		self.assertEqual(self.master_requests(OTHER_ID), [])
		self.assertEqual(second["playbackType"], "0")
		self.assertFalse(second["audioOnlyTranscode"])
		self.lib.reportPlaybackStart(OTHER_ID)
		self.assertEqual(self.mock.requests_for("/Sessions/Playing")[-1]["body"]["PlayMethod"], "DirectStream")

	def test_a_converted_title_after_a_plain_one(self):
		self.master(ONE_VARIANT, itemId=OTHER_ID)
		self.assertFalse(self.play(ac3_first_title())["audioOnlyTranscode"])

		second = self.play(dts_title(itemId=OTHER_ID))

		self.assertConverts(second, itemId=OTHER_ID)
		self.assertEqual(second["playbackType"], "1")

	def test_a_trailer_after_a_converted_title(self):
		self.play(dts_title())
		trailer = self.play(dts_title(), extra=True)

		self.assertFalse(trailer["audioOnlyTranscode"])
		self.assertEqual(trailer["playbackType"], "0")


class TestWhatTheServerSaysItDoes(DtsTestCase):
	"""videoCopyState(): True, False, or None when the server does not say."""

	def sessions(self, *sessions):
		self.mock.add_json("/Sessions", list(sessions))

	def ours(self, transcodingInfo=None, itemId=MOVIE_ID):
		session = {"DeviceId": self.lib.g_sessionID, "NowPlayingItem": {"Id": itemId}}
		if transcodingInfo is not None:
			session["TranscodingInfo"] = transcodingInfo
		return session

	def test_copied(self):
		self.sessions(self.ours({"IsVideoDirect": True, "IsAudioDirect": False}))
		self.assertIs(self.lib.videoCopyState(MOVIE_ID), True)

	def test_re_encoded(self):
		self.sessions(self.ours({"IsVideoDirect": False, "IsAudioDirect": False}))
		self.assertIs(self.lib.videoCopyState(MOVIE_ID), False)

	def test_it_asks_about_this_box(self):
		self.sessions(self.ours({"IsVideoDirect": True}))
		self.lib.videoCopyState(MOVIE_ID)
		self.assertEqual(self.mock.requests_for("/Sessions")[-1]["query"].get("DeviceId"), [self.lib.g_sessionID])

	def test_emby_before_the_start_report_has_nothing_to_say(self):
		self.sessions(self.ours())
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.sessions(self.ours({}))
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.sessions(self.ours({"IsVideoDirect": None}))
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))

	def test_somebody_elses_re_encode_is_not_ours(self):
		other = {"DeviceId": "another-box", "NowPlayingItem": {"Id": MOVIE_ID}, "TranscodingInfo": {"IsVideoDirect": False}}
		self.sessions(other)
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.sessions(other, self.ours({"IsVideoDirect": True}))
		self.assertIs(self.lib.videoCopyState(MOVIE_ID), True)

	def test_what_is_left_of_the_title_before_is_not_this_one(self):
		self.sessions(self.ours({"IsVideoDirect": False}, itemId=OTHER_ID))
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.sessions({"DeviceId": self.lib.g_sessionID, "TranscodingInfo": {"IsVideoDirect": False}})
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))

	def test_no_session_no_list_no_server(self):
		self.sessions()
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.mock.add_json("/Sessions", {"Items": []})
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.mock.add_error("/Sessions", 500)
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))
		self.mock.add_error("/Sessions", 403)  # a user who may not list sessions
		self.assertIsNone(self.lib.videoCopyState(MOVIE_ID))


# ---------------------------------------------------------------------------
# the player's guard
# ---------------------------------------------------------------------------
HANDLERS = ("startCopyGuard", "checkVideoCopy", "onVideoCopyChecked")
CONSTANTS = ("COPY_GUARD_MS", "COPY_GUARD_TRIES")


def _player_source():
	with open(PLAYER, "rb") as handle:
		return handle.read()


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

	def videoCopyState(self, itemId):
		self.asked.append(itemId)
		return "the answer"


class _GuardTest(unittest.TestCase):

	def setUp(self):
		self.shown = []  # (text, timeout) of every message box queued
		self.timers = []
		self.threads = []  # (work, onDone) handed to runInThread, not run yet
		self.left = []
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

		handlers, attributes, scope = _compile_handlers({
			"Notifications": _Notifications,
			"MessageBox": _MessageBox,
			"eTimer": _eTimer,
			"runInThread": lambda work, onDone, screen=None: test.threads.append((work, onDone)),
			"printl": lambda *args, **kwargs: None,
			"_": lambda text: text,
		})
		self.ms, self.tries = scope["COPY_GUARD_MS"], scope["COPY_GUARD_TRIES"]
		members = dict(attributes, leavePlayer=lambda player: test.left.append(player.transcodingSession))
		members.update(handlers)
		self.player = type("_Player", (object,), members)()
		self.player.plexInstance = _Library()
		self.player.transcodingSession = "playback-1"
		self.player.id = MOVIE_ID
		self.player.execing = True

	@property
	def timer(self):
		return self.timers[-1]

	def the_server_answers(self, state, error=None):
		"""The timer fires, the worker thread asks, the answer comes back."""
		before = len(self.threads)
		self.timer.fire()
		self.assertEqual(len(self.threads), before + 1, "the timer did not ask the server")
		work, onDone = self.threads[-1]
		self.assertEqual(work(), "the answer")
		onDone(state, error)

	def assertNothingHappened(self):
		self.assertEqual(self.shown, [])
		self.assertEqual(self.left, [])


class TestTheGuardAsks(_GuardTest):

	def test_the_class_starts_without_a_guard(self):
		self.assertIsNone(self.player.copyGuard)
		self.assertIs(self.player.audioOnlyTranscode, False)

	def test_one_single_shot_timer_a_few_seconds_in(self):
		self.player.startCopyGuard()

		self.assertEqual(len(self.timers), 1)
		self.assertEqual(self.timer.started, [(self.ms, True)])
		self.assertEqual(self.timer.callback, [self.player.checkVideoCopy])
		self.assertGreaterEqual(self.ms, 3000, "Emby only knows about a second after the start report")

	def test_the_question_is_asked_off_the_main_loop(self):
		self.player.startCopyGuard()
		self.timer.fire()

		self.assertEqual(self.player.plexInstance.asked, [], "the server was asked on the main loop")
		self.assertEqual(len(self.threads), 1)
		self.threads[0][0]()
		self.assertEqual(self.player.plexInstance.asked, [MOVIE_ID])

	def test_starting_it_again_for_the_next_title_drops_the_old_timer(self):
		self.player.startCopyGuard()
		first = self.timer
		self.player.startCopyGuard()

		self.assertEqual(first.stopped, 1)
		self.assertEqual(len(self.timers), 2)


class TestTheGuardActs(_GuardTest):

	def setUp(self):
		_GuardTest.setUp(self)
		self.player.startCopyGuard()

	def test_a_copied_video_is_left_alone(self):
		self.the_server_answers(True)

		self.assertNothingHappened()
		self.assertEqual(len(self.timer.started), 1, "asked again after a clear answer")

	def test_a_re_encoded_video_stops_the_playback_and_says_why(self):
		self.the_server_answers(False)

		self.assertEqual(self.left, ["playback-1"])
		self.assertEqual(len(self.shown), 1)
		text, timeout = self.shown[0]
		self.assertIn("instead of copying", text)
		self.assertIn("Convert DTS audio to AC3", text)
		self.assertGreaterEqual(timeout, 15)

	def test_no_answer_asks_again_but_not_forever(self):
		for _ in range(self.tries + 2):
			if len(self.timer.started) > len(self.threads):
				self.the_server_answers(None)

		self.assertEqual(len(self.threads), self.tries)
		self.assertEqual(self.timer.started, [(self.ms, True)] * self.tries)
		self.assertNothingHappened()

	def test_a_failed_question_is_no_answer(self):
		self.the_server_answers(None, error=RuntimeError("timed out"))

		self.assertNothingHappened()
		self.assertEqual(len(self.timer.started), 2)

	def test_the_answer_may_come_late(self):
		# Emby fills in TranscodingInfo only after the start report
		self.the_server_answers(None)
		self.the_server_answers(False)

		self.assertEqual(self.left, ["playback-1"])
		self.assertEqual(len(self.shown), 1)

	def test_a_dialog_on_top_is_waited_for(self):
		# a screen cannot close under the dialog it opened
		self.player.execing = False
		self.the_server_answers(False)

		self.assertNothingHappened()
		self.assertEqual(len(self.timer.started), 2)

		self.player.execing = True
		self.the_server_answers(False)

		self.assertEqual(self.left, ["playback-1"])
		self.assertEqual(len(self.shown), 1)

	def test_an_answer_for_a_player_that_is_gone(self):
		self.timer.fire()
		work, onDone = self.threads[-1]
		self.player.copyGuard = None  # what leavePlayerConfirmed leaves

		onDone(False, None)

		self.assertNothingHappened()

	def test_an_answer_for_the_title_before(self):
		self.timer.fire()
		work, onDone = self.threads[-1]
		self.player.transcodingSession = "playback-2"

		onDone(False, None)

		self.assertNothingHappened()
		self.assertEqual(len(self.timer.started), 1)


class TestTheGuardIsWiredIn(unittest.TestCase):
	"""play(), setPlayerData() and leavePlayerConfirmed() are too entangled
	with enigma2 to run offline: what they must contain is read off the source."""

	def test_it_starts_with_a_converted_playback_and_only_then(self):
		body = _method_source("play")
		self.assertRegex(body, r"\n(\t+)if self\.audioOnlyTranscode or self\.throughServer:\n\1\tself\.startCopyGuard\(\)\n")
		self.assertEqual(body.count("startCopyGuard("), 1)
		# after the start report: Emby says nothing before it
		self.assertLess(body.index("reportPlaybackStart("), body.index("startCopyGuard("))

	def test_it_is_never_started_for_an_extra(self):
		body = _method_source("play")
		guarded = body[body.index("if not self.isExtraData:"):]
		self.assertIn("self.startCopyGuard()", guarded.split("\n\n")[0])

	def test_the_player_learns_it_from_the_playback_data(self):
		# .get(): playback data built before this existed carries no such key
		self.assertIn("self.audioOnlyTranscode = bool(self.playbackData.get('audioOnlyTranscode'))",
			_method_source("setPlayerData"))

	def test_leaving_the_player_stops_it(self):
		body = _method_source("leavePlayerConfirmed")
		self.assertRegex(body, r"if self\.copyGuard is not None:\n\t+self\.copyGuard\.stop\(\)\n\t+self\.copyGuard = None\n")
		self.assertLess(body.index("self.copyGuard = None"), body.index("self.close("))


class TestTheSetting(unittest.TestCase):

	def test_it_is_offered_for_streamed_playback_only(self):
		with open(SERVER, "rb") as handle:
			text = handle.read().decode("utf-8")
		self.assertEqual(len(re.findall(r"self\.current\.dtsToAc3, ", text)), 1)
		streamed = text.index('if self.current.playbackType.value == "0":')
		transcoded = text.index('elif self.current.playbackType.value == "1":')
		self.assertTrue(streamed < text.index("self.current.dtsToAc3") < transcoded)

	def rows(self, **settings):
		"""[(label, setting, hint)] the real createSetup() puts on the screen."""
		with open(SERVER, "rb") as handle:
			tree = ast.parse(handle.read())
		method = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "createSetup"]
		self.assertEqual(len(method), 1)
		module = ast.parse("")
		module.body = method
		scope = {"printl": lambda *args, **kwargs: None, "_": lambda text: text,
			"config": helpers.get_config(), "getConfigListEntry": lambda *row: row}
		exec(compile(module, SERVER, "exec"), scope)

		class _Widget(object):
			list = None

			class l(object):
				setList = staticmethod(lambda rows: None)

		class _Screen(object):
			createSetup = scope["createSetup"]
			current = helpers.make_server_config(**settings)
			widgets = {"config": _Widget()}
			__getitem__ = lambda self, key: self.widgets[key]
			addIpSettings = setKeyNames = lambda self: None
			settingsShown = []

		screen = _Screen()
		screen.createSetup()
		return screen.current, screen.widgets["config"].list

	def test_which_files_is_asked_only_once_the_option_is_on_and_right_below_it(self):
		for settings, offered in (
				(dict(playbackType="0", dtsToAc3=True), True),
				(dict(playbackType="0", dtsToAc3=False), False),
				(dict(playbackType="1", dtsToAc3=True), False),
				(dict(playbackType="2", dtsToAc3=True), False)):
			current, rows = self.rows(**settings)
			settingsShown = [row[1] for row in rows]
			self.assertEqual(current.dtsToAc3Files in settingsShown, offered, settings)
			if offered:
				self.assertEqual(settingsShown.index(current.dtsToAc3Files), settingsShown.index(current.dtsToAc3) + 1)

	def test_its_choices_are_the_two_the_backend_knows(self):
		self.assertEqual([key for key, _label in helpers.make_server_config().dtsToAc3Files.choices], ["all", "ts"])

	def test_spanish_has_every_word_of_it(self):
		entries = dict(_po_entries(os.path.join(PO, "es.po")))
		current, rows = self.rows(playbackType="0", dtsToAc3=True)
		label, _setting, hint = [row for row in rows if row[1] is current.dtsToAc3Files][0]
		for text in [label, hint] + [text for _key, text in current.dtsToAc3Files.choices]:
			self.assertTrue(entries.get(text, "").strip(), text)


def _po_entries(path):
	"""[(msgid, msgstr)] of a .po file: continuation lines joined, escapes undone."""
	with io.open(path, encoding="utf-8") as handle:
		text = handle.read()

	def plain(value):
		return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), value)

	entries = []
	for block in re.split(r"\n[ \t]*\n", text):
		fields, current = {}, None
		for line in block.splitlines():
			line = line.strip()
			if line.startswith("#"):
				continue
			match = re.match(r'(msgid|msgstr)\s+"(.*)"$', line)
			if match:
				current = match.group(1)
				fields[current] = match.group(2)
			elif current and line.startswith('"') and line.endswith('"'):
				fields[current] += line[1:-1]
			else:
				current = None  # msgctxt, plurals: none of them is this hint
		if "msgid" in fields:
			entries.append((plain(fields["msgid"]), plain(fields.get("msgstr", ""))))
	return entries


class TestTheAudioDialogSaysSo(unittest.TestCase):
	"""The dialog behind the Audio key said a pick only counts when transcoding.

	With the option on, a DTS pick counts in Streamed playback too - it is how
	the user chooses WHICH track gets converted - and a hint that says otherwise
	sends them away from the one key that does it.

	The hint is a msgid. Rewording it orphans every translation of the old
	wording without a sound: gettext hands the key back and the dialog simply
	turns English. So a catalogue that carries the hint must carry THIS one.
	"""

	OPENING = "Audio Functions\n\n"
	OPTION = "Convert DTS audio to AC3"

	def _hint(self):
		with open(os.path.join(SRC, "DP_View.py"), "rb") as handle:
			tree = ast.parse(handle.read())
		found = []
		for node in ast.walk(tree):
			if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" and node.args):
				continue
			value = getattr(node.args[0], "s", getattr(node.args[0], "value", None))
			if isinstance(value, _TEXT_TYPES) and value.startswith(self.OPENING):
				found.append(value)
		self.assertEqual(len(found), 1, "the audio dialog and its hint, once")
		return found[0]

	def test_the_hint_names_the_option_as_the_settings_screen_does(self):
		self.assertIn("'%s'" % self.OPTION, self._hint())
		with open(SERVER, "rb") as handle:
			self.assertIn('_(" >> %s")' % self.OPTION, handle.read().decode("utf-8"))

	def test_no_catalogue_is_left_with_another_wording(self):
		hint = self._hint()
		carrying = []
		for name in sorted(os.listdir(PO)):
			if not name.endswith(".po"):
				continue
			for msgid, msgstr in _po_entries(os.path.join(PO, name)):
				if not msgid.startswith(self.OPENING):
					continue
				self.assertEqual(msgid, hint,
					"%s translates a wording of the audio hint that the dialog no "
					"longer uses: that translation can never be shown" % name)
				self.assertTrue(msgstr.strip(), "%s: the hint has no translation" % name)
				carrying.append(name)
		# a guard that stops seeing anything passes exactly like one that works
		self.assertIn("es.po", carrying)
		self.assertTrue(len(carrying) >= 3, carrying)

	def test_the_spanish_hint_names_the_option_as_the_spanish_settings_do(self):
		entries = dict(_po_entries(os.path.join(PO, "es.po")))
		label = entries[" >> %s" % self.OPTION].replace(">>", "").strip()
		self.assertTrue(label and label != self.OPTION, label)
		self.assertIn("'%s'" % label, entries[self._hint()])


if not hasattr(unittest.TestCase, "assertRegex"):  # py2.7
	unittest.TestCase.assertRegex = unittest.TestCase.assertRegexpMatches


if __name__ == "__main__":
	unittest.main()
