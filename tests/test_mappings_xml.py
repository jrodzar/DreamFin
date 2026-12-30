# -*- coding: utf-8 -*-
"""A path mapping keeps the path exactly as it was given.

The mappings of a server live in one XML file on the box. A new mapping used
to be added as an element whose NAME was the whole text - the id, both paths
and the quotes around them - and the name of an element is written out
untouched. A path with an ampersand, a double quote or a less-than sign left
a file that no longer parsed: from then on the Mappings screen only answered
"Something went wrong while opening mappings xml!", and that screen is the
only place a mapping can be deleted from.

"use for Mapping" (key 3 and then BLUE, in any library) called string.split,
which only Python 2 has: on every image from OpenATV 7.0 on, the key raised
before it did anything.

GREEN and RED on the Mappings screen read the file again before they write.
A file that could be read when the screen opened and could not any more made
both of them raise: they now say what the screen says when it cannot open
the file, and leave it as it is.

The key leaves out the folders that both paths end in. Its helper looked for
the name of each as a piece of text, anywhere in both paths, and cut them
where it first came: "music" was found in "music.box", and a folder that a
path had twice was cut at the first one. What it stored then did not lead
from the path of the server to the file on the box. Now a name counts when it
is the last one of both paths, and the whole of it.

GREEN on the Mappings screen opened a list of the folders of the server
first, and here that list is always empty: a box with nothing in it, only
there to be left again. And the on-screen keyboard came up with three example
paths in it, as its text: accepted as they were, they were the new mapping.
Now GREEN goes to the folders of the box when there is no list, and the
keyboard starts empty.

"Cancel" and EXIT of the folder selector answered with the folder under the
cursor, as "Ok" does: the mapping went on, and a folder row of the settings
took that folder. They answer with no folder now.

DP_Mappings, DP_PathSelector, DP_Settings and DP_View cannot be imported
offline (they are enigma2 screens), so the two real classes of DP_Mappings
and the real DPS_PathSelector - their own __init__ included - and the real
methods of DP_View and DP_Settings are compiled out of the source and run on
stand-ins for enigma2. __common__, which reads and writes the file, is
the real module. The tests look at what is left on the box and at what the
user is shown, not at how it is written.
"""
from __future__ import absolute_import

import ast
import os
import shutil
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as plainElementTree

from tests import helpers

helpers.setup_environment()

from src import __common__ as common  # noqa: E402

SRC = os.path.join(helpers.REPO_ROOT, "src")
MAPPINGS = os.path.join(SRC, "DP_Mappings.py")
VIEW = os.path.join(SRC, "DP_View.py")
SELECTOR = os.path.join(SRC, "DP_PathSelector.py")
SETTINGS = os.path.join(SRC, "DP_Settings.py")
FAKE_PACKAGE = "dreamfin_mappings_standin"

UNREADABLE = "Something went wrong while opening mappings xml!"
NOT_COMPLETED = "Adding new mapping was not completed"
KEYBOARD_TITLE = "Enter your remote path segment here:"

# what the released writer (0.1.30) left on a box for two ordinary mappings,
# byte for byte, and what it left after a third one with an ampersand
RELEASED_FILE = (
	b'<xml>\n  <server id="1">\n'
	b'    <mapping id="1" remotePathPart="/volume1/films/" localPathPart="/media/net/films/" />\n'
	b'    <mapping id="2" remotePathPart="C:\\Videos\\" localPathPart="/media/net/videos/" />\n'
	b'  </server>\n</xml>\n')
DAMAGED_FILE = (
	b'<xml>\n  <server id="1">\n'
	b'    <mapping id="1" remotePathPart="/volume1/films/" localPathPart="/media/net/films/" />\n'
	b'    <mapping id="2" remotePathPart="C:\\Videos\\" localPathPart="/media/net/videos/" />\n'
	b'    <mapping id="3" remotePathPart="/volume1/Films & Series/" localPathPart="/media/net/fs/" />\n'
	b'  </server>\n</xml>\n')

# the first file after "use for Mapping" of the released version on Python 2,
# where that key has always worked: byte for byte, its new mapping has the id 1
# once more (and the two before it were written again, attributes in order)
REPEATED_FILE = (
	b'<xml>\n  <server id="1">\n'
	b'    <mapping id="1" localPathPart="/media/net/films/" remotePathPart="/volume1/films/" />\n'
	b'    <mapping id="2" localPathPart="/media/net/videos/" remotePathPart="C:\\Videos\\" />\n'
	b'    <mapping id="1" remotePathPart="/volume1/video/" localPathPart="/hdd/movie/" />\n'
	b'  </server>\n</xml>\n')

# (what is odd about it, path on the server, folder on the box)
AWKWARD = [
	("an ampersand", "/volume1/Films & Series/", "/media/net/films/"),
	("a double quote", '/volume1/the "best" films/', "/media/net/best/"),
	("a less-than sign", "/volume1/a<b/", "/media/net/ab/"),
	("a greater-than sign", "/volume1/a>b/", "/media/net/ab/"),
	("an apostrophe", "/volume1/it's here/", "/media/net/here/"),
	("a Windows drive", "C:\\Videos\\", "/media/net/videos/"),
	("a Windows share with an ampersand", "\\\\SERVER\\Films & Series\\", "/media/net/films/"),
	("all of them at once", "/volume1/<a> & \"b\" & 'c'/", "/media/net/abc/"),
	("an ampersand in the folder on the box", "/volume1/films/", "/media/net/Tom & Jerry/"),
	("what an escaped ampersand looks like", "/volume1/a &amp; b/", "/media/net/ab/"),
]


def _quiet(*args, **kwargs):
	pass


class _Value(object):
	def __init__(self, value):
		self.value = value

	def save(self):
		pass


class _Bag(object):
	def __init__(self, **kwargs):
		self.__dict__.update(kwargs)


class _Session(object):
	"""Remembers what a screen asked to open; nothing is shown."""
	def __init__(self):
		self.opened = []
		self.waiting = []

	def open(self, screen, *args, **kwargs):
		self.opened.append((screen, args, kwargs))
		self.waiting.append(None)

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.opened.append((screen, args, kwargs))
		self.waiting.append(callback)

	def messages(self):
		return [args[0] for screen, args, kwargs in self.opened if screen is _MessageBox]


class _MessageBox(object):
	TYPE_INFO = 1


class _Screen(dict):
	"""An enigma2 Screen as far as these screens use one: it holds its
	widgets by name and can be closed."""
	def __init__(self, session=None):
		dict.__init__(self)
		self.session = session
		self.onShown = []
		self.closed = False

	def close(self, *args):
		self.closed = True


