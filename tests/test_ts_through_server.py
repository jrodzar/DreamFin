# -*- coding: utf-8 -*-
"""A .ts file on a box that loses its place in it after a jump.

Seen on one receiver with OpenATV 7.6.0 and 8.0.1 (2026-12-31): handed the
file as it is, the image's player gives wrong positions after the first jump,
so the title does not resume and may end up marked as watched. The same titles
through the server are fine. What these tests pin:

  * which boxes - by the version of the package that reads .ts files, and only
    when GStreamer is what plays;
  * which titles - .ts files, in Streamed playback, of codecs both servers were
    seen to copy byte for byte, with no subtitle picked;
  * the request - everything copied, nothing that makes the server re-encode;
  * that nothing gets worse - whatever is not on that list, and whatever the
    server does not serve when asked first, plays exactly as it did before;
  * the guard - should the server re-encode the video all the same, the title
    starts over from the file itself.
"""
from __future__ import absolute_import

import os
import re
import shutil
import tempfile
import unittest

from tests import helpers
from tests import test_dts_to_ac3 as dts

helpers.setup_environment()

import src.DP_EmbyLibrary as library  # noqa: E402
from src.__common__ import tsDemuxLosesItsPlace, _isTsDemuxThatLosesItsPlace  # noqa: E402

MOVIE_ID, OTHER_ID = dts.MOVIE_ID, dts.OTHER_ID
MEDIA_PLAYLIST = "#EXTM3U\n#EXTINF:3.0,\nhls1/main/0.ts?x=1\n#EXT-X-ENDLIST\n"


class TestWhichVersions(unittest.TestCase):

	def test_the_ones_with_the_patch_and_no_fix(self):
		for version in ("1.28.3-r0", "1.28.4-r0", "1.28.4-r0.2", "1.28.5-r0", "1.28.6-r0", "1.28.6-r0.1", "1.28.8-r0", "1.28.8-r0.3", "2:1.28.4-r0"):
			self.assertTrue(_isTsDemuxThatLosesItsPlace(version), version)

	def test_the_ones_before_it_and_after_the_fix(self):
		for version in ("1.18.5+git26380+f2ef2dc-r0", "1.18.6+git26396+5d07db4-r0", "1.20.3-r0", "1.24.12-r0", "1.28.2-r0",
				"1.28.8-r1", "1.28.8-r1.0", "1.28.8-r1.2", "1.28.8-r2", "1.28.8-r10", "1.28.9-r0", "1.30.0-r0", "2.0.0-r0"):
			self.assertFalse(_isTsDemuxThatLosesItsPlace(version), version)

	def test_a_later_revision_of_the_one_7_6_stays_on_may_bring_the_fix(self):
		for version in ("1.28.4-r0.3", "1.28.4-r1"):
			self.assertFalse(_isTsDemuxThatLosesItsPlace(version), version)

	def test_what_does_not_read_like_a_version(self):
		for version in ("", "1.28.4", "1.28-r0", "r0", "1.28.4-r0+git12", "1.28.x-r0", "1.28.4-r0.2.1", "garbage"):
			self.assertFalse(_isTsDemuxThatLosesItsPlace(version), version)


