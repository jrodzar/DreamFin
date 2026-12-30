# -*- coding: utf-8 -*-
"""The picture files of a library: whose they are, and deleting them.

The name of a file is the name of the entry, the number of the title and the
kind of picture. Two entries with the same name shared their files, and every
Emby server counts its titles from the same low numbers: the poster of one
showed on the title with that number on the other.

"delete Medias" (key 3 and then YELLOW, in any library) removed the poster and
the backdrop of the row without a look at whether they were there: a second
press, or a title without a backdrop, raised. On a folder row the poster is the
picture of the skin, and that is what it went for.

DP_View cannot be imported offline (it is an enigma2 screen), so its real
method is compiled out of the source and run on a stand-in. The library is the
real one.
"""
from __future__ import absolute_import

import ast
import os
import shutil
import tempfile
import unittest

from tests import helpers

helpers.setup_environment()

VIEW = os.path.join(helpers.REPO_ROOT, "src", "DP_View.py")
PLAYER = os.path.join(helpers.REPO_ROOT, "src", "DP_Player.py")


def _method(path, className, name, scope):
	with open(path, "rb") as handle:
		tree = ast.parse(handle.read())
	owner = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == className][0]
	module = ast.parse("")
	module.body = [node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == name]
	assert len(module.body) == 1, "%s.%s" % (className, name)
	exec(compile(module, path, "exec"), scope)
	return scope[name]


class _MessageBox(object):
	TYPE_INFO, TYPE_ERROR = "info", "error"


class _Session(object):
	def __init__(self):
		self.shown = []

	def open(self, screen, text, kind):
		self.shown.append((kind, text))