class _Widget(object):
	def __init__(self, text=""):
		self.text = text
		self.instance = self

	def setText(self, text):
		self.text = text

	def getText(self):
		return self.text

	def setPixmapFromFile(self, path):
		pass


class _ListStore(object):
	def setFont(self, *args):
		pass

	def setList(self, rows):
		pass


class _MenuList(object):
	"""enigma2's MenuList: the rows, and the one the cursor is on."""
	def __init__(self, menuList, enableWrapAround=False, content=None):
		self.list = menuList
		self.l = _ListStore()
		self.index = 0

	def moveToIndex(self, index):
		self.index = index

	def getCurrent(self):
		if not self.list:
			return None
		return self.list[self.index]


class _MultiContent(object):
	TYPE_TEXT = 0


def _parse(path):
	with open(path, "rb") as handle:
		return ast.parse(handle.read(), filename=path)


def _module(nodes):
	if sys.version_info >= (3, 8):
		return ast.Module(body=nodes, type_ignores=[])
	return ast.Module(body=nodes)


def _config(folder):
	return _Bag(plugins=_Bag(dreamfin=_Bag(configfolderpath=_Value(folder + os.sep))))


def _mappings_classes(folder):
	"""DPS_Mappings and DPS_MappingsEntryList as they are in the source."""
	nodes = [node for node in _parse(MAPPINGS).body if isinstance(node, ast.ClassDef)]
	assert sorted(node.name for node in nodes) == ["DPS_Mappings", "DPS_MappingsEntryList"], nodes
	scope = {
		"__name__": FAKE_PACKAGE + ".DP_Mappings",
		"Screen": _Screen,
		"ActionMap": lambda *args, **kwargs: None,
		"MenuList": _MenuList,
		"Label": _Widget,
		"Pixmap": _Widget,
		"MessageBox": _MessageBox,
		"ChoiceBox": object(),
		"VirtualKeyBoard": object(),
		"DPS_PathSelector": object(),
		"eListboxPythonMultiContent": _MultiContent,
		"gFont": lambda *args: args,
		"RT_HALIGN_LEFT": 1,
		"RT_VALIGN_CENTER": 16,
		"getGuiElements": lambda: {"key_red": "", "key_green": ""},
		"config": _config(folder),
		"printl": _quiet,
		"_": lambda text: text,
		"etree": common.etree,
		"checkXmlFile": common.checkXmlFile,
		"getXmlContent": common.getXmlContent,
		"writeXmlContent": common.writeXmlContent,
	}
	exec(compile(_module(nodes), MAPPINGS, "exec"), scope)
	return scope


class _Box(object):
	"""The configuration folder of a box, and its Mappings screen."""
	def __init__(self):
		self.folder = tempfile.mkdtemp()
		self.location = os.path.join(self.folder, "mountMappings")
		self.session = _Session()
		self.classes = _mappings_classes(self.folder)

	def remove(self):
		shutil.rmtree(self.folder, ignore_errors=True)

	def put(self, content):
		with open(self.location, "wb") as handle:
			handle.write(content)

	def onDisk(self):
		with open(self.location, "rb") as handle:
			return handle.read()

	def openMappings(self, serverID="1"):
		"""The Mappings screen of one server, as its own __init__ leaves it."""
		return self.classes["DPS_Mappings"](self.session, serverID, [])

	def shown(self, serverID="1"):
		"""The rows of the Mappings screen, (id, folder on the box, path on the
		server), or None when the screen says it cannot read the file."""
		screen = self.openMappings(serverID)
		if screen.error:
			return None
		return [(row[1][7], row[2][7], row[3][7]) for row in screen["content"].list]

	def add(self, remote, local, serverID="1"):
		"""GREEN on the Mappings screen: the folder picked on the box, then
		the path typed on the on-screen keyboard."""
		screen = self.openMappings(serverID)
		assert not screen.error, "the Mappings screen could not read the file"
		screen.setLocalPathCallback(local, "mapping")
		screen.setRemotePathCallback(remote)

	def delete(self, row, serverID="1"):
		"""RED on the Mappings screen, with the cursor on that row."""
		screen = self.openMappings(serverID)
		assert not screen.error, "the Mappings screen could not read the file"
		screen["content"].moveToIndex(row)
		screen.redKey()


class _BoxCase(unittest.TestCase):
	def setUp(self):
		self.box = _Box()
		self.addCleanup(self.box.remove)

	def fresh(self):
		box = _Box()
		self.addCleanup(box.remove)
		return box


class TestAPathIsKeptAsGiven(_BoxCase):

	def test_an_ordinary_mapping(self):
		self.box.add("/volume1/films/", "/media/net/films/")
		self.assertEqual(self.box.shown(), [("1", "/media/net/films/", "/volume1/films/")])

	def test_the_path_comes_back_as_it_was_typed(self):
		for what, remote, local in AWKWARD:
			box = self.fresh()
			box.add(remote, local)
			self.assertEqual(box.shown(), [("1", local, remote)], what)

	def test_the_mappings_around_it_are_still_there(self):
		for what, remote, local in AWKWARD:
			box = self.fresh()
			box.add("/volume1/before/", "/media/net/before/")
			box.add(remote, local)
			box.add("/volume1/after/", "/media/net/after/")
			self.assertEqual(box.shown(), [
				("1", "/media/net/before/", "/volume1/before/"),
				("2", local, remote),
				("3", "/media/net/after/", "/volume1/after/"),
			], what)

	def test_it_can_be_deleted_and_so_can_its_neighbours(self):
		for what, remote, local in AWKWARD:
			box = self.fresh()
			box.add("/volume1/before/", "/media/net/before/")
			box.add(remote, local)
			box.add("/volume1/after/", "/media/net/after/")
			box.delete(0)
			self.assertEqual(box.shown(), [("2", local, remote), ("3", "/media/net/after/", "/volume1/after/")], what)
			box.delete(0)
			self.assertEqual(box.shown(), [("3", "/media/net/after/", "/volume1/after/")], what)

	def test_a_server_without_mappings_gets_its_own_list(self):
		self.box.add("/volume1/films/", "/media/net/films/", serverID="1")
		self.box.add("/volume1/Films & Series/", "/media/net/fs/", serverID="2")
		self.assertEqual(self.box.shown("1"), [("1", "/media/net/films/", "/volume1/films/")])
		self.assertEqual(self.box.shown("2"), [("1", "/media/net/fs/", "/volume1/Films & Series/")])
		self.assertEqual(self.box.shown("3"), [])

	def test_the_id_of_the_server_is_kept_as_given_too(self):
		"""Server ids are plain numbers today; the list of a server is found
		by its id whatever it holds."""
		self.box.add("/volume1/films/", "/media/net/films/", serverID="home & office")
		self.assertEqual(self.box.shown("home & office"), [("1", "/media/net/films/", "/volume1/films/")])
		self.assertEqual(self.box.shown("1"), [])

	def test_any_xml_reader_finds_a_mapping_with_two_paths(self):
		"""Not only our own reader: the file is ordinary XML, a <mapping> with
		its attributes, whatever the paths hold."""
		for what, remote, local in AWKWARD:
			box = self.fresh()
			box.add(remote, local)
			root = plainElementTree.fromstring(box.onDisk())
			self.assertEqual([server.tag for server in root], ["server"], what)
			self.assertEqual([server.get("id") for server in root], ["1"], what)
			found = [(m.tag, m.get("id"), m.get("remotePathPart"), m.get("localPathPart")) for m in root[0]]
			self.assertEqual(found, [("mapping", "1", remote, local)], what)

	def test_a_path_with_an_accent_never_damages_the_file(self):
		"""Python 3 keeps it. The Python 2.7 of a PC, given the path as bytes,
		has always refused it while writing, and still does - what matters there
		is that the file is the one that was there before. What the Python of a
		6.4 image does with such a path was not measured: either outcome passes."""
		self.box.add("/volume1/films/", "/media/net/films/")
		accented = u"/volume1/pel\u00edculas/"
		if sys.version_info[0] < 3:
			accented = accented.encode("utf-8")  # as bytes: the case that is refused there
		try:
			self.box.add(accented, "/media/net/pelis/")
			kept = True
		except UnicodeError:
			kept = False
		rows = self.box.shown()
		self.assertEqual(rows[0], ("1", "/media/net/films/", "/volume1/films/"))
		if sys.version_info[0] >= 3:
			self.assertTrue(kept)
		if kept:
			self.assertEqual(rows[1:], [("2", "/media/net/pelis/", accented)])
		else:
			self.assertEqual(rows[1:], [])


