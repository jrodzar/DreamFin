# -*- coding: utf-8 -*-
"""The search box of a section: leaving it empty opens nothing, and costs no EXIT.

"Search..." in the filters of a section opens a box to type in. EXIT in that
box, or OK with nothing typed, opened a list all the same: the whole section,
or the search before once more, because the address of that search had been
written into the row of the menu. And every visit to the box counted one level
that was never taken back, so leaving the server menu took one EXIT more for
each visit.

The box is the one of the image: it is opened with 55 blanks, what is typed
goes over them and the rest come back behind the text.
"""
from __future__ import absolute_import

import sys
import unittest

try:
	from urllib.parse import quote
except ImportError:  # Python 2
	from urllib import quote

try:
	from tests import test_empty_server_menu as menu
except ImportError:  # direct invocation from the tests directory
	import test_empty_server_menu as menu


class _Config(object):
	class plugins(object):
		class dreamfin(object):
			class summerizeSections(object):
				value = True

			class showFilter(object):
				value = True


class _Input(object):
	TEXT = 0


class _Field(object):
	"""The input field of the image: what is typed goes over the text the box
	was opened with, and what is left of that text comes back with it. On
	Python 2 it gives bytes."""

	def __init__(self, text):
		self.text = u"%s" % text

	def type(self, text):
		assert len(text) <= len(self.text), "there is no room to type that"
		self.text = text + self.text[len(text):]

	def getText(self):
		return self.text.encode("utf-8") if sys.version_info[0] < 3 else self.text


class _Box(dict):
	"""DPS_InputBox with its own OK and EXIT, without the screen of the image."""

	def __init__(self, callback, args, text="", maxSize=False, **kwargs):
		assert maxSize and len(text) == maxSize, "the field is as long as its first text"
		dict.__init__(self, input=_Field(text))
		self.callback, self.entryData = callback, args

	def close(self, *answer):
		self.callback(*answer)


Box = type("DPS_InputBox", (_Box,), menu._class_of("DP_HelperScreens.py", "DPS_InputBox", ("go", "cancel")))


class _Session(menu._Session):
	"""Opens the box, and keeps what each list is opened with."""

	def __init__(self):
		menu._Session.__init__(self)
		self.box, self.lists = None, []

	def openWithCallback(self, callback, screen, *args, **kwargs):
		if screen is Box:
			self.box = Box(callback, args, **kwargs)
		else:
			self.lists.append((screen, args[0]))


class _Section(object):
	"""What the rows of a section carry: the list they open."""
	start, fnc = "movies", None


NAMESPACE = dict(menu.NAMESPACE, config=_Config, DPS_InputBox=Box, Input=_Input, urlquote=quote)
_body = dict(menu._body)
_body.update(menu._class_of("DP_ServerMenu.py", "DPS_ServerMenu", namespace=NAMESPACE))
ServerMenu = type("DPS_ServerMenu", (menu._Screen,), _body)

KINDS, FILMS = menu.KINDS, menu.FILMS
BASE = "http://test:8096/Users/u1/Items?ParentId=7&IncludeItemTypes=Movie&Recursive=true"
ALL, SEARCH = 0, 1  # where the rows are in the filters

# what is typed -> what has to be in the address
TEXTS = (
	(u"matrix", "matrix"),
	(u"la vida", "la%20vida"),
	(u"  la vida ", "la%20vida"),
	(u"am\u00e9lie", "am%C3%A9lie"),
	(u"Q&A #1 50%+?", "Q%26A%20%231%2050%25%2B%3F"),
)


def _filters():
	"""The filters of a section, as far as this goes: a list and the search."""
	rows = []
	for title, key, prompt in (("All Movies", "all", False), ("Search...", "search?type=1", True)):
		rows.append((title, _Section, "movieEntry", {"title": title, "key": key, "hasPromptTag": prompt, "contentUrl": BASE}))
	return rows


def _exit(box):
	box.cancel()


def _ok(box):
	box.go()


def _ok_on_blanks(box):
	box["input"].type(u"   ")
	box.go()


# the ways out of the box that ask for nothing
WAYS = (_exit, _ok, _ok_on_blanks)


