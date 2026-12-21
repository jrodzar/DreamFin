# -*- coding: utf-8 -*-
"""A server that gives no sections leaves its menu empty, and usable.

With "Summerize Sections" off the first menu of a server is the list of its
sections. When that does not come, a message says why and the menu stays
empty. What the menu falls back on was None then, or nothing at all: OK put
that None in the list, and len(None) reached enigma2 - at once with the menu
of the built-in skins, on the next up or down with a plain list - and so did
the first number key, which filters a list that was never set.

With it on, the first menu is the kinds of section, made without asking the
server. The list of one kind can fail to come as well: the menu stays on the
kinds, and each OK that failed had cost one more EXIT to leave.
"""
from __future__ import absolute_import

import ast
import os
import unittest

try:
	from tests import helpers
	from tests.test_main_menu_autostart import _class_node, _compile_methods
except ImportError:  # direct invocation from the tests directory
	import helpers
	from test_main_menu_autostart import _class_node, _compile_methods

SRC = os.path.join(helpers.REPO_ROOT, "src")


class _Config(object):
	class plugins(object):
		class dreamfin(object):
			class summerizeSections(object):
				value = True


class _Plugin(object):
	MENU_MOVIES, MENU_TVSHOWS, MENU_MUSIC, MENU_FILTER, MENU_SERVERFILTER = range(5)


def _run_at_once(work, onDone, screen=None):
	"""runInThread() without the thread."""
	try:
		result, error = work(), None
	except Exception as e:
		result, error = None, e
	onDone(result, error)


class _MessageBox(object):
	TYPE_INFO = 1


NAMESPACE = {"printl": lambda *args, **kwargs: None, "_": lambda text: text, "PY2": False,
	"config": _Config, "MessageBox": _MessageBox, "Plugin": _Plugin, "runInThread": _run_at_once}


def _class_of(fileName, className, names=None, namespace=None):
	"""The methods of a class of the plugin, and the plain values it starts with."""
	path = os.path.join(SRC, fileName)
	node = _class_node(path, className)
	body = dict((name, method) for name, method in _compile_methods(path, node, namespace or NAMESPACE).items()
		if name != "__init__" and (names is None or name in names))
	for statement in node.body:
		if isinstance(statement, ast.Assign):
			try:
				value = ast.literal_eval(statement.value)
			except ValueError:
				continue
			for target in statement.targets:
				body[target.id] = value
	return body


class _Source(object):
	"""OpenATV's List, as far as a menu goes: it holds what it is given."""

	def __init__(self):
		self.list = []
		self.index = 0

	def setList(self, entries):
		self.list = entries

	def getIndex(self):
		return self.index

	def setIndex(self, index):
		self.index = index

	def getCurrent(self):
		return self.list[self.index] if self.list else None

	def count(self):
		return len(self.list)

	def pageUp(self):
		self.index = max(0, min(self.index - 10, self.count() - 1))

	def pageDown(self):
		self.index = max(0, min(self.index + 10, self.count() - 1))


class _Widget(object):
	def __init__(self):
		self.text = None

	def setText(self, text):
		self.text = text

	def setForegroundColorNum(self, number):
		pass

	def show(self):
		pass

	hide = show


class _Backend(object):
	sections = ()  # what the server answers for one kind: rows, or an error

	def getAllSections(self, myFilter=None, serverFilterActive=False):
		if isinstance(self.sections, Exception):
			raise self.sections
		return list(self.sections)

	def getSectionFilter(self, entryData):
		return self.getAllSections()

	def getLastErrorMessage(self):
		return "HTTP response error: 401 Unauthorized"

	def accentJustChanged(self):
		return False


class _Session(object):
	def __init__(self):
		self.messages = []

	def open(self, screen, text, *args, **kwargs):
		self.messages.append(text)


class _Screen(dict):
	def __init__(self, horizontal):
		dict.__init__(self, menu=List())
		for name in ("-2", "-1", "0", "+1", "+2", "number_key_popup"):
			self[name] = _Widget()
		self.g_horizontal_menu = horizontal
		self.currentMenuDataDict, self.currentIndexDict = {}, {}
		self.plexInstance, self.session = _Backend(), _Session()
		self.closed = 0
		self.titles = []

	def translatePositionToName(self, position):
		return "%+d" % position if position else "0"

	depth = 2

	def startBusy(self):
		pass

	stopBusy = startBusy

	def setTitle(self, title):
		self.titles.append(title)

	def close(self, *args):
		self.closed += 1


List = type("DPS_List", (_Source,), _class_of("DP_ServerMenu.py", "DPS_List"))
_body = _class_of("DPH_ScreenHelper.py", "DPH_Filter", ("filter",))
_body.update(_class_of("DPH_MovingLabel.py", "DPH_HorizontalMenu", ("refreshOrientationHorMenu", "hideUnusedElementsFromMenu")))
_body.update(_class_of("DP_ServerMenu.py", "DPS_ServerMenu"))
ServerMenu = type("DPS_ServerMenu", (_Screen,), _body)


