# -*- coding: utf-8 -*-
"""EXIT or OK in the server menu while the answer to an OK is on its way.

The request runs in a thread and the keys keep working meanwhile. EXIT went
back at once to the list OK had been pressed on, as it should, but the answer
still came and put the next list on the screen with the level count one
short: the next EXIT left the whole menu instead of going back to the kinds.
When the filters of a section did not come, their answer stepped the count
back a second time. And an OK pressed again before the answer sent a second
request and counted a second level, so one more EXIT was needed to leave.

Now EXIT drops the answer it did not wait for, and OK waits for the one on
its way.
"""
from __future__ import absolute_import

import unittest

try:
	from tests import test_empty_server_menu as menu
except ImportError:  # direct invocation from the tests directory
	import test_empty_server_menu as menu

PENDING = []


def _later(work, onDone, screen=None):
	"""runInThread() whose answer comes when the test hands it over."""
	PENDING.append(onDone)


class _Screen(menu._Screen):
	busy = False

	def startBusy(self):
		self.busy = True

	def stopBusy(self):
		self.busy = False


_body = dict(menu._body)
_body.update(menu._class_of("DP_ServerMenu.py", "DPS_ServerMenu", namespace=dict(menu.NAMESPACE, runInThread=_later)))
ServerMenu = type("DPS_ServerMenu", (_Screen,), _body)

KINDS, FILMS, FILTERS = menu.KINDS, menu.FILMS, menu.FILTERS
SHOWS = [("Series", menu._Plugin.MENU_FILTER, None, {})]
FAILED = RuntimeError("no answer")
# what a request can bring: rows, nothing, or an error in the thread
ANSWERS = ((FILTERS, None), ([], None), (None, FAILED))


class _Base(unittest.TestCase):

	def setUp(self):
		del PENDING[:]

	def answer(self, data, error=None):
		"""The oldest request still out gets its answer."""
		PENDING.pop(0)(data, error)

	def each(self):
		"""Both kinds of menu, open on the kinds of section."""
		for horizontal in (True, False):
			screen = ServerMenu(horizontal)
			screen.getServerData(initialLoad=True)
			self.answer(KINDS)
			yield screen

	def exitsToLeave(self, screen):
		lists = []
		while not screen.closed and len(lists) < 9:
			screen.cancel()
			lists.append(screen["menu"].list)
		return lists


class TestExitBeforeTheAnswer(_Base):

	def test_while_a_kind_loads_it_stays_on_the_kinds(self):
		for data, error in ANSWERS:
			for screen in self.each():
				screen["menu"].setIndex(1)
				screen.okbuttonClick()
				screen.cancel()
				self.assertEqual((screen["menu"].list, screen["menu"].index, screen.menuStep, screen.closed), (KINDS, 1, 0, 0))
				self.answer(data, error)
				self.assertEqual((screen["menu"].list, screen.menuStep, screen.session.messages), (KINDS, 0, []))
				self.assertEqual(self.exitsToLeave(screen), [KINDS])

	def test_while_the_filters_load_it_stays_on_the_section_list(self):
		for data, error in ANSWERS:
			for screen in self.each():
				screen.okbuttonClick()
				self.answer(FILMS)
				screen.okbuttonClick()
				screen.cancel()
				self.assertEqual((screen["menu"].list, screen.menuStep), (FILMS, 1))
				self.answer(data, error)
				self.assertEqual((screen["menu"].list, screen.menuStep, screen.session.messages), (FILMS, 1, []))
				self.assertEqual(self.exitsToLeave(screen), [KINDS, KINDS])

	def test_while_the_first_list_loads_it_leaves(self):
		for horizontal in (True, False):
			del PENDING[:]
			screen = ServerMenu(horizontal)
			screen.getServerData(initialLoad=True)
			screen.cancel()
			self.assertEqual(screen.closed, 1)
			self.answer(KINDS)
			self.assertEqual((screen["menu"].list, screen.closed, screen.session.messages), ([], 1, []))

	def test_the_title_and_the_spinner_say_it_is_over(self):
		for screen in self.each():
			screen.okbuttonClick()
			self.assertEqual((screen.titles[-1], screen.busy), ("Loading...", True))
			screen.cancel()
			self.assertEqual((screen.titles[-1], screen.busy), ("Server Menu", False))
			titles = list(screen.titles)
			self.answer(FILMS)
			self.assertEqual(screen.titles, titles)

	def test_ok_after_it_asks_again_and_only_that_answer_counts(self):
		for screen in self.each():
			screen.okbuttonClick()
			screen.cancel()
			screen["menu"].setIndex(1)
			screen.okbuttonClick()
			self.assertEqual(len(PENDING), 2)
			self.answer(FILMS)
			self.assertEqual((screen["menu"].list, screen.titles[-1]), (KINDS, "Loading..."))
			self.answer(SHOWS)
			self.assertEqual((screen["menu"].list, screen.titles[-1]), (SHOWS, "Server Menu"))
			self.assertEqual(self.exitsToLeave(screen), [KINDS, KINDS])


class TestOkBeforeTheAnswer(_Base):

	def test_a_second_ok_sends_nothing_and_counts_no_level(self):
		for screen in self.each():
			screen.okbuttonClick()
			screen.okbuttonClick()
			self.assertEqual((len(PENDING), screen.menuStep), (1, 1))
			self.answer(FILMS)
			self.assertEqual(screen["menu"].list, FILMS)
			self.assertEqual(self.exitsToLeave(screen), [KINDS, KINDS])

	def test_and_once_it_came_ok_works_again(self):
		for screen in self.each():
			screen.okbuttonClick()
			self.answer(FILMS)
			screen.okbuttonClick()
			self.assertEqual(len(PENDING), 1)
			self.answer(FILTERS)
			self.assertEqual(screen["menu"].list, FILTERS)
			self.assertEqual(self.exitsToLeave(screen), [FILMS, KINDS, KINDS])

	def test_also_after_an_answer_that_brought_nothing(self):
		for data, error in ANSWERS[1:]:
			for screen in self.each():
				screen.okbuttonClick()
				self.answer(data, error)
				self.assertEqual((screen["menu"].list, len(screen.session.messages)), (KINDS, 1))
				screen.okbuttonClick()
				self.assertEqual(len(PENDING), 1)
				self.answer(FILMS)
				self.assertEqual(self.exitsToLeave(screen), [KINDS, KINDS])

	def test_and_after_the_filters_came_or_not(self):
		for data, error in ANSWERS:
			for screen in self.each():
				screen.okbuttonClick()
				self.answer(FILMS)
				screen.okbuttonClick()
				self.answer(data, error)
				self.assertEqual(screen["menu"].list, data or FILMS)
				screen.okbuttonClick()
				self.assertEqual(len(PENDING), 1)


if __name__ == "__main__":
	unittest.main()
