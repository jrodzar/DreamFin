# -*- coding: utf-8 -*-
"""Opening a library asks the server, and leaves nothing on the box.

"Use Cache for Sections" saved each list in a file under "Cache Folder Path"
the first time it was opened. Nothing read that file back: with the option on
a library opened no faster, and the box kept one file for each kind of
library. The option and its folder are no longer offered in the settings, and
the "Systemcheck" entry that deleted those files is no longer in the menu. The
code behind them is kept, uncalled, as inherited from DreamPlex. A box that
still has the option on in its settings, or an old file in the old folder, has
to behave like any other.

DP_LibMain cannot be imported offline (it is an enigma2 Screen), so these
tests compile its real methods out of the source and run them on a stand-in,
the way test_main_menu_autostart does. They check what the user would get -
which list is shown, what is left on the box - and not how it is written.
"""
from __future__ import absolute_import

import ast
import os
import pickle
import re
import shutil
import sys
import tempfile
import unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
LIB_MAIN = os.path.join(SRC, "DP_LibMain.py")
SETTINGS = os.path.join(SRC, "DP_Settings.py")


class _Value(object):
	def __init__(self, value):
		self.value = value


class _Backend(object):
	"""The server: it remembers what it was asked and answers with its list."""
	def __init__(self):
		self.asked = []
		self.answer = (["a film"], {"title": "Films"})

	def __getattr__(self, name):
		if not name.startswith("get"):
			raise AttributeError(name)

		def ask(url, **kwargs):
			self.asked.append((name, url))
			return self.answer
		return ask


def _class_node(path, name):
	with open(path, "rb") as handle:
		tree = ast.parse(handle.read(), filename=path)
	for node in tree.body:
		if isinstance(node, ast.ClassDef) and node.name == name:
			return node
	raise AssertionError("class %s not found in %s" % (name, os.path.basename(path)))


def _compile_methods(path, cls, namespace):
	methods = {}
	for node in cls.body:
		if not isinstance(node, ast.FunctionDef) or node.name == "__init__":
			continue
		if sys.version_info >= (3, 8):
			module = ast.Module(body=[node], type_ignores=[])
		else:
			module = ast.Module(body=[node])
		scope = dict(namespace)
		exec(compile(module, path, "exec"), scope)
		methods[node.name] = scope[node.name]
	return methods


class LibraryTestCase(unittest.TestCase):
	def setUp(self):
		self.folder = tempfile.mkdtemp(prefix="dreamfin-cache-")
		self.addCleanup(shutil.rmtree, self.folder, True)
		self.backend = backend = _Backend()

		class _Singleton(object):
			def getBackendInstance(self, instance=None):
				return backend

		# the settings of a box that had the option on, as an update finds them
		class _Config(object):
			class plugins(object):
				class dreamfin(object):
					useCache = _Value(True)
					cachefolderpath = _Value(self.folder + os.sep)

		# os and pickle are what the cache code reaches for: with them in
		# reach, a call to it that came back shows as a file on the box or as
		# a stale list on screen, and not as a NameError
		namespace = {
			"printl": lambda *args, **kwargs: None,
			"Singleton": _Singleton,
			"config": _Config,
			"os": os,
			"pickle": pickle,
		}
		methods = _compile_methods(LIB_MAIN, _class_node(LIB_MAIN, "DP_LibMain"), namespace)
		self.library = type("Library", (object,), methods)()

	def _films(self, **more):
		entry = {"contentUrl": "/films", "type": "movie", "key": "all"}
		entry.update(more)
		return entry


class TestTheListIsTheServers(LibraryTestCase):
	def test_what_the_server_answers_is_what_is_shown(self):
		self.assertEqual(self.library.loadLibraryData(self._films(), False), (["a film"], {"title": "Films"}))
		self.assertEqual(self.backend.asked, [("getMoviesFromSection", "/films")])

	def test_each_visit_asks_again(self):
		self.library.loadLibraryData(self._films(), False)
		self.backend.answer = (["a film", "one added since"], {"title": "Films"})
		self.assertEqual(self.library.loadLibraryData(self._films(), False)[0], ["a film", "one added since"])
		self.assertEqual(len(self.backend.asked), 2)

	def test_a_refresh_asks_the_same_way(self):
		self.assertEqual(self.library.loadLibraryData(self._films(), True), (["a film"], {"title": "Films"}))
		self.assertEqual(self.backend.asked, [("getMoviesFromSection", "/films")])