class TestWhichBoxes(unittest.TestCase):

	CONTROL = "/opkg/info/gstreamer1.0-plugins-bad-mpegtsdemux.control"

	def setUp(self):
		self.root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.root)

	def put(self, path, text=""):
		if not os.path.isdir(os.path.dirname(self.root + path)):
			os.makedirs(os.path.dirname(self.root + path))
		with open(self.root + path, "wb") as handle:
			handle.write(text if isinstance(text, bytes) else text.encode("utf-8"))

	def package(self, version, libdir="/var/lib"):
		self.put(libdir + self.CONTROL, "Package: gstreamer1.0-plugins-bad-mpegtsdemux\nVersion: %s\n"
			"Description: GStreamer 1.0\nDepends: libc6 (>= 2.41), libgstreamer-1.0-0 (>= 1.28.4)\n" % version)

	def test_by_the_package_installed(self):
		for version, expected in (("1.28.4-r0", True), ("1.28.8-r0", True), ("1.28.8-r1", False), ("1.18.5+git26380+f2ef2dc-r0", False)):
			self.package(version)
			self.assertIs(tsDemuxLosesItsPlace(self.root), expected, version)

	def test_where_older_images_keep_it(self):
		self.package("1.28.4-r0", libdir="/usr/lib")
		self.assertTrue(tsDemuxLosesItsPlace(self.root))

	def test_bytes_that_are_no_text(self):
		"""An exception here would be a .ts that does not play at all."""
		self.put("/proc/self/maps", b"b6f0 r-xp /media/hdd/\xe9\xff.so\n")
		self.put("/var/lib" + self.CONTROL, b"Maintainer: J\xf6rg\nVersion: 1.28.4-r0\nDescription: \xff\n")
		self.assertTrue(tsDemuxLosesItsPlace(self.root))

	def test_a_box_that_does_not_say(self):
		self.assertFalse(tsDemuxLosesItsPlace(self.root))
		self.put("/var/lib" + self.CONTROL, "Package: x\nDepends: y (= 1.28.4-r0)\n")
		self.assertFalse(tsDemuxLosesItsPlace(self.root))

	def test_not_with_another_player(self):
		"""servicehisilicon plays no HLS on some boxes (seen on one, 2026-09-30):
		handing it one would turn a title that plays into a black screen."""
		self.package("1.28.4-r0")
		self.put("/proc/self/maps", "b6f0 r-xp /usr/lib/enigma2/python/Plugins/SystemPlugins/ServiceMP3/servicemp3.so\n")
		self.assertTrue(tsDemuxLosesItsPlace(self.root))
		self.put("/proc/self/maps", "b6f0 r-xp /usr/lib/enigma2/python/Plugins/Extensions/ServiceHisilicon/servicehisilicon.so\n")
		self.assertFalse(tsDemuxLosesItsPlace(self.root))
		self.put("/proc/self/maps")
		self.assertTrue(tsDemuxLosesItsPlace(self.root))

	def test_serviceapp_only_when_it_is_the_one_that_plays(self):
		"""Its file says so to its library, when enigma2 starts. One box had
		the file, of months before, and no serviceapp any more (2027-01-01):
		GStreamer played there, and lost its place."""
		SERVICEAPP = "b6f0 r-xp /usr/lib/enigma2/python/Plugins/SystemPlugins/ServiceApp/serviceapp.so\n"
		self.package("1.28.4-r0")
		self.put("/etc/enigma2/serviceapp_replaceservicemp3")
		self.assertTrue(tsDemuxLosesItsPlace(self.root))
		self.put("/proc/self/maps", SERVICEAPP)
		self.assertFalse(tsDemuxLosesItsPlace(self.root))
		# installed, and left as it comes: it plays only what is sent to it
		os.remove(self.root + "/etc/enigma2/serviceapp_replaceservicemp3")
		self.assertTrue(tsDemuxLosesItsPlace(self.root))


def ts_title(videoCodec="h264", audioCodec="ac3", container="ts", itemId=MOVIE_ID, profile=None, **source):
	"""One .ts: a default track, a second one, a subtitle."""
	first = dict(dts._audio(1, audioCodec, "Spanish", default=True, language="spa"), Profile=profile or ("DTS" if audioCodec == "dts" else None))
	version = dict(dts._source("src-0", [
		dts._video(videoCodec),
		first,
		dts._audio(2, "eac3", "English"),
		dts._subtitle(3, "English (SUBRIP)")], defaultAudio=1), Container=container, Protocol="File", VideoType="VideoFile")
	version.update(source)
	return dts._title(itemId, version)


