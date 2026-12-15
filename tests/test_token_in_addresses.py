# -*- coding: utf-8 -*-
"""The session token inside the addresses handed to whoever cannot send
headers: the box's media player and the image downloader.

Emby reads it as api_key. A Jellyfin with legacy authorization switched off -
what Jellyfin 12 ships with - answers 401 to that name and reads ApiKey. The
playlists of a transcode ask for it, so "Transcoded" playback and the DTS
conversion stayed black there, with no message, while every menu - whose
requests carry headers - loaded as ever. Each server ignores the name it does
not know and copies both into the playlists it writes (measured on Emby 4.10
and Jellyfin 12.4 on 2026-12-15, asking the way a player does: no headers).

What these tests pin:

  * every address the backend hands out carries the token under BOTH names;
  * never the same name twice, whatever the server already wrote into the
    playlist line, and however it spelled it;
  * the subtitle file behind "&suburi=" still goes without one;
  * no other place in src/ writes the token into an address by hand.
"""
from __future__ import absolute_import

import io
import os
import re
import unittest

try:
	from urllib.parse import urlparse, parse_qsl
except ImportError:  # py2
	from urlparse import urlparse, parse_qsl

from tests import helpers
from tests.embymock import MockEmby
from tests.test_dts_to_ac3 import DtsTestCase, MOVIE_ID, SRC, dts_title

helpers.setup_environment()

from src.DP_EmbyLibrary import IMAGE_SIZE_PLACEHOLDER, TOKEN_QUERY_NAMES  # noqa: E402

AUTH_PATH = "/Users/AuthenticateByName"
# spelled out here, not read from the code: a test that took the names from
# TOKEN_QUERY_NAMES would agree with whatever that came to say
BOTH_NAMES = ["ApiKey", "api_key"]
EMBY_UID = "user0000000000000000000000000001"
BASE = "http://server.example/Videos/1/stream"


def token_pairs(url):
	"""(name, value) of every query parameter of url that is a token name,
	read the way the servers read names: whatever their case."""
	known = [name.lower() for name in BOTH_NAMES]
	return [(name, value) for name, value in parse_qsl(urlparse(url).query, keep_blank_values=True)
			if name.lower() in known]


class TokenTestCase(unittest.TestCase):

	def setUp(self):
		self.mock = MockEmby().start()
		self.addCleanup(self.mock.stop)
		self.mock.add_json(AUTH_PATH, helpers.fixture_json("auth_ok_emby.json"), method="POST")
		self.mock.add_json("/System/Info/Public", helpers.fixture_json("system_info_public_emby.json"))
		self.lib = helpers.make_emby_instance(self.mock)
		self.assertTrue(self.lib.authenticate())
		self.token = self.lib.g_accessToken
		self.assertTrue(self.token)
		self.lib.g_currentMediaSourceId = "src-0"

	def assertCarriesTheTokenOnceUnderEachName(self, url, token=None):
		pairs = token_pairs(url)
		# whatever the case the server wrote a name in: it is the same name
		self.assertEqual(sorted(name.lower() for name, _value in pairs),
						sorted(name.lower() for name in BOTH_NAMES), url)
		for _name, value in pairs:
			self.assertEqual(value, token or self.token)


class TestTheNames(unittest.TestCase):

	def test_the_one_emby_reads_and_the_one_jellyfin_12_reads(self):
		# measured on both: Emby answers 401 to ApiKey alone, Jellyfin 12.4
		# (legacy authorization off) answers 401 to api_key alone
		self.assertEqual(sorted(TOKEN_QUERY_NAMES), BOTH_NAMES)