class TestNothingIsLeftOnTheBox(LibraryTestCase):
	def test_opening_a_library_writes_no_file(self):
		self.library.loadLibraryData(self._films(), False)
		self.library.loadLibraryData(self._films(), True)
		self.assertEqual(os.listdir(self.folder), [], "a list was saved on the box")

	def test_a_file_from_an_older_version_is_not_shown(self):
		# as the old code named it, for an entry that said to read it
		with open(os.path.join(self.folder, "abc_movie.cache"), "wb") as handle:
			pickle.dump((["a film deleted since"], {"title": "Films"}), handle, 2)
		shown = self.library.loadLibraryData(self._films(source="cache", uuid="abc"), False)
		self.assertEqual(shown[0], ["a film"])
		self.assertEqual(self.backend.asked, [("getMoviesFromSection", "/films")])


class TestEachKindOfListAsksForItsOwn(LibraryTestCase):
	def _asked_for(self, entry):
		del self.backend.asked[:]
		self.library.loadLibraryData(entry, False)
		return self.backend.asked

	def test_a_section_by_its_type(self):
		for kind, question in (("movie", "getMoviesFromSection"), ("show", "getShowsFromSection"), ("artist", "getMusicByArtist"), ("mixed", "getMixedContentFromSection")):
			self.assertEqual(self._asked_for({"contentUrl": "/s", "type": kind, "key": "all"}), [(question, "/s")], kind)

	def test_a_level_below_by_where_it_goes(self):
		for coming, going, question in (
			("ShowShows", "ShowSeasons", "getSeasonsOfShow"),
			("ShowSeasons", "ShowEpisodes", "getEpisodesOfSeason"),
			("ShowShows", "ShowEpisodesDirect", "getEpisodesOfSeason"),
			("ShowMovies", "ShowDirectory", "getMoviesFromSection"),
			("ShowAlbums", "ShowDirectory", "getMusicByAlbum"),
			("ShowAlbums", "ShowTracks", "getMusicTracks"),
		):
			entry = {"contentUrl": "/below", "currentViewMode": coming, "nextViewMode": going}
			self.assertEqual(self._asked_for(entry), [(question, "/below")], (coming, going))


class TestTheSettingsDoNotOfferIt(unittest.TestCase):
	def setUp(self):
		with open(SETTINGS, "rb") as handle:
			self.source = handle.read()

	def _offered(self):
		"""The setting behind each row the screen builds."""
		offered = set()
		for node in ast.walk(ast.parse(self.source, filename=SETTINGS)):
			if not isinstance(node, ast.Call) or getattr(node.func, "id", None) != "getConfigListEntry":
				continue
			if len(node.args) > 1 and isinstance(node.args[1], ast.Attribute):
				offered.add(node.args[1].attr)
		return offered

	def test_neither_row_is_offered(self):
		offered = self._offered()
		# the rows next to them are found: the screen was read
		self.assertTrue(offered >= set(["usePicCache", "configfolderpath", "playerTempPath"]), sorted(offered))
		self.assertEqual(offered & set(["useCache", "cachefolderpath"]), set())

	def test_the_screen_does_not_look_for_a_row_it_does_not_build(self):
		# OK on any path row walks a chain of "cur == self.<row>": one that
		# named a row no longer built would end in an AttributeError
		text = self.source.decode("utf-8")
		self.assertFalse("cachefolderpath" in text, "the settings screen still names the cache folder row")
		self.assertFalse("useCache" in text, "the settings screen still names the section cache")


class TestNoSettingIsReadThatIsNotThere(unittest.TestCase):
	"""A setting taken out of __init__.py and still read somewhere is a crash
	on the box the first time that line runs - and no import here would show
	it, since none of these screens can be imported offline."""

	READ = re.compile(r"config\.plugins\.dreamfin\.([A-Za-z_][A-Za-z0-9_]*)")
	SET = re.compile(r"^[ \t]*config\.plugins\.dreamfin\.([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[^=]", re.M)
	# what every settings section has of its own
	OF_THE_SECTION = set(["save", "load"])

	def test_every_setting_read_is_defined(self):
		defined, read = set(), {}
		for name in sorted(os.listdir(SRC)):
			if not name.endswith(".py"):
				continue
			with open(os.path.join(SRC, name), "rb") as handle:
				text = handle.read().decode("utf-8")
			defined.update(self.SET.findall(text))
			for setting in self.READ.findall(text):
				read.setdefault(setting, name)
		self.assertTrue(len(defined) > 20, "the settings were not found: %r" % sorted(defined))
		missing = dict((setting, where) for setting, where in read.items() if setting not in defined | self.OF_THE_SECTION)
		self.assertEqual(missing, {})


if __name__ == "__main__":
	unittest.main()