class TsTestCase(dts.DtsTestCase):
	"""A box that loses its place (LOSES) and a server that serves."""

	OPTION = False
	LOSES = True
	SERVER = "emby"
	SETTING = "auto"

	def setUp(self):
		dts.DtsTestCase.setUp(self)
		self.lib.g_serverType = self.SERVER
		self.addCleanup(setattr, library, "tsDemuxLosesItsPlace", library.tsDemuxLosesItsPlace)
		library.tsDemuxLosesItsPlace = lambda: self.LOSES
		setting = helpers.get_config().plugins.dreamfin.tsThroughServer
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = self.SETTING
		self.addCleanup(setattr, library, "printl", library.printl)
		self.said = []
		library.printl = lambda text, place=None, level="D": self.said.append((level, text)) if level in ("W", "E") else None
		self.mock.add_raw("/Videos/%s/main.m3u8" % MOVIE_ID, "application/x-mpegURL", MEDIA_PLAYLIST)
		self.mock.add_raw("/Videos/%s/hls1/main/0.ts" % MOVIE_ID, "video/mp2t", "G" * 188)
		self.mock.add_json("/Videos/ActiveEncodings", {}, method="DELETE")

	def segments(self):
		return self.mock.requests_for("/Videos/%s/hls1/main/0.ts" % MOVIE_ID)

	def stopped(self):
		return [r["query"].get("PlaySessionId") for r in self.mock.requests_for("/Videos/ActiveEncodings")]

	def assertThroughTheServer(self, playerData):
		requests = self.master_requests()
		self.assertEqual(len(requests), 1)
		self.assertIn("/Videos/%s/main.m3u8" % MOVIE_ID, playerData["playUrl"])
		self.assertEqual((playerData["throughServer"], playerData["audioOnlyTranscode"], playerData["playbackType"]), (True, False, "1"))
		self.assertEqual([one for one in self.said if one[0] == "E"], [])
		return requests[0]["query"]

	def assertAsItAlwaysDid(self, detail, asked=0, **kwargs):
		"""The playback data is the one of a plugin that never heard of this:
		the only things that may differ are the ids each playback is given."""
		playerData = self.play(detail, **kwargs)
		self.assertEqual(len(self.master_requests()), asked)
		self.assertFalse(playerData["throughServer"])
		setting = helpers.get_config().plugins.dreamfin.tsThroughServer
		was, setting.value = setting.value, "never"
		before = self.play(detail, **kwargs)
		setting.value = was
		self.assertEqual(len(self.master_requests()), asked)
		for data in (playerData, before):
			self.assertTrue(data.pop("transcodingSession"))
		self.assertEqual(playerData, before)
		self.assertTrue(playerData["playUrl"].startswith(dts.DIRECT % detail["Id"]), playerData["playUrl"])
		self.assertEqual((playerData["playbackType"], playerData["originalUrl"]), (self.PLAYBACK, ""))
		return playerData


class TestTheRequest(TsTestCase):

	def test_all_of_it_is_copied(self):
		q = self.assertThroughTheServer(self.play(ts_title("h264", "ac3")))
		self.assertEqual((q.get("VideoCodec"), q.get("AllowVideoStreamCopy"), q.get("AllowInterlacedVideoStreamCopy")), (["h264"], ["true"], ["true"]))
		self.assertEqual((q.get("AudioCodec"), q.get("AllowAudioStreamCopy"), q.get("AudioStreamIndex")), (["ac3"], ["true"], ["1"]))
		self.assertEqual((q.get("SegmentContainer"), q.get("MediaSourceId"), q.get("DeviceId")), (["ts"], ["src-0"], [self.lib.g_sessionID]))

	def test_nothing_makes_the_server_re_encode(self):
		q = self.assertThroughTheServer(self.play(ts_title()))
		for name in ("VideoBitrate", "MaxWidth", "MaxHeight", "SubtitleStreamIndex", "SubtitleMethod", "AudioChannels", "AudioBitrate"):
			self.assertNotIn(name, q)

	def test_every_codec_that_was_seen_copied(self):
		for videoCodec in ("h264", "HEVC", "mpeg2video"):
			for audioCodec in ("ac3", "EAC3", "dts", "MP2"):
				plan = None
				self.play(ts_title(videoCodec, audioCodec))
				plan = self.lib._transportStreamPlan()
				self.assertEqual(plan, (videoCodec.lower(), "1", audioCodec.lower()))

	def test_the_recording_of_a_broadcast_with_mp2(self):
		"""Seen on a box (2027-01-01): read from its file, the first jump
		ended it and it was left as watched."""
		q = self.assertThroughTheServer(self.play(ts_title("h264", "mp2")))
		self.assertEqual((q.get("VideoCodec"), q.get("AllowVideoStreamCopy"), q.get("AllowInterlacedVideoStreamCopy")), (["h264"], ["true"], ["true"]))
		self.assertEqual((q.get("AudioCodec"), q.get("AllowAudioStreamCopy"), q.get("AudioStreamIndex")), (["mp2"], ["true"], ["1"]))

	def test_a_recording_whose_sound_is_stream_0(self):
		"""Seen on a box (2027-01-01): an SD recording, MPEG-2 and MP2, that
		both servers list with the sound as stream 0 and the video as stream 1.
		The 0 has to reach the server as it is."""
		sound = dict(dts._audio(0, "mp2", "German", language="deu"), Profile=None)
		version = dict(dts._source("src-0", [sound, dts._video("mpeg2video", 1)], defaultAudio=0), Container="ts", Protocol="File", VideoType="VideoFile")
		q = self.assertThroughTheServer(self.play(dts._title(MOVIE_ID, version)))
		self.assertEqual((q.get("VideoCodec"), q.get("AudioCodec"), q.get("AudioStreamIndex")), (["mpeg2video"], ["mp2"], ["0"]))

	def test_the_track_picked_in_the_audio_dialog(self):
		detail = ts_title("h264", "aac")
		self.serve(detail)
		self.pick_audio(detail, "English")
		q = self.assertThroughTheServer(self.play(detail))
		self.assertEqual((q.get("AudioCodec"), q.get("AudioStreamIndex")), (["eac3"], ["2"]))

	def test_by_either_servers_name_for_it(self):
		for container in ("ts", "mpegts"):
			self.play(ts_title(container=container))
			self.assertIsNotNone(self.lib._transportStreamPlan(), container)

	def test_the_server_is_told_and_the_encode_stopped_like_any_other(self):
		playerData = self.play(ts_title())
		q = self.assertThroughTheServer(playerData)
		self.lib.reportPlaybackStart(MOVIE_ID)
		report = self.mock.requests_for("/Sessions/Playing")[-1]["body"]
		self.assertEqual((report["PlayMethod"], [report["PlaySessionId"]]), ("Transcode", q.get("PlaySessionId")))
		self.assertEqual(playerData["transcodingSession"], report["PlaySessionId"])
		self.assertIn(dts.DIRECT % MOVIE_ID, playerData["originalUrl"])

	def test_the_title_after_it_starts_clean(self):
		self.play(ts_title())
		playerData = self.play(dts.ac3_first_title(OTHER_ID))
		self.assertPlaysTheOriginalFile(playerData, OTHER_ID)
		self.assertFalse(playerData["throughServer"])
		self.lib.reportPlaybackStart(OTHER_ID)
		self.assertEqual(self.mock.requests_for("/Sessions/Playing")[-1]["body"]["PlayMethod"], "DirectStream")