class TestTheRule(TokenTestCase):
	"""appendTokenToUrl: each name the address lacks, and only those."""

	def test_an_address_with_no_query_gets_one(self):
		self.assertEqual(self.lib.appendTokenToUrl(BASE),
						"%s?api_key=%s&ApiKey=%s" % (BASE, self.token, self.token))

	def test_an_address_with_a_query_keeps_it(self):
		self.assertEqual(self.lib.appendTokenToUrl(BASE + "?static=true"),
						"%s?static=true&api_key=%s&ApiKey=%s" % (BASE, self.token, self.token))

	def test_twice_is_once(self):
		once = self.lib.appendTokenToUrl(BASE + "?static=true")
		self.assertEqual(self.lib.appendTokenToUrl(once), once)
		self.assertCarriesTheTokenOnceUnderEachName(once)

	def test_an_address_with_only_the_emby_name_gains_the_other(self):
		url = "%s?static=true&api_key=%s" % (BASE, self.token)
		self.assertEqual(self.lib.appendTokenToUrl(url), "%s&ApiKey=%s" % (url, self.token))

	def test_an_address_with_only_the_jellyfin_name_gains_the_other(self):
		url = "%s?ApiKey=%s&static=true" % (BASE, self.token)
		self.assertEqual(self.lib.appendTokenToUrl(url), "%s&api_key=%s" % (url, self.token))

	def test_a_name_counts_however_the_server_spelled_it(self):
		# both servers read names whatever their case: "apikey" IS ApiKey to
		# Jellyfin, and a second one beside it is the same name sent twice
		for spelled, gained in (("apikey", "api_key"), ("APIKEY", "api_key"),
								("API_KEY", "ApiKey"), ("Api_Key", "ApiKey")):
			url = "%s?%s=%s" % (BASE, spelled, self.token)
			self.assertEqual(self.lib.appendTokenToUrl(url), "%s&%s=%s" % (url, gained, self.token), spelled)

	def test_it_goes_by_the_name_of_the_parameter_not_by_what_the_address_contains(self):
		# the rule used to be '"api_key=" in url', which these would satisfy
		for query in ("tag=api_key=x", "my_api_key=1", "note=ApiKey=x&xApiKey=2"):
			resolved = self.lib.appendTokenToUrl("%s?%s" % (BASE, query))
			self.assertCarriesTheTokenOnceUnderEachName(resolved)
			self.assertTrue(resolved.startswith("%s?%s&" % (BASE, query)), resolved)

	def test_nothing_to_add_without_a_token(self):
		self.lib.g_accessToken = ""
		self.assertEqual(self.lib.appendTokenToUrl(BASE + "?static=true"), BASE + "?static=true")

	def test_no_address_no_token(self):
		self.assertEqual(self.lib.appendTokenToUrl(""), "")
		self.assertIsNone(self.lib.appendTokenToUrl(None))


class TestEveryAddress(TokenTestCase):
	"""What leaves the backend for a player or a downloader."""

	def master(self, body):
		self.mock.add_raw("/Videos/%s/master.m3u8" % MOVIE_ID, "application/x-mpegURL", body)

	def test_the_original_file(self):
		detail = dts_title()
		self.mock.add_json("/Users/%s/Items/%s" % (EMBY_UID, MOVIE_ID), detail)
		self.lib.setPlaybackType("0")
		self.lib.getMediaOptionsToPlay(MOVIE_ID, self.lib.g_address, False, myType="Video")
		playerData = self.lib.playLibraryMedia(MOVIE_ID, "http://ignored/Videos/%s/stream.mkv?Static=true" % MOVIE_ID)
		self.assertFalse(playerData["audioOnlyTranscode"])
		self.assertCarriesTheTokenOnceUnderEachName(playerData["playUrl"])

	def test_the_theme_of_a_series(self):
		self.mock.add_json("/Items/series001/ThemeSongs", helpers.fixture_json("theme_songs_emby.json"))
		self.assertCarriesTheTokenOnceUnderEachName(self.lib.getThemeUrl("series001"))

	def test_the_master_playlist_is_asked_for_with_both(self):
		self.master("#EXTM3U\nmain.m3u8\n")
		self.lib.transcode(MOVIE_ID, "http://ignored")
		query = self.mock.requests_for("/Videos/%s/master.m3u8" % MOVIE_ID)[0]["query"]
		# one value each: a name sent twice would arrive as two
		self.assertEqual(query.get("api_key"), [self.token])
		self.assertEqual(query.get("ApiKey"), [self.token])

	def test_the_stream_of_a_transcode_when_the_server_wrote_no_token_in_its_line(self):
		self.master("#EXTM3U\nmain.m3u8?VideoCodec=h264\n")
		resolved = self.lib.transcode(MOVIE_ID, "http://ignored")
		self.assertIn("/Videos/%s/main.m3u8" % MOVIE_ID, resolved)
		self.assertCarriesTheTokenOnceUnderEachName(resolved)

	def test_the_stream_of_a_transcode_when_the_server_copied_both_into_its_line(self):
		# what Emby 4.10 and Jellyfin 12.4 do with the names they were asked with
		self.master("#EXTM3U\nmain.m3u8?VideoCodec=h264&api_key=%s&ApiKey=%s\n" % (self.token, self.token))
		resolved = self.lib.transcode(MOVIE_ID, "http://ignored")
		self.assertCarriesTheTokenOnceUnderEachName(resolved)
		self.assertTrue(resolved.endswith("main.m3u8?VideoCodec=h264&api_key=%s&ApiKey=%s" % (self.token, self.token)), resolved)

	def test_the_stream_of_a_transcode_when_the_server_wrote_only_one(self):
		for line, gained in (("main.m3u8?api_key=%s" % self.token, "ApiKey"),
							("main.m3u8?ApiKey=%s" % self.token, "api_key"),
							("main.m3u8?apikey=%s" % self.token, "api_key")):
			self.master("#EXTM3U\n%s\n" % line)
			resolved = self.lib.transcode(MOVIE_ID, "http://ignored")
			self.assertCarriesTheTokenOnceUnderEachName(resolved)
			self.assertTrue(resolved.endswith("%s&%s=%s" % (line, gained, self.token)), resolved)

	def test_the_master_address_itself_when_the_server_does_not_answer(self):
		# no route registered -> the master address is what the player gets
		resolved = self.lib.transcode(MOVIE_ID, "http://ignored")
		self.assertIn("/Videos/%s/master.m3u8" % MOVIE_ID, resolved)
		self.assertCarriesTheTokenOnceUnderEachName(resolved)

	def test_the_progressive_stream(self):
		self.lib.g_serverConfig.progressiveTranscode.value = True
		resolved = self.lib.transcode(MOVIE_ID, "http://ignored")
		self.assertIn("/Videos/%s/stream.ts" % MOVIE_ID, resolved)
		self.assertCarriesTheTokenOnceUnderEachName(resolved)

	def test_an_image(self):
		url = self.lib.getImageUrl("item1", "Primary", "tag1")
		self.assertCarriesTheTokenOnceUnderEachName(url)
		# the UI replaces the placeholder, verbatim, with the real size: it
		# stays the last thing in the address
		self.assertTrue(url.endswith(IMAGE_SIZE_PLACEHOLDER), url)
		sized = url.replace(IMAGE_SIZE_PLACEHOLDER, "&maxWidth=195&maxHeight=268")
		self.assertCarriesTheTokenOnceUnderEachName(sized)
		self.assertIn("tag=tag1", sized)

	def test_an_image_without_a_tag(self):
		url = self.lib.getImageUrl("item1")
		self.assertCarriesTheTokenOnceUnderEachName(url)
		self.assertTrue(url.endswith(IMAGE_SIZE_PLACEHOLDER), url)

	def test_an_image_with_no_token_to_give(self):
		self.lib.g_accessToken = ""
		url = self.lib.getImageUrl("item1", "Primary", "tag1")
		self.assertEqual(token_pairs(url), [])
		self.assertTrue(url.endswith("?tag=tag1" + IMAGE_SIZE_PLACEHOLDER), url)