class TestAFileFromTheReleasedVersion(_BoxCase):
	"""The boxes keep the file they have: the new code reads it and goes on
	from it."""

	def test_its_mappings_are_listed(self):
		self.box.put(RELEASED_FILE)
		self.assertEqual(self.box.shown(), [
			("1", "/media/net/films/", "/volume1/films/"),
			("2", "/media/net/videos/", "C:\\Videos\\"),
		])

	def test_a_new_one_is_added_after_them(self):
		self.box.put(RELEASED_FILE)
		self.box.add("/volume1/Films & Series/", "/media/net/fs/")
		self.assertEqual(self.box.shown(), [
			("1", "/media/net/films/", "/volume1/films/"),
			("2", "/media/net/videos/", "C:\\Videos\\"),
			("3", "/media/net/fs/", "/volume1/Films & Series/"),
		])

	def test_an_old_one_can_be_deleted(self):
		self.box.put(RELEASED_FILE)
		self.box.add("/volume1/Films & Series/", "/media/net/fs/")
		self.box.delete(0)
		self.assertEqual(self.box.shown(), [
			("2", "/media/net/videos/", "C:\\Videos\\"),
			("3", "/media/net/fs/", "/volume1/Films & Series/"),
		])

	def test_a_file_it_already_damaged_is_not_touched(self):
		"""Nothing here repairs a file the released version left unreadable:
		the screen says so, as before, and the file stays as it is."""
		self.box.put(DAMAGED_FILE)
		screen = self.box.openMappings()
		self.assertTrue(screen.error)
		screen.finishLayout()
		self.assertEqual(self.box.session.messages(), [UNREADABLE])
		self.assertTrue(screen.closed)
		self.assertEqual(self.box.onDisk(), DAMAGED_FILE)


# what the Mappings screen may find the next time it reads a file it could
# read when it opened: (what happened to the file, the file now)
NO_LONGER_READABLE = [
	("the released version added a path with an ampersand", DAMAGED_FILE),
	("it was cut short", RELEASED_FILE[:60]),
	("it is empty", b""),
	("it is not XML", b"mappings\n"),
]


class TestTheFileBreaksWhileTheScreenIsOpen(_BoxCase):
	"""The Mappings screen reads the file when it opens, and GREEN and RED
	read it again before they write. A file that was fine the first time and
	cannot be read the second made both keys raise. They give the answer the
	screen gives when it cannot open the file, and leave the file as it is."""

	def opened(self, later):
		"""A box with its Mappings screen open on two mappings, and the file
		as it is after that (None: no file any more)."""
		box = self.fresh()
		box.put(RELEASED_FILE)
		screen = box.openMappings()
		self.assertFalse(screen.error)
		self.assertEqual(len(screen["content"].list), 2)
		if later is None:
			os.remove(box.location)
		else:
			box.put(later)
		return box, screen

	def green(self, screen, picked=None):
		"""GREEN: a folder of the server picked from the list or, with none
		picked, the path typed on the on-screen keyboard."""
		if picked:
			screen.setSelectedRemotePath((picked, picked, 0))
			screen.setLocalPathCallback("/media/net/new/", "mapping")
		else:
			screen.setLocalPathCallback("/media/net/new/", "mapping")
			screen.setRemotePathCallback("/volume1/new/")

	def test_green_says_so_and_leaves_the_file(self):
		for what, later in NO_LONGER_READABLE:
			for picked in (None, "/volume1/new/"):
				box, screen = self.opened(later)
				self.green(screen, picked)
				self.assertEqual(box.session.messages(), [UNREADABLE], what)
				self.assertEqual(box.onDisk(), later, what)
				self.assertTrue(screen.closed, what)

	def test_red_says_so_and_leaves_the_file(self):
		for what, later in NO_LONGER_READABLE:
			box, screen = self.opened(later)
			screen["content"].moveToIndex(1)
			screen.redKey()
			self.assertEqual(box.session.messages(), [UNREADABLE], what)
			self.assertEqual(box.onDisk(), later, what)
			self.assertTrue(screen.closed, what)

	def test_a_file_that_can_still_be_read_gets_no_message(self):
		for picked in (None, "/volume1/new/"):
			box, screen = self.opened(RELEASED_FILE)
			self.green(screen, picked)
			self.assertTrue(screen.closed)
			box.delete(0)
			self.assertEqual(box.session.messages(), [])
			self.assertEqual(box.shown(), [
				("2", "/media/net/videos/", "C:\\Videos\\"),
				("3", "/media/net/new/", "/volume1/new/"),
			])

	def test_the_first_mapping_of_a_server_gets_no_message_either(self):
		"""It takes two passes over the file: one writes the node of the
		server, the next one adds the mapping. The answer is the last one."""
		self.box.put(RELEASED_FILE)
		self.box.add("/volume9/films/", "/media/net/nine/", serverID="9")
		self.assertEqual(self.box.session.messages(), [])
		self.assertEqual(self.box.shown("9"), [("1", "/media/net/nine/", "/volume9/films/")])

		nothing = self.fresh()  # not even a file
		nothing.add("/volume9/films/", "/media/net/nine/", serverID="9")
		self.assertEqual(nothing.session.messages(), [])
		self.assertEqual(nothing.shown("9"), [("1", "/media/net/nine/", "/volume9/films/")])

	def test_the_file_breaks_between_the_two_passes(self):
		"""The node of the server is written, and the file cannot be read
		when the mapping is to be added: that is the answer."""
		box = self.fresh()
		box.put(RELEASED_FILE)
		screen = box.openMappings("9")
		self.assertFalse(screen.error)
		written = box.classes["writeXmlContent"]
		writes = []

		def writtenAndThenBroken(tree, location):
			written(tree, location)
			writes.append(box.onDisk())
			box.put(DAMAGED_FILE)

		box.classes["writeXmlContent"] = writtenAndThenBroken
		self.green(screen)
		self.assertEqual(len(writes), 1)
		self.assertIn(b'<server id="9"', writes[0])
		self.assertEqual(box.session.messages(), [UNREADABLE])
		self.assertEqual(box.onDisk(), DAMAGED_FILE)
		self.assertTrue(screen.closed)

	def test_a_file_that_is_gone_is_not_a_file_that_cannot_be_read(self):
		"""GREEN starts the file again, as it did, and RED finds nothing to
		take: neither has anything to complain about."""
		box, screen = self.opened(None)
		self.green(screen)
		self.assertEqual(box.session.messages(), [])
		self.assertEqual(box.shown(), [("1", "/media/net/new/", "/volume1/new/")])

		box, screen = self.opened(None)
		screen["content"].moveToIndex(1)
		screen.redKey()
		self.assertEqual(box.session.messages(), [])
		self.assertEqual(box.onDisk(), b"<xml></xml>")
		self.assertTrue(screen.closed)