class TestWhatStaysAsItWas(TsTestCase):

	def test_a_film_that_is_not_a_ts(self):
		for container in ("mkv", "m2ts", "mts"):  # the last two: not measured
			self.assertAsItAlwaysDid(ts_title(container=container))

	def test_sound_nobody_saw_copied(self):
		for audioCodec in ("aac", "mp3", "mp1", "truehd", "aac_latm", ""):
			self.assertAsItAlwaysDid(ts_title(audioCodec=audioCodec))

	def test_dts_other_than_the_plain_one(self):
		for profile in ("DTS-HD MA", "DTS-HD HRA", "DTS Express", "DTS:X"):
			self.assertAsItAlwaysDid(ts_title(audioCodec="dts", profile=profile))
		detail = ts_title(audioCodec="dts")
		del detail["MediaSources"][0]["MediaStreams"][1]["Profile"]
		self.assertAsItAlwaysDid(detail)

	def test_video_no_box_reads_out_of_a_ts(self):
		for videoCodec in ("vc1", "mpeg4", "av1", ""):
			self.assertAsItAlwaysDid(ts_title(videoCodec=videoCodec))

	def test_no_sound_or_no_video_at_all(self):
		for kind in ("Audio", "Video"):
			detail = ts_title()
			detail["MediaSources"][0]["MediaStreams"] = [s for s in detail["MediaSources"][0]["MediaStreams"] if s["Type"] != kind]
			self.assertAsItAlwaysDid(detail)

	def test_a_subtitle_picked_for_it(self):
		"""It is handed over next to the file, and the stream has none."""
		detail = ts_title()
		self.mock.add_raw("/Videos/%s/src-0/Subtitles/3/Stream.srt" % MOVIE_ID, "application/x-subrip", "1\n00:00:01,000 --> 00:00:02,000\nx\n")
		self.serve(detail)
		self.pick_subtitle(detail, "English (SUBRIP)")
		setting = helpers.get_config().plugins.dreamfin.tsThroughServer
		for setting.value in ("auto", "always"):
			self.play(detail)
			self.assertIsNone(self.lib._transportStreamPlan())
		self.assertEqual(self.master_requests(), [])

	def test_but_not_one_picked_for_another_title(self):
		other = ts_title(itemId=OTHER_ID)
		self.serve(other)
		self.pick_subtitle(other, "English (SUBRIP)")
		self.assertThroughTheServer(self.play(ts_title()))

	def test_an_extra(self):
		self.assertAsItAlwaysDid(ts_title(), extra=True)

	def test_what_is_not_a_file_of_the_server(self):
		self.assertAsItAlwaysDid(ts_title(Protocol="Http"))


