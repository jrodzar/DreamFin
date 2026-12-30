# -*- coding: utf-8 -*-
"""The rows of a server's settings screen follow its values, whatever the key.

Some rows are there only for one value of another: the files of the DTS option,
the MAC address of Wake on Lan, the quality of a transcoded playback. ◄ and ►
rebuilt the list; OK did not. Seen on an SF8008 with OpenATV 7.6.0 (2026-12-17):
OK on "Convert DTS audio to AC3" or on "Use Wake on Lan" flipped the value and
left the rows of the old one, until ◄ or ► was pressed.

What the images do on OK, read from their own ConfigList: in 7.6.0 a yes/no is
flipped and a choice is picked from a menu, and the one thing called is the
on_change given to ConfigListScreen (7.2 and 8.0.1 have the same methods; they
were not read further). 6.4 does nothing with OK on either.

EXIT gives every setting its old value back, also the ones whose row is gone.
The image only looks at the rows of that moment (ConfigListScreen, read in
6.4, 7.6 and 8.0): "Convert DTS audio to AC3" turned on, then the playback type
changed to Transcoded, then EXIT, left the option on, and enigma2 stored it
the next time the entries were saved.
"""

import ast
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import helpers  # noqa: E402

helpers.setup_environment()

from Components.config import ConfigBoolean, ConfigElement, ConfigSelection  # noqa: E402

SERVER = os.path.join(helpers.REPO_ROOT, "src", "DP_Server.py")


def _server_config_class():
	with open(SERVER, "rb") as handle:
		tree = ast.parse(handle.read())
	found = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DPS_ServerConfig"]
	assert len(found) == 1
	return found[0]


def _real(*names):
	"""The real methods of DPS_ServerConfig, without its enigma2 base classes."""
	module = ast.parse("")
	module.body = [node for node in _server_config_class().body if isinstance(node, ast.FunctionDef) and node.name in names]
	assert len(module.body) == len(names)
	scope = {"printl": lambda *args, **kwargs: None, "_": lambda text: text, "config": helpers.get_config(), "ConfigListScreen": _ConfigListScreen,
		"getConfigListEntry": lambda *row: row, "ConfigBoolean": ConfigBoolean, "ConfigSelection": ConfigSelection}
	exec(compile(module, SERVER, "exec"), scope)
	return scope


class _ConfigListScreen(object):
	"""EXIT as the three images do it: the rows on the screen, no others."""

	def cancelConfirm(self, result):
		for row in self["config"].list:
			row[1].cancel()
		self.closed += 1


class _List(object):
	"""The widget: a list, a cursor, and how often it was filled."""

	def __init__(self):
		self.list, self.index, self.filled = [], 0, 0
		self.l = self

	def setList(self, rows):
		self.filled += 1

	def getCurrent(self):
		return self.list[self.index]


def _screen(**settings):
	scope = _real("createSetup", "settingChanged", "keyCancel")

	class _Screen(_ConfigListScreen):
		createSetup = scope["createSetup"]
		settingChanged = scope["settingChanged"]
		keyCancel = scope["keyCancel"]
		newmode = closed = 0
		addIpSettings = setKeyNames = lambda self: None
		__getitem__ = lambda self, key: self.widgets[key]

		def rows(self):
			return [row[1] for row in self["config"].list]

		def press_ok(self, setting, value):
			"""OK as the images do it: the value changes, then on_change."""
			self["config"].index = self.rows().index(setting)
			setting.value = value
			self.settingChanged()

	screen = _Screen()
	screen.widgets = {"config": _List()}
	screen.current = helpers.make_server_config(**settings)
	screen.settingsShown = []
	screen.createSetup()
	return screen