class TestTheDtsConversion(DtsTestCase):
	"""Streamed playback of a DTS title with the option on: an HLS stream too."""

	def assertBoth(self, url):
		token = self.lib.g_accessToken
		pairs = token_pairs(url)
		self.assertEqual(sorted(name for name, _value in pairs), BOTH_NAMES, url)
		self.assertEqual([value for _name, value in pairs], [token, token])

	def test_the_master_playlist_is_asked_for_with_both(self):
		self.play(dts_title())
		query = self.master_requests()[0]["query"]
		self.assertEqual(query.get("api_key"), [self.lib.g_accessToken])
		self.assertEqual(query.get("ApiKey"), [self.lib.g_accessToken])

	def test_the_stream_the_player_gets(self):
		playerData = self.play(dts_title())
		self.assertTrue(playerData["audioOnlyTranscode"])
		self.assertIn("/Videos/%s/main.m3u8" % MOVIE_ID, playerData["playUrl"])
		self.assertBoth(playerData["playUrl"])

	def test_the_stream_the_player_gets_when_the_server_copied_both_into_its_line(self):
		token = self.lib.g_accessToken
		self.master("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=640000\n"
			"main.m3u8?VideoCodec=hevc&AllowVideoStreamCopy=true&api_key=%s&ApiKey=%s\n" % (token, token))
		playerData = self.play(dts_title())
		self.assertBoth(playerData["playUrl"])


class TestNoTokenWrittenByHand(unittest.TestCase):
	"""One place decides how the token is spelled inside an address. A second
	one, written by hand, is how an address ends up with a single name again."""

	BY_HAND = re.compile(r"api_?key\s*=", re.IGNORECASE)
	QUOTED_NAME = re.compile(r"""["']api_?key["']""", re.IGNORECASE)

	def sources(self):
		for name in sorted(os.listdir(SRC)):
			if name.endswith(".py"):
				with io.open(os.path.join(SRC, name), encoding="utf-8") as handle:
					for number, line in enumerate(handle, 1):
						yield "%s:%d" % (name, number), line

	def test_the_patterns_see_what_they_are_for(self):
		# the two lines this guard exists for, as they were written
		self.assertTrue(self.BY_HAND.search('params.append("api_key=" + self.g_accessToken)'))
		self.assertTrue(self.BY_HAND.search('return url + separator + "ApiKey=" + self.g_accessToken'))
		self.assertTrue(self.QUOTED_NAME.search('TOKEN_QUERY_NAMES = ("api_key", "ApiKey")'))
		self.assertFalse(self.BY_HAND.search("self.g_userId = self._userIdForApiKey()"))

	def test_no_source_line_spells_the_parameter_out(self):
		found = [where for where, line in self.sources() if self.BY_HAND.search(line)]
		self.assertEqual(found, [], "the token is written into an address by hand")

	def test_the_names_are_listed_in_one_place(self):
		found = [where for where, line in self.sources() if self.QUOTED_NAME.search(line)]
		self.assertEqual(len(found), 1, found)
		self.assertTrue(found[0].startswith("DP_EmbyLibrary.py:"), found)


if __name__ == "__main__":
	unittest.main()