class TestAServerWithoutSections(unittest.TestCase):

	def menu(self, horizontal, data=(), error=None):
		screen = ServerMenu(horizontal)
		screen.onServerDataReady(list(data) if data is not None else None, error, initialLoad=True)
		return screen

	def each(self):
		"""Both kinds of menu, left empty by an answer without sections and
		by a request that failed in the thread."""
		for horizontal in (True, False):
			for data, error in (((), None), (None, RuntimeError("no answer"))):
				screen = self.menu(horizontal, data, error)
				self.assertEqual(len(screen.session.messages), 1)
				yield screen

	def test_ok_does_nothing(self):
		for screen in self.each():
			for _press in range(3):
				screen.okbuttonClick()
			self.assertEqual((screen["menu"].list, screen.menuStep, screen.closed), ([], 0, 0))

	def test_nor_do_the_arrows_before_or_after_it(self):
		for screen in self.each():
			for _round in range(2):
				for key in (screen.up, screen.down, screen.left, screen.right):
					key()
				screen.okbuttonClick()
			self.assertEqual((screen["menu"].list, screen.closed), ([], 0))

	def test_nor_do_the_number_keys(self):
		for screen in self.each():
			for character in ("A", " ", "0"):
				screen.onNumberKeyLastChar = character
				screen.filter()
			self.assertEqual((screen["menu"].list, screen.closed), ([], 0))

	def test_exit_leaves_at_once(self):
		for screen in self.each():
			screen.okbuttonClick()
			screen.cancel()
			self.assertEqual(screen.closed, 1)

	def test_the_horizontal_menu_says_there_is_nothing(self):
		screen = self.menu(True)
		screen.okbuttonClick()
		self.assertEqual(screen["0"].text, "no Data")

	def test_one_server_s_sections_are_not_the_next_one_s(self):
		"""What the empty menu falls back on belongs to no screen."""
		full = self.menu(True, [("Movies", 1), ("Shows", 2)])
		self.assertEqual(full["menu"].list, [("Movies", 1), ("Shows", 2)])
		empty = self.menu(True)
		empty.okbuttonClick()
		self.assertEqual(empty["menu"].list, [])


KINDS = [("Movies", _Plugin.MENU_MOVIES), ("Tv Shows", _Plugin.MENU_TVSHOWS), ("Music", _Plugin.MENU_MUSIC)]
FILMS = [("Films", _Plugin.MENU_FILTER, None, {}), ("Documentaries", _Plugin.MENU_FILTER, None, {})]
FILTERS = [("Genre", _Plugin.MENU_SERVERFILTER, None, {"myCurrentFilterData": None, "serverName": "test"})]


class TestAKindThatDoesNotCome(unittest.TestCase):

	def each(self):
		for horizontal in (True, False):
			for answer in ((), RuntimeError("no answer")):
				screen = ServerMenu(horizontal)
				screen.onServerDataReady(KINDS, None, initialLoad=True)
				screen.plexInstance.sections = answer
				yield screen

	def test_one_exit_leaves_however_many_tries_there_were(self):
		for kind in range(len(KINDS)):
			for tries in (1, 3):
				for screen in self.each():
					screen["menu"].setIndex(kind)
					for _press in range(tries):
						screen.okbuttonClick()
					self.assertEqual(len(screen.session.messages), tries)
					self.assertEqual((screen["menu"].list, screen["menu"].index, screen.closed), (KINDS, kind, 0))
					screen.cancel()
					self.assertEqual(screen.closed, 1)

	def test_the_next_try_that_answers_is_one_level_down(self):
		for screen in self.each():
			screen.okbuttonClick()
			screen.plexInstance.sections = FILMS
			screen.okbuttonClick()
			self.assertEqual(screen["menu"].list, FILMS)
			screen.cancel()
			self.assertEqual((screen["menu"].list, screen.closed), (KINDS, 0))
			screen.cancel()
			self.assertEqual(screen.closed, 1)

	def test_and_the_levels_below_are_as_before(self):
		"""The filters of a section: their own answer already stepped back."""
		for screen in self.each():
			failure, screen.plexInstance.sections = screen.plexInstance.sections, FILMS
			screen.okbuttonClick()
			screen.plexInstance.sections = failure
			for _press in range(2):
				screen.okbuttonClick()
			self.assertEqual((screen["menu"].list, screen.closed), (FILMS, 0))
			screen.cancel()
			self.assertEqual((screen["menu"].list, screen.closed), (KINDS, 0))

	def test_one_that_fails_further_down_goes_back_one_level_only(self):
		for screen in self.each():
			failure = screen.plexInstance.sections
			for screen.plexInstance.sections in (FILMS, FILTERS, failure, failure):
				screen.okbuttonClick()
			self.assertEqual(screen["menu"].list, FILTERS)
			for level in (FILMS, KINDS):
				screen.cancel()
				self.assertEqual((screen["menu"].list, screen.closed), (level, 0))
			screen.cancel()
			self.assertEqual(screen.closed, 1)


class TestTheTitleSaysItIsLoading(unittest.TestCase):
	"""The spinner is drawn on the lists only, and a slow server took its time
	with nothing on the screen to say that OK had been taken."""

	def test_while_the_answer_is_on_its_way_and_not_after_it(self):
		for answer in (FILMS, (), RuntimeError("no answer")):
			for ask in (lambda screen: screen.getServerData(), lambda screen: screen.getServerData("movies"),
					lambda screen: screen.getFilterData({})):
				screen = ServerMenu(False)
				asked = []
				screen.plexInstance.sections = answer
				screen.plexInstance.getSectionTypes = screen.plexInstance.getAllSections
				whatItSays = screen.plexInstance.getAllSections
				screen.plexInstance.getAllSections = screen.plexInstance.getSectionTypes = \
					lambda *args, **kwargs: (asked.append(list(screen.titles)), whatItSays())[1]
				ask(screen)
				self.assertEqual(asked, [["Loading..."]])
				self.assertEqual(screen.titles, ["Loading...", "Server Menu"])


if __name__ == "__main__":
	unittest.main()