class TestOkRebuildsTheList(unittest.TestCase):

	def test_the_image_is_given_the_method_to_call(self):
		init = [node for node in _server_config_class().body if isinstance(node, ast.FunctionDef) and node.name == "__init__"][0]
		calls = [node for node in ast.walk(init) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
			and node.func.attr == "__init__" and getattr(node.func.value, "id", "") == "ConfigListScreen"]
		self.assertEqual(len(calls), 1)
		given = dict((keyword.arg, keyword.value) for keyword in calls[0].keywords)
		self.assertEqual(getattr(given.get("on_change"), "attr", None), "settingChanged")
		self.assertEqual(given["on_change"].value.id, "self")

	def test_the_files_of_the_dts_option(self):
		screen = _screen(playbackType="0", dtsToAc3=False)
		self.assertNotIn(screen.current.dtsToAc3Files, screen.rows())
		screen.press_ok(screen.current.dtsToAc3, True)
		self.assertIn(screen.current.dtsToAc3Files, screen.rows())
		screen.press_ok(screen.current.dtsToAc3, False)
		self.assertNotIn(screen.current.dtsToAc3Files, screen.rows())

	def test_wake_on_lan(self):
		screen = _screen(wol=False)
		screen.press_ok(screen.current.wol, True)
		self.assertIn(screen.current.wol_mac, screen.rows())

	def test_a_playback_type_picked_from_the_menu_of_ok(self):
		screen = _screen(playbackType="0", dtsToAc3=True)
		screen.press_ok(screen.current.playbackType, "1")
		self.assertNotIn(screen.current.dtsToAc3, screen.rows())
		self.assertIn(screen.current.transcodeVideoCodec, screen.rows())


class TestTypingDoesNot(unittest.TestCase):

	def test_a_text_or_a_number_leaves_the_list_alone(self):
		screen = _screen()
		screen.current.connectionType.value = "1"
		screen.createSetup()
		filled = screen["config"].filled
		for setting, value in ((screen.current.name, "a"), (screen.current.dns, "b"), (screen.current.port, 8097), (screen.current.password, "c")):
			screen.press_ok(setting, value)
		self.assertEqual(screen["config"].filled, filled)


class TestExitGivesEverythingBack(unittest.TestCase):

	def setUp(self):
		"""The settings of the stubs have nothing to go back to."""
		cancel = ConfigElement.cancel
		self.addCleanup(setattr, ConfigElement, "cancel", cancel)
		ConfigElement.cancel = lambda setting: setattr(setting, "value", self.stored.get(id(setting), setting.value))

	def open(self, **settings):
		self.stored = {}
		screen = _screen(**settings)
		self.stored = dict((id(setting), setting.value) for setting in vars(screen.current).values() if isinstance(setting, ConfigElement))
		return screen

	def test_an_option_whose_row_went_away_with_another_one(self):
		screen = self.open(playbackType="0", dtsToAc3=False)
		screen.press_ok(screen.current.dtsToAc3, True)
		screen.press_ok(screen.current.playbackType, "1")
		self.assertNotIn(screen.current.dtsToAc3, screen.rows())

		screen.keyCancel()

		self.assertEqual((screen.current.playbackType.value, screen.current.dtsToAc3.value), ("0", False))
		self.assertEqual(screen.closed, 1)

	def test_a_row_that_was_not_there_when_the_screen_opened(self):
		screen = self.open(playbackType="0", wol=False, wol_mac="000000000000")
		screen.press_ok(screen.current.wol, True)
		screen.press_ok(screen.current.wol_mac, "aabbccddeeff")
		screen.press_ok(screen.current.wol, False)

		screen.keyCancel()

		self.assertEqual((screen.current.wol.value, screen.current.wol_mac.value), (False, "000000000000"))

	def test_every_setting_that_had_a_row(self):
		screen = self.open(playbackType="0", dtsToAc3=True, wol=True)
		before = dict(self.stored)
		had = set()
		for playbackType, connectionType in (("0", "0"), ("1", "1"), ("2", "0"), ("0", "1")):
			screen.current.playbackType.value, screen.current.connectionType.value = playbackType, connectionType
			screen.createSetup()
			had.update(id(setting) for setting in screen.rows())
		changed = [setting for setting in vars(screen.current).values() if id(setting) in had]
		self.assertTrue(len(changed) > 15, len(changed))
		for setting in changed:
			setting.value = "changed"
		screen.current.playbackType.value = "1"
		screen.current.wol.value = False
		screen.createSetup()

		screen.keyCancel()

		self.assertEqual([setting.value for setting in changed], [before[id(setting)] for setting in changed])


if __name__ == "__main__":
	unittest.main()