class _FileList(object):
	"""enigma2's FileList as far as the selector asks it: the rows, (name,
	path), and the one the cursor is on. It opens on the first row, as the
	real one does."""
	rows = [("<List of Storage Devices>", None), ("hdd", "/hdd/"), ("media", "/media/")]

	def __init__(self, directory, **kwargs):
		self.directory = directory
		self.index = 0

	def getSelection(self):
		return (self.rows[self.index][1], True)

	def down(self):
		self.index += 1


class _PlexScreen(object):
	def __init__(self):
		pass

	def setColorFunctionIcons(self):
		pass


class _AnsweringScreen(_Screen):
	"""A Screen that is opened to be answered: what it was closed with."""
	def __init__(self, session=None):
		_Screen.__init__(self, session)
		self.onLayoutFinish = []
		self.answer = None

	def close(self, *args):
		self.closed = True
		self.answer = args

	def setTitle(self, title):
		pass


def _selector_class(rows=None):
	"""DPS_PathSelector as it is in the source, its keys included: the
	ActionMap stand-in is the table of what each key runs."""
	nodes = [node for node in _parse(SELECTOR).body if isinstance(node, ast.ClassDef)]
	assert [node.name for node in nodes] == ["DPS_PathSelector"], nodes
	fileList = _FileList if rows is None else type("_FileListOf", (_FileList,), {"rows": rows})
	scope = {
		"__name__": FAKE_PACKAGE + ".DP_PathSelector",
		"Screen": _AnsweringScreen,
		"DPH_PlexScreen": _PlexScreen,
		"ActionMap": lambda contexts, actions, prio=0: actions,
		"FileList": fileList,
		"Label": _Widget,
		"Pixmap": _Widget,
		"getGuiElements": lambda: {},
		"printl": _quiet,
		"_": lambda text: text,
	}
	exec(compile(_module(nodes), SELECTOR, "exec"), scope)
	return scope["DPS_PathSelector"]


def _methods(path, className, wanted, scope):
	"""The real methods of a class that is not built here."""
	node = [n for n in _parse(path).body if isinstance(n, ast.ClassDef) and n.name == className][0]
	picked = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
	assert sorted(n.name for n in picked) == sorted(wanted), [n.name for n in picked]
	exec(compile(_module(picked), path, "exec"), scope)
	return scope


class _GreenCase(_BoxCase):
	"""GREEN on the Mappings screen, followed the way the box follows it:
	every screen that is opened is answered through the one that waits for
	it. The folder selector is the real one."""

	def setUp(self):
		_BoxCase.setUp(self)
		self.box.put(RELEASED_FILE)
		self.Selector = _selector_class()
		self.box.classes["DPS_PathSelector"] = self.Selector

	def mappings(self, serverpaths=()):
		screen = self.box.classes["DPS_Mappings"](self.box.session, "1", list(serverpaths))
		self.assertFalse(screen.error)
		return screen

	def names(self):
		"""What has been opened so far, in order."""
		known = dict((id(self.box.classes[name]), name) for name in ("ChoiceBox", "VirtualKeyBoard", "DPS_PathSelector"))
		known[id(_MessageBox)] = "MessageBox"
		return [known[id(screen)] for screen, args, kwargs in self.box.session.opened]

	def last(self):
		return self.box.session.opened[-1]

	def answer(self, *answer):
		"""The screen on top is closed with this."""
		self.box.session.waiting[-1](*answer)

	def selector(self, key, down=1):
		"""The folder selector on top, as it was asked for: the cursor is
		moved down and the key is pressed. Its answer goes to who waits."""
		screen, args, kwargs = self.last()
		self.assertIs(screen, self.Selector)
		selector = screen(self.box.session, *args, **kwargs)
		for step in range(down):
			selector["filelist"].down()
		selector["actions"][key]()
		self.assertTrue(selector.closed)
		self.answer(*selector.answer)
		return selector