class TestDeleteMedias(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp() + "/"
		self.addCleanup(shutil.rmtree, self.folder)
		self.asked = []

		def translate(text):
			self.asked.append(text)
			return "<" + text + ">"

		scope = {"printl": lambda *args, **kwargs: None, "_": translate, "MessageBox": _MessageBox, "os": os}
		view = type("DP_View", (object,), {"deleteMedias": _method(VIEW, "DP_View", "deleteMedias", scope)})()
		view.session = _Session()
		view.mediaPath, view.image_prefix = self.folder, "emby"
		view.whatPoster = view.whatBackdrop = None
		self.view = view

	def file(self, name):
		with open(self.folder + name, "wb") as handle:
			handle.write(b"picture")
		return self.folder + name

	def row(self):
		self.view.whatPoster = self.file("emby_7_poster.jpg")
		self.view.whatBackdrop = self.file("emby_7_backdrop.jpg")

	def test_the_two_pictures_of_the_row_go_and_no_other(self):
		self.row()
		self.file("emby_8_poster.jpg")

		self.view.deleteMedias()

		self.assertEqual(os.listdir(self.folder), ["emby_8_poster.jpg"])
		self.assertEqual(self.view.session.shown, [("info", "\n<Successfully removed images!>")])

	def test_the_text_is_one_the_catalogue_can_have(self):
		self.row()
		self.view.deleteMedias()
		self.assertEqual(self.asked, ["Successfully removed images!"])

	def test_a_title_without_a_backdrop(self):
		self.row()
		os.remove(self.view.whatBackdrop)

		self.view.deleteMedias()

		self.assertEqual(os.listdir(self.folder), [])
		self.assertEqual(self.view.session.shown, [("info", "\n<Successfully removed images!>")])

	def test_a_second_press_has_nothing_to_remove(self):
		self.row()
		self.view.deleteMedias()
		self.view.deleteMedias()
		self.assertEqual(self.view.session.shown[1:], [("info", "\n<There are no images to remove.>")])

	def test_before_any_row_has_named_its_pictures(self):
		self.view.deleteMedias()
		self.assertEqual(self.view.session.shown, [("info", "\n<There are no images to remove.>")])

	def test_a_folder_row_keeps_the_picture_of_the_skin_and_the_backdrop_of_the_row_before(self):
		self.row()
		self.view.whatPoster = self.file("folder-fs8.png")

		self.view.deleteMedias()

		self.assertEqual(sorted(os.listdir(self.folder)), ["emby_7_backdrop.jpg", "emby_7_poster.jpg", "folder-fs8.png"])
		self.assertEqual(self.view.session.shown, [("info", "\n<There are no images to remove.>")])

	def test_a_file_that_cannot_be_removed_is_said_and_the_other_one_goes(self):
		self.row()
		os.remove(self.view.whatPoster)
		os.mkdir(self.view.whatPoster)  # os.remove() refuses a folder on every system

		self.view.deleteMedias()

		self.assertEqual(os.listdir(self.folder), ["emby_7_poster.jpg"])
		(kind, text), = self.view.session.shown
		self.assertEqual(kind, "error")
		self.assertIn("Could not remove the images:", text)
		self.assertIn("emby_7_poster.jpg", text)


class TestWhosePicturesTheyAre(unittest.TestCase):

	def setUp(self):
		# first the library: importing it sets up the settings once more
		from src.DP_EmbyLibrary import EmbyLibrary
		self.library = EmbyLibrary
		self.entries = helpers.get_config().plugins.dreamfin.Entries
		before = list(self.entries)
		self.addCleanup(lambda: self.entries.__setitem__(slice(None), before))
		del self.entries[:]

	def entry(self, name, host, port=8096, **values):
		return helpers.make_server_config(name=name, host=host, port=port, **values)  # adds itself to the list

	def prefix(self, entry):
		return self.library(session=None, serverConfig=entry).getImagePrefix()

	def test_the_only_entry_with_its_name_keeps_the_files_it_has(self):
		entry = self.entry("Living Room", "192.0.2.10")
		self.entry("Other", "192.0.2.11")
		self.assertEqual(len(self.entries), 2)
		self.assertEqual(self.prefix(entry), "living room")

	def test_whatever_its_port_and_the_way_it_is_reached(self):
		by_ip = self.entry("Emby", "192.0.2.10", 8097)
		by_name = self.entry("Jellyfin", "192.0.2.10", 443, dns="jellyfin.example.com", connectionType="1")
		self.assertEqual((self.prefix(by_ip), self.prefix(by_name)), ("emby", "jellyfin"))

	def test_two_servers_with_the_same_name_do_not_share_files(self):
		one, two = self.entry("Emby", "192.0.2.10"), self.entry("emby", "192.0.2.11")
		self.assertNotEqual(self.prefix(one), self.prefix(two))
		for entry in (one, two):
			self.assertTrue(self.prefix(entry).startswith("emby-"))
			self.assertEqual(self.prefix(entry), self.prefix(entry))

	def test_two_servers_behind_one_address_have_different_ports(self):
		one, two = self.entry("Emby", "192.0.2.10", 8096), self.entry("Emby", "192.0.2.10", 8097)
		self.assertNotEqual(self.prefix(one), self.prefix(two))

	def test_two_accounts_on_one_server_share_theirs_as_before(self):
		one, two = self.entry("Emby", "192.0.2.10", username="a"), self.entry("Emby", "192.0.2.10", username="b")
		self.assertEqual((self.prefix(one), self.prefix(two)), ("emby", "emby"))

	def test_the_address_of_an_entry_by_name_is_its_name(self):
		one, two = self.entry("Emby", "192.0.2.10", dns="a.example.com"), self.entry("Emby", "192.0.2.10", dns="b.example.com")
		one.connectionType.value = two.connectionType.value = "1"
		self.assertNotEqual(self.prefix(one), self.prefix(two))

	def test_the_name_is_safe_as_the_name_of_a_file(self):
		one = self.entry("Emby", "192.0.2.10")
		self.entry("Emby", "192.0.2.11")
		self.assertNotIn(":", self.prefix(one))

	def test_the_list_and_the_player_ask_for_the_same(self):
		"""The player takes the poster that the list left on the box."""
		for path in (VIEW, PLAYER):
			with open(path, "rb") as handle:
				source = handle.read().decode("utf-8")
			self.assertEqual(source.count(".getImagePrefix()"), 1, path)
			self.assertNotIn(".getServerName()", source)


if __name__ == "__main__":
	unittest.main()