class TestABoxThatKeepsItsPlace(TsTestCase):

	LOSES = False

	def test_it_plays_the_file(self):
		self.assertAsItAlwaysDid(ts_title())

	def test_unless_it_is_told_to(self):
		helpers.get_config().plugins.dreamfin.tsThroughServer.value = "always"
		self.assertThroughTheServer(self.play(ts_title()))


class TestToldNeverTo(TsTestCase):

	SETTING = "never"

	def test_it_plays_the_file(self):
		self.assertAsItAlwaysDid(ts_title())


class TestTheSettingItself(unittest.TestCase):

	def test_it_comes_as_auto_and_is_on_no_screen(self):
		self.assertEqual(helpers.get_config().plugins.dreamfin.tsThroughServer.default, "auto")
		for name in os.listdir(dts.SRC):
			if name.endswith(".py") and name not in ("__init__.py", "DP_EmbyLibrary.py"):
				with open(os.path.join(dts.SRC, name), "rb") as handle:
					self.assertNotIn(b"tsThroughServer", handle.read(), name)


class TestTheDtsOptionComesFirst(TsTestCase):

	OPTION = True

	def test_its_dts_is_converted(self):
		q = self.assertConverts(self.play(ts_title(audioCodec="dts")))
		self.assertEqual((q.get("AudioCodec"), q.get("AllowAudioStreamCopy")), (["ac3"], ["false"]))

	def test_and_its_ac3_is_copied(self):
		self.assertThroughTheServer(self.play(ts_title(audioCodec="ac3")))


class TestTranscodedPlayback(TsTestCase):

	PLAYBACK = "1"

	def test_it_is_still_the_full_transcode(self):
		playerData = self.play(ts_title())
		self.assertFalse(playerData["throughServer"])
		self.assertIn("VideoBitrate", self.master_requests()[0]["query"])


class TestDirectLocal(TsTestCase):

	PLAYBACK = "2"

	def test_it_plays_the_file(self):
		self.assertAsItAlwaysDid(ts_title())


class TestAServerThatDoesNotServeIt(TsTestCase):
	"""Asked before the player is: the file is there all the same."""

	def refused(self, asked=1):
		detail = ts_title()
		playerData = self.assertAsItAlwaysDid(detail, asked=asked)
		self.assertEqual(self.stopped()[:1], [self.master_requests()[0]["query"]["PlaySessionId"]])
		self.assertTrue([text for level, text in self.said if level == "W" and "original file" in text])
		return playerData

	def test_the_playlist(self):
		for status in (401, 403, 500):
			self.mock.requests[:] = []
			self.mock.add_error("/Videos/%s/main.m3u8" % MOVIE_ID, status)
			self.refused()

	def test_the_master_playlist(self):
		self.mock.add_error("/Videos/%s/master.m3u8" % MOVIE_ID, 403)
		self.refused(asked=2)  # once to start it, once as the player would

	def test_its_first_segment(self):
		self.mock.add_error("/Videos/%s/hls1/main/0.ts" % MOVIE_ID, 500)
		self.refused()

	def test_an_answer_that_is_no_playlist(self):
		self.mock.add_raw("/Videos/%s/main.m3u8" % MOVIE_ID, "text/html", "<html>")
		self.refused()

	def test_one_that_does(self):
		self.assertThroughTheServer(self.play(ts_title()))
		self.assertEqual((len(self.segments()), self.stopped(), self.said), (1, [], []))


class TestJellyfin(TsTestCase):

	SERVER = "jellyfin"

	def test_no_segment_is_asked_for(self):
		"""It would start a second conversion next to the player's."""
		self.mock.add_raw("/Videos/%s/stream.mkv" % MOVIE_ID, "video/mp2t", "G")
		playerData = self.play(ts_title(VideoType=""))
		self.assertThroughTheServer(playerData)
		self.assertEqual(self.segments(), [])


class TestAServerThatReEncodesIt(TsTestCase):

	def test_no_more_of_that(self):
		self.assertThroughTheServer(self.play(ts_title()))
		self.lib.playTransportStreamsAsTheyAre()
		self.assertAsItAlwaysDid(ts_title(), asked=1)