class TestGreenAddEntry(_GreenCase):
	"""GREEN, "Add Entry": the folder on the box and then the path of the
	server, typed. No list of folders of the server ever comes here."""

	def test_green_goes_straight_to_the_folders_of_the_box(self):
		screen = self.mappings()
		screen.greenKey()
		self.assertEqual(self.names(), ["DPS_PathSelector"])
		self.assertEqual(self.last()[1], ("/", "mapping"))
		self.assertFalse(screen.closed)

	def test_with_folders_of_the_server_the_list_is_asked_first(self):
		screen = self.mappings(["/volume1/films/", "/volume1/series/"])
		screen.greenKey()
		self.assertEqual(self.names(), ["ChoiceBox"])
		self.assertEqual(self.last()[2]["list"], [
			("/volume1/films/", "/volume1/films/", 0),
			("/volume1/series/", "/volume1/series/", 1),
		])
		# left with nothing picked: the path will be typed
		self.answer(None)
		self.assertEqual(self.names(), ["ChoiceBox", "DPS_PathSelector"])
		self.selector("green")
		self.assertEqual(self.names(), ["ChoiceBox", "DPS_PathSelector", "VirtualKeyBoard"])

	def test_one_picked_from_the_list_needs_no_keyboard(self):
		screen = self.mappings(["/volume1/films/", "/volume1/series/"])
		screen.greenKey()
		self.answer(("/volume1/series/", "/volume1/series/", 1))
		self.selector("green")
		self.assertEqual(self.names(), ["ChoiceBox", "DPS_PathSelector"])
		self.assertTrue(screen.closed)
		self.assertEqual(self.box.shown()[-1], ("3", "/hdd/", "/volume1/series/"))

	def test_the_keyboard_starts_empty(self):
		screen = self.mappings()
		screen.greenKey()
		self.selector("green")
		self.assertEqual(self.names(), ["DPS_PathSelector", "VirtualKeyBoard"])
		self.assertEqual(self.last()[2], {"title": KEYBOARD_TITLE, "text": ""})

	def test_the_keyboard_accepted_as_it_opens_adds_nothing(self):
		"""With the three examples in it, that was a mapping to them."""
		screen = self.mappings()
		screen.greenKey()
		self.selector("green")
		self.answer(self.last()[2]["text"])
		self.assertEqual(self.box.session.messages(), [NOT_COMPLETED])
		self.assertEqual(self.box.onDisk(), RELEASED_FILE)
		self.assertTrue(screen.closed)

	def test_left_with_exit_the_keyboard_adds_nothing(self):
		screen = self.mappings()
		screen.greenKey()
		self.selector("green")
		self.answer(None)
		self.assertEqual(self.box.session.messages(), [NOT_COMPLETED])
		self.assertEqual(self.box.onDisk(), RELEASED_FILE)
		self.assertTrue(screen.closed)

	def test_the_path_that_is_typed_is_the_mapping(self):
		for what, remote, local in AWKWARD:
			box = self.fresh()
			box.put(RELEASED_FILE)
			box.classes["DPS_PathSelector"] = self.Selector
			self.box = box
			screen = self.mappings()
			screen.greenKey()
			self.selector("green")
			self.answer(remote)
			self.assertEqual(box.session.messages(), [], what)
			self.assertEqual(box.shown()[-1], ("3", "/hdd/", remote), what)
			self.assertTrue(screen.closed, what)


class TestCancelOfTheFolderSelector(_GreenCase):
	"""RED "Cancel" and EXIT of the folder selector choose no folder."""

	def pressed(self, key, down, rows=None, initDir="/", myType="mapping"):
		selector = _selector_class(rows)(self.box.session, initDir, myType)
		for step in range(down):
			selector["filelist"].down()
		selector["actions"][key]()
		self.assertTrue(selector.closed)
		return selector.answer

	def test_cancel_and_exit_answer_with_no_folder(self):
		for key in ("red", "back"):
			for down in (0, 1, 2):
				self.assertEqual(self.pressed(key, down), (None, "mapping"), (key, down))

	def test_ok_answers_with_the_folder_under_the_cursor(self):
		self.assertEqual(self.pressed("green", 0), (None, "mapping"))
		self.assertEqual(self.pressed("green", 1), ("/hdd/", "mapping"))
		self.assertEqual(self.pressed("green", 2), ("/media/", "mapping"))

	def test_cancelled_on_a_folder_no_mapping_is_added(self):
		for key in ("red", "back"):
			box = self.fresh()
			box.put(RELEASED_FILE)
			box.classes["DPS_PathSelector"] = self.Selector
			self.box = box
			screen = self.mappings()
			screen.greenKey()
			self.selector(key)
			self.assertEqual(self.names(), ["DPS_PathSelector", "MessageBox"], key)
			self.assertEqual(box.session.messages(), [NOT_COMPLETED], key)
			self.assertEqual(box.onDisk(), RELEASED_FILE, key)
			self.assertTrue(screen.closed, key)

	def test_cancelled_after_a_folder_of_the_server_was_picked(self):
		"""Nothing was left to ask: the mapping was written as "Cancel" was
		pressed."""
		for key in ("red", "back"):
			box = self.fresh()
			box.put(RELEASED_FILE)
			box.classes["DPS_PathSelector"] = self.Selector
			self.box = box
			screen = self.mappings(["/volume1/films/"])
			screen.greenKey()
			self.answer(("/volume1/films/", "/volume1/films/", 0))
			self.selector(key)
			self.assertEqual(box.session.messages(), [NOT_COMPLETED], key)
			self.assertEqual(box.onDisk(), RELEASED_FILE, key)
			self.assertTrue(screen.closed, key)

	def test_ok_on_the_row_without_a_folder_adds_nothing_either(self):
		screen = self.mappings()
		screen.greenKey()
		self.selector("green", down=0)
		self.assertEqual(self.box.session.messages(), [NOT_COMPLETED])
		self.assertEqual(self.box.onDisk(), RELEASED_FILE)
		self.assertTrue(screen.closed)


class _SettingsFile(object):
	def __init__(self):
		self.saves = 0

	def save(self):
		self.saves += 1


