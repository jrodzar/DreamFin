# -*- coding: utf-8 -*-
"""Whether a server is reachable is asked of that server, and of nobody else.

Until 0.1.27 a server set up by name - the default - was "online" when
https://www.google.com answered: a request to a third party every time a
server was entered, a server at home out of reach whenever the internet was
down, and a server that was switched off called online.
"""
from __future__ import absolute_import

import ast
import glob
import os
import socket
import threading
import unittest

try:
	from tests import helpers
	from tests.embymock import MockEmby
except ImportError:  # direct invocation from the tests directory
	import helpers
	from embymock import MockEmby

helpers.setup_environment()

import src.__common__ as common

SRC = os.path.join(helpers.REPO_ROOT, "src")
MAIN_MENU = os.path.join(SRC, "DP_MainMenu.py")


def _closed_port(test):
	"""A port nobody listens on, kept until the test is over.

	It used to be taken and given back before the check, and nothing then
	keeps the system from handing it to somebody else while the check is
	still at it: Windows takes two seconds to turn a local connection down.
	A socket that is bound and does not listen turns callers down just the
	same, and as long as it is open the port is nobody else's."""
	sock = socket.socket()
	sock.bind(("127.0.0.1", 0))
	test.addCleanup(sock.close)
	return sock.getsockname()[1]


class _Listener(object):
	"""Accepts connections and answers nothing; keeps what it was sent."""

	def __init__(self, family=socket.AF_INET, host="127.0.0.1"):
		self.sock = socket.socket(family)
		self.sock.bind((host, 0))
		self.sock.listen(5)
		self.port = self.sock.getsockname()[1]
		self.received = []
		self.done = threading.Event()
		self.thread = threading.Thread(target=self._serve)
		self.thread.daemon = True
		self.thread.start()

	def _serve(self):
		try:
			conn = self.sock.accept()[0]
			conn.settimeout(5)
			self.received.append(conn.recv(1024))
			conn.close()
		except Exception:
			self.received.append(None)
		self.done.set()

	def close(self):
		self.sock.close()