class TestTheGuard(dts._GuardTest):
	"""The player's side: the title starts over, from the file itself."""

	def setUp(self):
		dts._GuardTest.setUp(self)
		self.done = []
		done = self.done

		class _Navigation(object):
			stopService = staticmethod(lambda: done.append("service stopped"))

		class _Session(object):
			nav = _Navigation

		self.player.session = _Session
		self.player.plexInstance.playTransportStreamsAsTheyAre = lambda: done.append("no more of that")
		for name in ("handleProgress", "stopTranscoding", "forgetWinding", "playMedia"):
			setattr(self.player, name, lambda name=name: done.append(name))
		handlers, _attributes, _scope = self.handlers(("playTheFileItself",))
		self.player.playTheFileItself = lambda: handlers["playTheFileItself"](self.player)
		self.player.throughServer = True
		self.player.media_id = MOVIE_ID
		self.player.resume = False
		self.player.startCopyGuard()

	def handlers(self, names):
		was, dts.HANDLERS = dts.HANDLERS, names
		try:
			return dts._compile_handlers({"printl": lambda *args, **kwargs: None, "COPY_GUARD_MS": 0, "COPY_GUARD_TRIES": 0,
				"MessageBox": type("_Box", (object,), {"TYPE_YESNO": 0}), "_": lambda text: text})
		finally:
			dts.HANDLERS = was

	def test_copied_it_is_left_alone(self):
		self.the_server_answers(True)
		self.assertEqual(self.done, [])
		self.assertNothingHappened()

	def test_re_encoded_the_file_itself_is_played(self):
		self.the_server_answers(False)
		self.assertEqual(self.done, ["no more of that", "handleProgress", "stopTranscoding", "forgetWinding", "service stopped", "playMedia"])
		self.assertNothingHappened()  # no message, and the player stays
		self.assertIsNone(self.player.copyGuard)

	def test_the_resume_question_is_not_put_twice(self):
		"""Seen on a box (2027-01-01): "yes" to resuming, six seconds played,
		and the title that started again from its file asked once more."""
		handlers, _attributes, _scope = self.handlers(("checkResume",))
		asked, played = [], []
		self.player.session.openWithCallback = staticmethod(lambda *args: asked.append(args))
		self.player.play = lambda resume=False: played.append(resume)
		self.player.resumeMode, self.player.forceResume, self.player.handleResume = True, False, None

		def check(stamp):
			handlers["checkResume"](self.player, stamp)

		self.player.resume = True
		self.the_server_answers(False)
		check(499000)
		self.assertEqual((asked, played), ([], [True]))
		# that answer was for that start only
		check(499000)
		self.assertEqual((len(asked), played), (1, [True]))
		# "no" stands as well, and so does a title the server no longer has a place for
		self.player.resume = False
		self.player.playTheFileItself()
		check(499000)
		self.player.resume = True
		self.player.playTheFileItself()
		check(0)
		self.assertEqual((len(asked), played), (1, [True, False, False]))
		# never carried to another title
		self.player.playTheFileItself()
		self.player.media_id = "another"
		check(499000)
		self.assertEqual((len(asked), played), (2, [True, False, False]))
		self.assertIsNone(self.player.resumeAnswered)

	def test_a_dialog_on_top_is_waited_for(self):
		self.player.execing = False
		self.the_server_answers(False)
		self.assertEqual((self.done, self.timer.started[-1]), ([], (self.ms, True)))

	def test_a_server_that_does_not_say_is_left_alone(self):
		for _try in range(self.tries):
			self.the_server_answers(None)
		self.assertEqual(self.done, [])

	def test_an_answer_for_the_title_before(self):
		self.timer.fire()
		self.player.transcodingSession = "playback-2"
		self.threads[-1][1](False, None)
		self.assertEqual(self.done, [])


class TestItIsWiredIn(unittest.TestCase):

	def test_the_player_learns_it_from_the_playback_data(self):
		# .get(): playback data built before this existed carries no such key
		self.assertIn("self.throughServer = bool(self.playbackData.get('throughServer'))", dts._method_source("setPlayerData"))

	def test_its_playback_is_watched(self):
		self.assertTrue(re.search(r"if self\.audioOnlyTranscode or self\.throughServer:\n\t+self\.startCopyGuard\(\)\n", dts._method_source("play")))


if __name__ == "__main__":
	unittest.main()