class TestCancelOnAFolderRowOfTheSettings(_BoxCase):
	"""General Settings opens the same selector on the folder a row holds.
	The cursor starts on its first row, and inside a folder that row is the
	folder above: opened and left again, the row took the folder above."""

	ROWS = [("media", "mediafolderpath"), ("config", "configfolderpath"), ("player", "playerTempPath"), ("log", "logfolderpath")]
	HELD = "/media/hdd/dreamfin/media/"
	INSIDE = [("<Parent Directory>", "/media/hdd/dreamfin/"), ("posters", "/media/hdd/dreamfin/media/posters/")]

	def setUp(self):
		_BoxCase.setUp(self)
		self.Selector = _selector_class(self.INSIDE)
		self.file = _SettingsFile()
		scope = {
			"printl": _quiet,
			"config": _Bag(plugins=_Bag(dreamfin=self.file)),
			"DPS_PathSelector": self.Selector,
		}
		methods = _methods(SETTINGS, "DPS_Settings", ["ok", "savePathConfig"], scope)

		class Settings(dict):
			"""The settings screen as far as OK on a folder row goes."""
			def __init__(inner, session):
				dict.__init__(inner)
				inner.session = session
				for myType, name in self.ROWS:
					setattr(inner, name, (name, _Value(self.HELD)))

		Settings.ok = methods["ok"]
		Settings.savePathConfig = methods["savePathConfig"]
		self.Settings = Settings

	def row(self, name, key, down=0):
		"""OK on that row, and the key in the selector it opens. Answers with
		the folder the row holds afterwards."""
		session = _Session()
		settings = self.Settings(session)
		settings["config"] = _MenuList([getattr(settings, name)])
		settings.ok()
		(screen, args, kwargs), waiting = session.opened[-1], session.waiting[-1]
		self.assertIs(screen, self.Selector)
		self.assertEqual(args[0], self.HELD)
		selector = screen(session, *args, **kwargs)
		for step in range(down):
			selector["filelist"].down()
		selector["actions"][key]()
		waiting(*selector.answer)
		return getattr(settings, name)[1].value

	def test_opened_and_left_again_the_row_keeps_its_folder(self):
		for myType, name in self.ROWS:
			for key in ("red", "back"):
				self.assertEqual(self.row(name, key), self.HELD, (myType, key))

	def test_cancelled_on_another_folder_the_row_keeps_its_folder(self):
		for myType, name in self.ROWS:
			for key in ("red", "back"):
				self.assertEqual(self.row(name, key, down=1), self.HELD, (myType, key))

	def test_ok_gives_the_row_the_folder_under_the_cursor(self):
		for myType, name in self.ROWS:
			self.assertEqual(self.row(name, "green"), "/media/hdd/dreamfin/", myType)
			self.assertEqual(self.row(name, "green", down=1), "/media/hdd/dreamfin/media/posters/", myType)

	def test_each_row_asks_for_its_own_kind(self):
		for myType, name in self.ROWS:
			session = _Session()
			settings = self.Settings(session)
			settings["config"] = _MenuList([getattr(settings, name)])
			settings.ok()
			self.assertEqual(session.opened[-1][1], (self.HELD, myType))


def _view_class(box):
	"""A library view with the real "use for Mapping" methods of DP_View."""
	wanted = ["useForMappingHelper", "checkForDuplicateMapping", "reduceMappings", "getIndexOfLastName"]
	node = [n for n in _parse(VIEW).body if isinstance(n, ast.ClassDef) and n.name == "DP_View"][0]
	picked = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
	assert sorted(n.name for n in picked) == sorted(wanted), [n.name for n in picked]
	scope = {
		"__name__": FAKE_PACKAGE + ".DP_View",
		"__package__": FAKE_PACKAGE,
		"config": _config(box.folder),
		"printl": _quiet,
		"_": lambda text: text,
		"MessageBox": _MessageBox,
		"checkXmlFile": common.checkXmlFile,
		"getXmlContent": common.getXmlContent,
	}
	exec(compile(_module(picked), VIEW, "exec"), scope)

	class View(object):
		"""Stand-in for the library screen. Where the file is on the box is
		its own answer: the real search walks /hdd."""
		def __init__(self, serverPath, foundAt):
			self.widgets = {"file": _Widget(serverPath)}
			self.session = box.session
			self.serverConfig = _Bag(id=_Value("1"))
			self.foundAt = foundAt
			self.searched = []

		def __getitem__(self, name):
			return self.widgets[name]

		def searchForLocalFile(self, fileName):
			self.searched.append(fileName)
			return self.foundAt

	for name in wanted:
		setattr(View, name, scope[name])
	return View


class _KeyCase(_BoxCase):
	"""A box, its Mappings screen and a library view with the BLUE key."""

	def setUp(self):
		_BoxCase.setUp(self)
		# the method imports the list class with "from .DP_Mappings import ..."
		package = types.ModuleType(FAKE_PACKAGE)
		package.__path__ = []
		module = types.ModuleType(FAKE_PACKAGE + ".DP_Mappings")
		module.DPS_MappingsEntryList = self.box.classes["DPS_MappingsEntryList"]
		for name, mod in ((FAKE_PACKAGE, package), (FAKE_PACKAGE + ".DP_Mappings", module)):
			sys.modules[name] = mod
			self.addCleanup(sys.modules.pop, name, None)
		self.View = _view_class(self.box)

	def press(self, serverPath, foundAt):
		view = self.View(serverPath, foundAt)
		view.useForMappingHelper()
		return view


class TestUseForMapping(_KeyCase):
	"""Key 3 and then BLUE on a title: the folder its file is in on the
	server is mapped to the folder the same file is in on the box."""

	def test_the_two_folders_are_mapped(self):
		view = self.press("/volume1/video/alien.mkv", "/hdd/movie/alien.mkv")
		self.assertEqual(view.searched, ["alien.mkv"])
		self.assertEqual(self.box.shown(), [("1", "/hdd/movie/", "/volume1/video/")])
		self.assertEqual(len(self.box.session.messages()), 1)

	def test_the_folders_they_share_are_left_out(self):
		self.press("/volume1/video/Alien (1979)/alien.mkv", "/hdd/movie/Alien (1979)/alien.mkv")
		self.assertEqual(self.box.shown(), [("1", "/hdd/movie/", "/volume1/video/")])

	def test_a_folder_with_an_ampersand(self):
		self.press("/volume1/Films & Series/alien.mkv", "/hdd/movie/alien.mkv")
		self.assertEqual(self.box.shown(), [("1", "/hdd/movie/", "/volume1/Films & Series/")])

	def test_a_windows_path_keeps_its_backslashes(self):
		self.press("D:\\Media & More\\Alien\\alien.mkv", "/hdd/movie/Alien/alien.mkv")
		self.assertEqual(self.box.shown(), [("1", "/hdd/movie/", "D:\\Media & More\\")])

	def test_pressed_twice_it_is_added_once(self):
		self.press("/volume1/Films & Series/alien.mkv", "/hdd/movie/alien.mkv")
		self.press("/volume1/Films & Series/alien.mkv", "/hdd/movie/alien.mkv")
		self.assertEqual(self.box.shown(), [("1", "/hdd/movie/", "/volume1/Films & Series/")])
		self.assertEqual(len(self.box.session.messages()), 2)

	def test_a_file_that_is_not_on_the_box_adds_nothing(self):
		self.box.put(RELEASED_FILE)
		self.press("/volume1/video/alien.mkv", None)
		self.assertEqual(self.box.onDisk(), RELEASED_FILE)
		self.assertEqual(len(self.box.session.messages()), 1)

	def test_a_mappings_file_that_cannot_be_read_is_left_alone(self):
		"""The same answer the Mappings screen gives, and the file as it was."""
		self.box.put(DAMAGED_FILE)
		self.press("/volume1/video/alien.mkv", "/hdd/movie/alien.mkv")
		self.assertEqual(self.box.session.messages(), ["\n" + UNREADABLE])
		self.assertEqual(self.box.onDisk(), DAMAGED_FILE)