class _Case(unittest.TestCase):

	def each(self):
		"""Both kinds of menu and both ways in, on the filters of a section.

		With the sections summarized, as the setting comes, the way in is kinds,
		sections, filters. Without, the menu starts at the sections: one level
		less, and that is how a box can be set up from outside.
		"""
		for horizontal in (True, False):
			for summarized in (True, False):
				_Config.plugins.dreamfin.summerizeSections.value = summarized
				screen = ServerMenu(horizontal)
				screen.session = _Session()
				screen.summarized = summarized
				if summarized:
					screen.onServerDataReady(KINDS, None, initialLoad=True)
					screen.plexInstance.sections = FILMS
					screen.okbuttonClick()
				else:
					screen.onServerDataReady(FILMS, None, initialLoad=True)
				screen.filters = screen.plexInstance.sections = _filters()
				screen.okbuttonClick()
				self.assertEqual((screen["menu"].list, screen.menuStep, screen.session.messages),
					(screen.filters, 2 if summarized else 1, []))
				yield screen

	def box(self, screen):
		screen["menu"].setIndex(SEARCH)
		screen.okbuttonClick()
		return screen.session.box

	def search(self, screen, text):
		"""Type it and press OK: the entry the list was opened with."""
		box = self.box(screen)
		box["input"].type(text)
		box.go()
		return screen.session.lists[-1][1]

	def exits(self, screen):
		"""The lists EXIT goes through until the menu is closed."""
		lists = []
		while not screen.closed and len(lists) < 9:
			screen.cancel()
			lists.append(screen["menu"].list)
		return lists


class TestLeavingTheBoxWithoutAText(_Case):

	def test_no_list_is_opened(self):
		for way in WAYS:
			for screen in self.each():
				way(self.box(screen))
				self.assertEqual(screen.session.lists, [], way.__name__)
				self.assertEqual((screen["menu"].list, screen["menu"].index, screen.closed), (screen.filters, SEARCH, 0))
				self.assertEqual(screen.session.messages, [])

	def test_nor_the_search_before_once_more(self):
		for way in WAYS:
			for screen in self.each():
				self.search(screen, u"matrix")
				way(self.box(screen))
				self.assertEqual(len(screen.session.lists), 1, way.__name__)

	def test_the_box_can_be_opened_again(self):
		for way in WAYS:
			for screen in self.each():
				way(self.box(screen))
				entry = self.search(screen, u"matrix")
				self.assertEqual(entry["contentUrl"], BASE + "&SearchTerm=matrix")


class TestTheBoxCostsNoExit(_Case):

	def control(self):
		"""The way out of the filters when the box was never opened, for each way in."""
		ways = {}
		for screen in self.each():
			ways[screen.summarized] = self.exits(screen)
		self.assertEqual(ways, {True: [FILMS, KINDS, KINDS], False: [FILMS, FILMS]})
		return ways

	def test_after_leaving_it_empty(self):
		control = self.control()
		for way in WAYS:
			for visits in (1, 2):
				for screen in self.each():
					for _visit in range(visits):
						way(self.box(screen))
					self.assertEqual(self.exits(screen), control[screen.summarized], "%s, %d" % (way.__name__, visits))

	def test_after_a_search(self):
		control = self.control()
		for searches in (1, 2):
			for screen in self.each():
				for _search in range(searches):
					self.search(screen, u"matrix")
				self.assertEqual(self.exits(screen), control[screen.summarized], searches)

	def test_nor_does_a_list_opened_after_it(self):
		control = self.control()
		for screen in self.each():
			_exit(self.box(screen))
			screen["menu"].setIndex(ALL)
			screen.okbuttonClick()
			self.assertEqual(len(screen.session.lists), 1)
			self.assertEqual(self.exits(screen), control[screen.summarized])

	def test_exit_goes_back_to_the_row_of_the_section(self):
		for screen in self.each():
			_exit(self.box(screen))
			screen.cancel()
			self.assertEqual((screen["menu"].list, screen["menu"].index, screen.closed), (FILMS, 0, 0))


class TestWhatIsTypedIsAskedFor(_Case):

	def test_the_text_without_the_blanks_and_encoded(self):
		for text, sent in TEXTS:
			for screen in self.each():
				entry = self.search(screen, text)
				self.assertEqual(entry["contentUrl"], BASE + "&SearchTerm=" + sent)

	def test_it_opens_the_list_of_the_section(self):
		for screen in self.each():
			entry = self.search(screen, u"matrix")
			self.assertEqual(screen.session.lists, [("movies", entry)])
			self.assertEqual((entry["key"], entry["title"]), ("search?type=1", "Search..."))

	def test_the_next_search_asks_for_its_own_text_only(self):
		for screen in self.each():
			first = self.search(screen, u"one")
			second = self.search(screen, u"two")
			self.assertEqual(second["contentUrl"], BASE + "&SearchTerm=two")
			# the first list keeps its own: it asks again when it is refreshed
			self.assertEqual(first["contentUrl"], BASE + "&SearchTerm=one")

	def test_the_row_of_the_menu_stays_as_it_was(self):
		for screen in self.each():
			self.search(screen, u"matrix")
			self.assertEqual(screen["menu"].list, _filters())
			self.assertEqual(screen.filters, _filters())


if __name__ == "__main__":
	unittest.main()
