# -*- coding: utf-8 -*-
"""An answer that comes back once its screen is closed is dropped.

What a screen asks the server runs in a thread, and EXIT works meanwhile. When
enigma2 closes a screen it takes its session away, destroys its elements and
empties its __dict__ (Screen.doClose(), the same from OpenATV 6.4 to 8.0). The
answer then found a screen with nothing in it: every callback ended in an
exception in the log, and the player's only after it had set the version to
play in the backend, which the next title shares.
"""
from __future__ import absolute_import

import ast
import os
import unittest

try:
	from tests import helpers
	from tests.test_main_menu_autostart import _class_node, _compile_methods
	from tests.test_robustness import QueueingReactor
except ImportError:  # direct invocation from the tests directory
	import helpers
	from test_main_menu_autostart import _class_node, _compile_methods
	from test_robustness import QueueingReactor

helpers.setup_environment()

import src.__common__ as common

SRC = os.path.join(helpers.REPO_ROOT, "src")


def close(screen):
	"""What Screen.doClose() leaves of a screen."""
	del screen.session
	for name in list(screen):
		del screen[name]
	screen.__dict__.clear()


class _Value(object):
	def __init__(self, value):
		self.value = value


class _Config(object):
	class plugins(object):
		class dreamfin(object):
			summerizeSections = _Value(True)


class _Plugin(object):
	MENU_MOVIES, MENU_TVSHOWS, MENU_MUSIC, MENU_FILTER, MENU_SERVERFILTER = range(5)


class _MessageBox(object):
	TYPE_INFO = 1


class _Backend(object):
	"""Shared by every screen, as the real one: what a screen leaves in it
	stays for the next one."""

	def __init__(self):
		self.answer = None
		self.versions = []

	def _answered(self, *args, **kwargs):
		if isinstance(self.answer, Exception):
			raise self.answer
		return self.answer

	getSectionTypes = getAllSections = getSectionFilter = getMediaOptionsToPlay = _answered
	deleteItem = getThemeUrl = doRequest = playLibraryMedia = _answered

	def setSelectedVersion(self, version):
		self.versions.append(version)

	def setPlaybackType(self, playbackType):
		pass

	def getLastErrorMessage(self):
		return "no answer"

	def accentJustChanged(self):
		return False

	def mediaType(self, entry, server):
		return "http://test/" + entry["key"]


class _Session(object):
	def __init__(self):
		self.done = []
		self.nav = self

	def open(self, screen, text, *args, **kwargs):
		self.done.append(text)

	def stopService(self):
		pass

	def playService(self, service):
		self.done.append(service)


class _Widget(object):
	"""A label, a list, a title: it keeps what it is given."""

	current = ("A film", {"ratingKey": "1", "server": "test", "tagType": "Video"})

	def __init__(self):
		self.list, self.text = [], None

	def setText(self, text):
		self.text = text

	def setList(self, entries):
		self.list = entries

	def setIndex(self, index):
		pass

	def getCurrent(self):
		return self.current


class _Screen(dict):
	def __init__(self, backend):
		dict.__init__(self, [(name, _Widget()) for name in ("menu", "total", "listview", "mediaTitle")])
		self.session = _Session()
		self.did = self.session.done
		self.plexInstance = backend
		self.currentMenuDataDict, self.currentIndexDict = {}, {}
		# the list
		self.details = {"theme": "7"}
		self.contextItemId = "1"
		self.serverConfig = type("Entry", (object,), {"loadExtraData": _Value("1")})
		# the player
		self.listViewList, self.currentIndex, self.playerData = [_Widget.current], 0, {}
		self.playbackMode = "0"

	def _nothing(self, *args, **kwargs):
		pass

	startBusy = stopBusy = getBusyWidget = setTitle = refreshMenu = setPoster = _nothing

	def close(self, *args):
		self.did.append("close")

	def loadLibrary(self, entryData, forceUpdate):
		return self.plexInstance._answered()

	def getViewListData(self):
		self.did.append("reload")


VERSION = ("key", "file", None, None, None, None, None, "v1")  # one way to play a title