class TestTheFoldersOfAMapping(_KeyCase):
	"""The folders that both paths end in are left out: the last ones, and
	whole names. What is stored has to lead from the path the server gives to
	the file on the box."""

	def mapping(self, serverPath, foundAt):
		"""What the key stores for a title with that path on the server whose
		file is at that one on the box: (part of the server, part of the box)."""
		self.press(serverPath, foundAt)
		messages = self.box.session.messages()
		self.assertEqual(len(messages), 1)
		self.assertIn("Mapping added successfully.", messages[0])
		rows = self.box.shown()
		self.assertEqual(len(rows), 1)
		number, boxPart, serverPart = rows[0]
		self.assertEqual(number, "1")
		# each part is the beginning of its path, and what follows the part of
		# the server is what follows the part of the box
		self.assertEqual(serverPath[:len(serverPart)], serverPart)
		self.assertEqual(boxPart + serverPath[len(serverPart):].replace("\\", "/"), foundAt)
		return serverPart, boxPart

	def test_a_folder_of_the_box_whose_name_begins_with_that_of_the_server(self):
		self.assertEqual(self.mapping("/volume1/music/Film.mkv", "/hdd/net/music.box/Film.mkv"),
			("/volume1/music/", "/hdd/net/music.box/"))

	def test_a_folder_of_the_box_whose_name_ends_with_that_of_the_server(self):
		self.assertEqual(self.mapping("/volume1/music/Film.mkv", "/hdd/net/oldmusic/Film.mkv"),
			("/volume1/music/", "/hdd/net/oldmusic/"))

	def test_a_folder_of_the_server_whose_name_begins_with_that_of_the_box(self):
		self.assertEqual(self.mapping("/volume1/music.old/Film.mkv", "/hdd/net/music/Film.mkv"),
			("/volume1/music.old/", "/hdd/net/music/"))

	def test_the_name_inside_that_of_a_folder_further_up_on_the_box(self):
		self.assertEqual(self.mapping("/volume1/video/Film.mkv", "/hdd/videos-nas/films/Film.mkv"),
			("/volume1/video/", "/hdd/videos-nas/films/"))

	def test_a_folder_of_that_name_further_up_on_the_box(self):
		self.assertEqual(self.mapping("/volume1/hdd/Film.mkv", "/hdd/x/Film.mkv"),
			("/volume1/hdd/", "/hdd/x/"))

	def test_a_folder_that_the_path_of_the_server_has_twice(self):
		self.assertEqual(self.mapping("/data/films/hd/films/Film.mkv", "/hdd/films/Film.mkv"),
			("/data/films/hd/", "/hdd/"))

	def test_a_folder_that_the_path_of_the_box_has_twice(self):
		self.assertEqual(self.mapping("/data/films/Film.mkv", "/hdd/films/copy/films/Film.mkv"),
			("/data/", "/hdd/films/copy/"))

	def test_the_name_of_the_file_in_that_of_a_folder_of_the_server(self):
		self.assertEqual(self.mapping("/volume1/Film.mkv.parts/Film.mkv", "/hdd/other/Film.mkv"),
			("/volume1/Film.mkv.parts/", "/hdd/other/"))

	def test_the_name_of_the_file_in_that_of_a_folder_of_the_box(self):
		self.assertEqual(self.mapping("/volume1/other/Film.mkv", "/hdd/Film.mkv.parts/Film.mkv"),
			("/volume1/other/", "/hdd/Film.mkv.parts/"))

	def test_names_that_differ_in_their_capitals_are_not_the_same(self):
		self.assertEqual(self.mapping("/volume1/Films/Film.mkv", "/hdd/net/films/Film.mkv"),
			("/volume1/Films/", "/hdd/net/films/"))

	def test_a_folder_with_an_accent_that_both_end_in(self):
		self.assertEqual(self.mapping("/volume1/Pel·lícules/Film.mkv", "/hdd/net/Pel·lícules/Film.mkv"),
			("/volume1/", "/hdd/net/"))

	def test_all_the_folders_of_the_box_are_at_the_end_of_those_of_the_server(self):
		self.assertEqual(self.mapping("/mnt/hdd/Films/Film.mkv", "/hdd/Films/Film.mkv"), ("/mnt/", "/"))

	def test_the_same_path_on_both(self):
		self.assertEqual(self.mapping("/hdd/Films/Film.mkv", "/hdd/Films/Film.mkv"), ("/", "/"))

	def test_a_title_at_the_top_of_the_server(self):
		self.assertEqual(self.mapping("/Film.mkv", "/hdd/net/Film.mkv"), ("/", "/hdd/net/"))

	def test_the_drive_of_a_windows_path_stays(self):
		self.assertEqual(self.mapping("C:\\Videos\\Film.mkv", "/hdd/Videos/Film.mkv"), ("C:\\", "/hdd/"))

	def test_a_path_of_the_server_without_a_folder_is_left_whole(self):
		# never a part of the server with nothing in it
		self.assertEqual(self.mapping("Film.mkv", "/hdd/net/Film.mkv"), ("Film.mkv", "/hdd/net/Film.mkv"))


class TestTheFileBreaksUnderTheKey(_KeyCase):
	"""The BLUE key reads the file to look for a duplicate, and the list
	reads it again to add the mapping. If it stops being readable between
	the two, nothing is added: the key says that, and not "added"."""

	ALIEN = ("/volume1/video/alien.mkv", "/hdd/movie/alien.mkv")

	def press(self, later):
		"""The key on a box with two mappings. Once it has looked for a
		duplicate, the file is replaced by `later` (None: left as it is)."""
		box = self.box
		box.put(RELEASED_FILE)
		view = self.View(*self.ALIEN)
		real = self.View.checkForDuplicateMapping

		def lookedUp(*args):
			unique = real(view, *args)
			if later is not None:
				box.put(later)
			return unique

		view.checkForDuplicateMapping = lookedUp
		view.useForMappingHelper()

	def test_it_is_not_reported_as_added(self):
		self.press(DAMAGED_FILE)
		self.assertEqual(self.box.session.messages(), ["\n" + UNREADABLE])
		self.assertEqual(self.box.onDisk(), DAMAGED_FILE)

	def test_a_file_that_did_not_break_is(self):
		self.press(None)
		messages = self.box.session.messages()
		self.assertEqual(len(messages), 1)
		self.assertTrue(messages[0].startswith("\nMapping added successfully."), messages)
		self.assertEqual(self.box.shown()[-1], ("3", "/hdd/movie/", "/volume1/video/"))