class TestAskingTheServer(unittest.TestCase):

	def resolve(self, answer):
		"""Stand in for the resolver: answer(host, port) -> what it gives."""
		real = socket.getaddrinfo
		self.asked = []

		def getaddrinfo(host, port, *args, **kwargs):
			self.asked.append(host)
			return answer(real, host, port)

		socket.getaddrinfo = getaddrinfo
		self.addCleanup(setattr, socket, "getaddrinfo", real)

	def test_a_server_that_answers(self):
		mock = MockEmby().start()
		self.addCleanup(mock.stop)
		self.assertIs(common.testServerConnectivity("127.0.0.1:%d" % mock.port), True)

	def test_accepting_the_connection_is_enough_and_nothing_is_sent(self):
		listener = _Listener()
		self.addCleanup(listener.close)
		self.assertIs(common.testServerConnectivity("127.0.0.1:%d" % listener.port), True)
		self.assertTrue(listener.done.wait(10))
		self.assertEqual(listener.received, [b""])

	def test_nobody_listens(self):
		self.assertIs(common.testServerConnectivity("127.0.0.1:%d" % _closed_port(self)), False)

	def test_it_is_looked_up_by_the_name_in_the_settings_and_by_no_other(self):
		mock = MockEmby().start()
		self.addCleanup(mock.stop)
		self.resolve(lambda real, host, port: real("127.0.0.1", port, socket.AF_INET, socket.SOCK_STREAM))
		self.assertIs(common.testServerConnectivity("jellyfin.example:%d" % mock.port), True)
		self.assertEqual(self.asked, ["jellyfin.example"])

	def test_a_name_nobody_knows(self):
		def unknown(real, host, port):
			raise socket.gaierror(-2, "Name or service not known")
		self.resolve(unknown)
		self.assertIs(common.testServerConnectivity("jellyfin.example:443"), False)

	def test_a_second_address_is_tried_when_the_first_does_not_answer(self):
		mock = MockEmby().start()
		self.addCleanup(mock.stop)
		closed = _closed_port(self)
		self.resolve(lambda real, host, port: [
			(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", closed)),
			(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", mock.port))])
		self.assertIs(common.testServerConnectivity("jellyfin.example:443"), True)

	def test_an_ipv6_server(self):
		try:
			listener = _Listener(socket.AF_INET6, "::1")
		except (socket.error, AttributeError):
			self.skipTest("no IPv6 here")
		self.addCleanup(listener.close)
		self.assertIs(common.testServerConnectivity("[::1]:%d" % listener.port), True)

	def test_settings_that_cannot_be_an_address_are_an_offline_server_and_not_a_crash(self):
		# a label of 64 letters, an empty one, a port the settings allowed
		# (their limit was 65555 up to 0.1.28) and the network does not
		for address in ("%s.example:443" % ("a" * 64), "jellyfin..example:443", ":443", "127.0.0.1:65555", "a host:443"):
			self.resolve_nothing()
			self.assertIs(common.testServerConnectivity(address), False, address)

	def test_nor_is_a_port_only_the_connection_itself_turns_down(self):
		# whether the resolver or connect() refuses 65555 depends on the system
		self.resolve(lambda real, host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))])
		sock = socket.socket()
		self.assertRaises(OverflowError, sock.connect, ("127.0.0.1", 65555))
		sock.close()
		self.assertIs(common.testServerConnectivity("jellyfin.example:65555"), False)

	def resolve_nothing(self):
		"""No real lookup leaves this machine, and odd names still go
		through the encoding the real one puts them through."""
		def answer(real, host, port):
			if host == "127.0.0.1":
				return real(host, port, socket.AF_INET, socket.SOCK_STREAM)
			if not isinstance(host, bytes):
				host.encode("idna")
			raise socket.gaierror(-2, "Name or service not known")
		self.resolve(answer)

	def test_a_server_that_drops_everything_is_waited_for_as_long_as_one_set_up_by_ip(self):
		seen = []
		real = socket.create_connection

		def create_connection(address, timeout=None, *args, **kwargs):
			seen.append(timeout)
			raise socket.timeout("timed out")

		socket.create_connection = create_connection
		self.addCleanup(setattr, socket, "create_connection", real)
		self.assertIs(common.testServerConnectivity("jellyfin.example:443"), False)
		self.assertEqual(seen, [5])


class TestAskingAServerSetUpByIp(unittest.TestCase):

	def test_a_server_that_answers(self):
		mock = MockEmby().start()
		self.addCleanup(mock.stop)
		self.assertIs(common.testPlexConnectivity("127.0.0.1", mock.port), True)

	def test_nobody_listens(self):
		self.assertIs(common.testPlexConnectivity("127.0.0.1", _closed_port(self)), False)

	def test_a_port_that_does_not_exist_is_an_offline_server_and_not_a_crash(self):
		opened = []
		real = socket.socket

		class Socket(real):
			def __init__(self, *args, **kwargs):
				real.__init__(self, *args, **kwargs)
				self.closed = 0
				opened.append(self)

			def close(self):
				self.closed += 1
				real.close(self)

		socket.socket = Socket
		self.addCleanup(setattr, socket, "socket", real)
		for port in (65536, 65555):
			self.assertIs(common.testPlexConnectivity("127.0.0.1", port), False, port)
		self.assertEqual([sock.closed for sock in opened], [1, 1])


class TestThePortInTheSettings(unittest.TestCase):

	def test_the_highest_one_is_the_highest_there_is(self):
		"""The limit was 65555. OpenATV cuts what is typed down to the limit
		(an 8 typed over the first digit of 08096 makes 88096), so a slip of
		the remote left a port no connection can be opened to."""
		self.assertEqual(helpers.make_server_config().port.limits, (1, 65535))


class _Value(object):
	def __init__(self, value):
		self.value = value


class TestEnteringAServer(unittest.TestCase):
	"""The real checkServerState() of the main menu, on a stand-in for it."""

	def enter(self, connectionType, online, port=443, wol=False, realCheck=False):
		asked = []
		with open(MAIN_MENU, "rb") as handle:
			tree = ast.parse(handle.read())
		menu = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DPS_MainMenu"][0]
		method = [node for node in menu.body if isinstance(node, ast.FunctionDef) and node.name == "checkServerState"][0]
		module = ast.parse("")
		module.body = [method]

		def byName(address):
			asked.append(("name", address))
			return online

		def byIp(ip, port):
			asked.append(("ip", ip, port))
			return common.testPlexConnectivity(ip, port) if realCheck else online

		scope = {"printl": lambda *args, **kwargs: None, "testServerConnectivity": byName,
			"testPlexConnectivity": byIp, "DPS_ServerMenu": "DPS_ServerMenu"}
		exec(compile(module, MAIN_MENU, "exec"), scope)

		serverConfig = helpers.make_server_config(host="192.0.2.7", port=port)
		serverConfig.connectionType.value = connectionType
		serverConfig.wol.value = wol
		serverConfig.dns.value = "jellyfin.example"

		shown = []

		class Screen(object):
			checkServerState = scope["checkServerState"]
			g_serverConfig = serverConfig
			plexInstance = None

			class session(object):
				@staticmethod
				def open(screen, config):
					shown.append(screen)

			def showOfflineMessage(self):
				shown.append("offline")

			def showWakeMessage(self):
				shown.append("wake")

		screen = Screen()
		from src.DP_EmbyLibrary import EmbyLibrary
		screen.plexInstance = EmbyLibrary(None, serverConfig)
		screen.checkServerState()
		return asked, shown

	def test_a_server_set_up_by_name_is_asked_itself(self):
		self.assertEqual(self.enter("1", True), ([("name", "jellyfin.example:443")], ["DPS_ServerMenu"]))

	def test_and_when_it_is_off_the_dialog_says_so(self):
		self.assertEqual(self.enter("1", False), ([("name", "jellyfin.example:443")], ["offline"]))

	def test_one_set_up_by_ip_is_asked_as_before(self):
		self.assertEqual(self.enter("0", True), ([("ip", "192.0.2.7", 443)], ["DPS_ServerMenu"]))

	def test_a_port_saved_under_the_old_limit_gets_the_dialog(self):
		"""Only typing is cut down to the limit: a 65555 already in the
		settings is loaded as it is, and its error reached enigma2."""
		asked = [("ip", "192.0.2.7", 65555)]
		self.assertEqual(self.enter("0", None, port=65555, realCheck=True), (asked, ["offline"]))
		self.assertEqual(self.enter("0", None, port=65555, wol=True, realCheck=True), (asked, ["wake"]))


class TestAnAutomaticServerThatIsOff(unittest.TestCase):
	"""A server set to open by itself and switched off: until now it counted as
	online, so this dialog was hardly ever seen while the plugin opened."""

	def setUp(self):
		try:
			from tests import test_main_menu_autostart as menu
		except ImportError:
			import test_main_menu_autostart as menu
		self.online = False
		self.asked = 0
		self.dialogs = []
		test = self

		def reachable(address):
			test.asked += 1
			return test.online

		class _MessageBox(object):
			TYPE_YESNO = 0

		scope = dict(menu.NAMESPACE, testServerConnectivity=reachable, MessageBox=_MessageBox, DPS_ServerMenu="DPS_ServerMenu")
		real = menu._compile_methods(MAIN_MENU, menu._class_node(MAIN_MENU, "DPS_MainMenu"), scope)

		class _Cabin(menu._ServerConfig):
			wol, wol_mac, wol_delay, connectionType = _Value(False), _Value(""), _Value(60), _Value("1")

		class _Backend(object):
			g_address = "cabin.example:443"

			def __init__(self, session, serverConfig):
				pass

		# the automatic entry, with the real check, dialog and answer behind it
		backend, make = menu.NAMESPACE["EmbyLibrary"], menu._make_menu
		menu.NAMESPACE["EmbyLibrary"] = _Backend
		self.addCleanup(menu.NAMESPACE.__setitem__, "EmbyLibrary", backend)
		self.screen = make([_Cabin("Cabin", False)])
		for name in ("checkServerState", "showOfflineMessage", "startServerMenu"):
			setattr(type(self.screen), name, real[name])
		self.screen.session.openWithCallback = lambda callback, *args: self.dialogs.append(callback)
		self.screen.selectionOverride = ["Cabin", menu.MENU_SERVER, "serverEntry", self.screen["menu"].list[0][3]]
		self.screen.checkSelectionOverride()
		self.assertEqual((self.asked, len(self.dialogs), self.screen.session.opened), (1, 1, []))

	def test_no_leaves_the_menu_to_the_cursor(self):
		self.dialogs.pop()(False)
		self.screen.checkSelectionOverride()  # the menu is shown again
		self.assertEqual((self.asked, self.dialogs), (1, []), "it tried again by itself")
		self.screen["menu"].moveTo("System")
		self.screen.okbuttonClick()
		self.assertEqual([entry[0] for entry in self.screen["menu"].list], ["Settings", "Server"])
		self.assertEqual(self.asked, 1)

	def test_yes_asks_again_and_enters_once_it_is_up(self):
		self.dialogs.pop()(True)
		self.assertEqual((self.asked, len(self.dialogs), self.screen.session.opened), (2, 1, []))
		self.online = True
		self.dialogs.pop()(True)
		self.assertEqual((self.asked, self.dialogs, self.screen.session.opened), (3, [], ["DPS_ServerMenu"]))


class TestNobodyElseIsAsked(unittest.TestCase):

	# both name google.com, both inherited from DreamPlex, neither in use
	THIRD_PARTY = ("testInetConnectivity", "getMyIp")

	def test_what_talks_to_a_third_party_is_called_from_nowhere(self):
		files = glob.glob(os.path.join(SRC, "*.py"))
		self.assertGreater(len(files), 10)
		defined = set()
		for path in files:
			with open(path, "rb") as handle:
				tree = ast.parse(handle.read(), filename=path)
			for node in ast.walk(tree):
				if isinstance(node, ast.FunctionDef):
					defined.add(node.name)
				used = None
				if isinstance(node, ast.Name):
					used = node.id
				elif isinstance(node, ast.Attribute):
					used = node.attr
				elif isinstance(node, ast.alias):
					used = node.name
				self.assertNotIn(used, self.THIRD_PARTY, os.path.basename(path))
		self.assertTrue(set(self.THIRD_PARTY) <= defined, "renamed or gone: look for what took their place")

	def test_no_other_code_names_one(self):
		"""google.com is written in those two functions and nowhere else."""
		for path in glob.glob(os.path.join(SRC, "*.py")):
			with open(path, "rb") as handle:
				tree = ast.parse(handle.read(), filename=path)
			for node in ast.walk(tree):
				if isinstance(node, ast.FunctionDef) and node.name in self.THIRD_PARTY:
					node.body, node.args.defaults = [], []
			for node in ast.walk(tree):
				text = getattr(node, "s", None) if type(node).__name__ == "Str" else getattr(node, "value", None)
				if isinstance(text, (type(""), type(u""))) and "google" in text.lower():
					self.fail("%s:%d" % (os.path.basename(path), node.lineno))


if __name__ == "__main__":
	unittest.main()