class TestAnAnswerForAClosedScreen(unittest.TestCase):

	def setUp(self):
		self.addCleanup(setattr, common, "reactor", common.reactor)
		self.backend = _Backend()
		singleton = type("Singleton", (object,), {"getBackendInstance": lambda _self: self.backend})
		self.namespace = {"printl": lambda *args, **kwargs: None, "_": lambda text: text, "os": os,
			"config": _Config, "Plugin": _Plugin, "MessageBox": _MessageBox, "Singleton": singleton,
			"runInThread": common.runInThread, "isCompleteImage": lambda payload: False,
			"quote_plus": lambda text: text, "eServiceReference": lambda text: text,
			"buildMediaChoiceName": str}

	def screenOf(self, fileName, className):
		path = os.path.join(SRC, fileName)
		node = _class_node(path, className)
		body = {}
		for statement in node.body:
			if isinstance(statement, ast.Assign):
				try:
					value = ast.literal_eval(statement.value)
				except ValueError:
					continue
				for target in statement.targets:
					body[target.id] = value
		for name, method in _compile_methods(path, node, self.namespace).items():
			# what _Screen stands in for stays stood in for
			if name != "__init__" and name not in _Screen.__dict__:
				body[name] = method
		return type(className, (_Screen,), body)(self.backend)

	def late(self, screen, ask, answer, closed):
		"""Ask, close the screen or not, and only then let the answer in."""
		reactor = common.reactor = QueueingReactor()
		self.backend.answer = answer
		ask(screen)
		self.assertTrue(reactor.handedOver.wait(10), "nothing was asked")
		did = screen.did
		if closed:
			close(screen)
		reactor.runPending()
		return did

	def check(self, fileName, className, ask, answers):
		for answer in answers:
			# with the screen still there the same answer does do something
			screen = self.screenOf(fileName, className)
			self.assertNotEqual(self.late(screen, ask, answer, closed=False) + screen["menu"].list, [])
			del self.backend.versions[:]
			screen = self.screenOf(fileName, className)
			self.assertEqual(self.late(screen, ask, answer, closed=True), [])
			self.assertEqual((screen.__dict__, dict(screen), self.backend.versions), ({}, {}, []))

	NOTHING = (None, RuntimeError("no answer"))

	def test_the_menu_of_a_server(self):
		for ask in (lambda screen: screen.getServerData(initialLoad=True), lambda screen: screen.getServerData("movies"),
				lambda screen: screen.getFilterData({})):
			self.check("DP_ServerMenu.py", "DPS_ServerMenu", ask, self.NOTHING + ([("Films", 1)],))

	def test_the_list(self):
		self.check("DP_View.py", "DP_View", lambda screen: screen._load(), self.NOTHING)

	def test_the_extras_of_a_title(self):
		self.check("DP_View.py", "DP_View", lambda screen: screen.onKeyVideo(), self.NOTHING)

	def test_a_title_deleted(self):
		self.check("DP_View.py", "DP_View", lambda screen: screen.executeLibraryDelete(True), self.NOTHING)

	def test_the_theme_music(self):
		"""Nor does it start to play once the list it belongs to is gone."""
		self.check("DP_View.py", "DP_View", lambda screen: screen.startThemePlayback(), ("http://test/theme",))

	def test_a_poster(self):
		self.check("DP_View.py", "DP_View",
			lambda screen: screen._fetchArt("http://test/1", "poster.jpg", lambda path, ok: screen.did.append(path)),
			(False, RuntimeError("no answer")))

	def test_the_versions_of_a_title(self):
		"""The one to play goes to the backend: not for a player that is gone,
		or it would be the next title's."""
		ask = lambda screen: screen.playMedia()
		self.check("DP_Player.py", "DP_Player", ask, self.NOTHING)
		screen = self.screenOf("DP_Player.py", "DP_Player")
		self.assertEqual(self.late(screen, ask, (1, [VERSION], "test"), closed=True), [])
		self.assertEqual(self.backend.versions, [])
		screen = self.screenOf("DP_Player.py", "DP_Player")
		screen.buildPlayerData = screen.did.append  # the next request: not this test's
		self.assertEqual(self.late(screen, ask, (1, [VERSION], "test"), closed=False), ["http://test/key"])
		self.assertEqual(self.backend.versions, ["v1"])

	def test_the_data_to_play_it(self):
		self.check("DP_Player.py", "DP_Player", lambda screen: screen.buildPlayerData("http://test/1"), self.NOTHING)


class TestEveryScreenSaysWhoAsks(unittest.TestCase):

	def test_every_request_of_a_screen_names_it(self):
		"""runInThread() can only drop an answer if it knows the screen."""
		asked = []
		for fileName in sorted(os.listdir(SRC)):
			if not fileName.endswith(".py") or fileName == "__common__.py":
				continue
			with open(os.path.join(SRC, fileName), "rb") as handle:
				tree = ast.parse(handle.read(), filename=fileName)
			for node in ast.walk(tree):
				if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "runInThread":
					named = [keyword.value for keyword in node.keywords if keyword.arg == "screen"]
					asked.append(("%s:%d" % (fileName, node.lineno), [getattr(value, "id", None) for value in named]))
		self.assertGreater(len(asked), 10)
		self.assertEqual([where for where, named in asked if named != ["self"]], [])


if __name__ == "__main__":
	unittest.main()