class TestTheIdOfANewMapping(_KeyCase):
	"""RED on the Mappings screen deletes by id, so two mappings of a server
	with the same id go together. The id of a new one was one more than the
	last a list on screen had shown, and the BLUE key shows no list: each of
	its mappings got the id 1."""

	ALIEN = ("/volume1/video/alien.mkv", "/hdd/movie/alien.mkv")
	BRAZIL = ("/volume2/cinema/brazil.mkv", "/media/usb/films/brazil.mkv")

	def ids(self, serverID="1"):
		return [row[0] for row in self.box.shown(serverID)]

	def test_the_key_goes_on_from_the_mappings_there_are(self):
		self.box.put(RELEASED_FILE)
		self.press(*self.ALIEN)
		self.assertEqual(self.box.shown(), [
			("1", "/media/net/films/", "/volume1/films/"),
			("2", "/media/net/videos/", "C:\\Videos\\"),
			("3", "/hdd/movie/", "/volume1/video/"),
		])

	def test_two_presses_give_two_ids(self):
		self.press(*self.ALIEN)
		self.press(*self.BRAZIL)
		self.assertEqual(self.box.shown(), [
			("1", "/hdd/movie/", "/volume1/video/"),
			("2", "/media/usb/films/", "/volume2/cinema/"),
		])

	def test_red_on_an_old_mapping_leaves_the_one_of_the_key(self):
		self.box.put(RELEASED_FILE)
		self.press(*self.ALIEN)
		self.box.delete(0)
		self.assertEqual(self.box.shown(), [
			("2", "/media/net/videos/", "C:\\Videos\\"),
			("3", "/hdd/movie/", "/volume1/video/"),
		])

	def test_the_key_and_then_the_screen(self):
		self.box.put(RELEASED_FILE)
		self.press(*self.ALIEN)
		self.box.add("/volume1/music/", "/media/net/music/")
		self.assertEqual(self.ids(), ["1", "2", "3", "4"])

	def test_the_screen_and_then_the_key(self):
		self.box.add("/volume1/music/", "/media/net/music/")
		self.press(*self.ALIEN)
		self.assertEqual(self.ids(), ["1", "2"])

	def test_a_file_that_has_a_repeated_id_gets_no_more_of_them(self):
		"""The mappings that already share an id keep it: nothing here gives
		them new ones. What is added from now on gets an id of its own."""
		self.box.put(REPEATED_FILE)
		self.assertEqual(self.ids(), ["1", "2", "1"])
		self.box.add("/volume1/music/", "/media/net/music/")
		self.assertEqual(self.ids(), ["1", "2", "1", "3"])
		self.press(*self.BRAZIL)
		self.assertEqual(self.ids(), ["1", "2", "1", "3", "4"])
		self.assertEqual(self.box.shown()[:3], [
			("1", "/media/net/films/", "/volume1/films/"),
			("2", "/media/net/videos/", "C:\\Videos\\"),
			("1", "/hdd/movie/", "/volume1/video/"),
		])

	def test_the_highest_id_counts_not_the_last(self):
		self.box.put(
			b'<xml>\n  <server id="1">\n'
			b'    <mapping id="7" remotePathPart="/volume1/films/" localPathPart="/media/net/films/" />\n'
			b'    <mapping id="3" remotePathPart="/volume1/series/" localPathPart="/media/net/series/" />\n'
			b'  </server>\n</xml>\n')
		self.box.add("/volume1/music/", "/media/net/music/")
		self.press(*self.ALIEN)
		self.assertEqual(self.ids(), ["7", "3", "8", "9"])

	def test_the_ids_of_another_server_do_not_count(self):
		self.box.put(RELEASED_FILE)
		self.box.add("/volume9/films/", "/media/net/nine/", serverID="2")
		self.assertEqual(self.box.shown("2"), [("1", "/media/net/nine/", "/volume9/films/")])
		self.press(*self.ALIEN)
		self.assertEqual(self.ids(), ["1", "2", "3"])
		self.assertEqual(self.ids("2"), ["1"])

	def test_an_id_that_is_not_a_number_is_passed_over(self):
		"""A file edited by hand: the mapping stays as it is, and it does not
		stop the next one from being added."""
		self.box.put(
			b'<xml>\n  <server id="1">\n'
			b'    <mapping id="4" remotePathPart="/volume1/films/" localPathPart="/media/net/films/" />\n'
			b'    <mapping id="nas" remotePathPart="/volume1/series/" localPathPart="/media/net/series/" />\n'
			b'    <mapping remotePathPart="/volume1/docs/" localPathPart="/media/net/docs/" />\n'
			b'  </server>\n</xml>\n')
		self.box.add("/volume1/music/", "/media/net/music/")
		self.press(*self.ALIEN)
		self.assertEqual(self.ids(), ["4", "nas", "None", "5", "6"])


# what the string module has in Python 2 and in Python 3 alike
STRING_IN_BOTH = set([
	"ascii_letters", "ascii_lowercase", "ascii_uppercase", "digits", "hexdigits", "octdigits",
	"punctuation", "printable", "whitespace", "capwords", "Template", "Formatter",
])


class TestTheStringModule(unittest.TestCase):
	"""string.split, string.join, string.replace and the rest of the old
	functions of the string module went away with Python 2. Python 2.7 runs
	them without a word, so a suite that passes there says nothing: this
	reads the source instead."""

	def sources(self):
		for name in sorted(os.listdir(SRC)):
			if name.endswith(".py"):
				yield name, _parse(os.path.join(SRC, name))

	def lost(self, tree):
		imported = False
		for node in ast.walk(tree):
			if isinstance(node, ast.Import) and any(alias.name == "string" and alias.asname is None for alias in node.names):
				imported = True
		if not imported:
			return []
		return sorted(set(
			"string.%s (line %d)" % (node.attr, node.lineno)
			for node in ast.walk(tree)
			if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
			and node.value.id == "string" and node.attr not in STRING_IN_BOTH))

	def test_no_file_uses_what_python_3_does_not_have(self):
		found = ["%s: %s" % (name, use) for name, tree in self.sources() for use in self.lost(tree)]
		self.assertEqual(found, [])

	def test_the_check_sees_the_old_call(self):
		old = "def helper(path):\n\timport string\n\treturn string.split(path, '/')\n"
		self.assertEqual(self.lost(ast.parse(old)), ["string.split (line 3)"])
		new = "def helper(path):\n\timport string\n\treturn path.split('/'), string.digits\n"
		self.assertEqual(self.lost(ast.parse(new)), [])
		# a variable that happens to be called string is not the module
		other = "def helper(string):\n\treturn string.find('x')\n"
		self.assertEqual(self.lost(ast.parse(other)), [])


if __name__ == "__main__":
	unittest.main()
