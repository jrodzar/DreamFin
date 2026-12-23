# -*- coding: utf-8 -*-
"""No empty text="" (or title="") in the skins we ship.

OpenATV 6.4 translates those two attributes whatever they hold:

	self.guiObject.setText(_(value))

and gettext answers "" with the header of the catalogue, so the widget says
"Project-Id-Version: OpenATV ..." until the plugin writes something in it. In
the player that lasts as long as the server takes to answer.

From 7.0 on the image skips the translation, but still writes the empty text,
over whatever the widget had. The library views set their title before the skin
is applied and again after it, and since November 2026 OpenATV 8.0 does not
repaint a text that has not changed: the title can stay blank.

A label with nothing written in it is empty already, so the attribute is of no
use to us either way.
"""
from __future__ import absolute_import

import glob
import os
import unittest
import xml.etree.ElementTree as ElementTree

SKINS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "skins")

# what the image runs through gettext
TRANSLATED = ("text", "title")


def _emptyTexts(root):
	"""(screen, widget, attribute) of every translated attribute left empty."""
	found = []
	for screen in root.iter("screen"):
		for element in screen.iter():
			for attribute in TRANSLATED:
				if element.get(attribute) == "":
					widget = element.get("name") or element.get("source") or element.tag
					found.append((screen.get("name"), widget, attribute))
	return found


class SkinEmptyTextTests(unittest.TestCase):

	def test_every_skin_and_its_variants(self):
		paths = sorted(glob.glob(os.path.join(SKINS, "*", "skin*.xml")))
		# the maintained skin.xml of each skin plus one per kind of server
		self.assertEqual(len(paths), 3 * len(glob.glob(os.path.join(SKINS, "*", "skin.xml"))))
		self.assertTrue(paths)
		found = []
		for path in paths:
			skin = os.path.relpath(path, SKINS).replace(os.sep, "/")
			found += [(skin,) + hit for hit in _emptyTexts(ElementTree.parse(path).getroot())]
		self.assertEqual(found, [], "%d empty attributes" % len(found))

	def test_the_check_sees_them(self):
		root = ElementTree.fromstring(
			"<skin><screen name='A' title=''><widget name='b' text=''/>"
			"<widget source='Title' text=\"\"/><eLabel text=''/>"
			"<widget name='c'/><widget name='d' text=' '/></screen></skin>")
		self.assertEqual(_emptyTexts(root), [
			("A", "A", "title"), ("A", "b", "text"), ("A", "Title", "text"), ("A", "eLabel", "text")])


if __name__ == "__main__":
	unittest.main()
