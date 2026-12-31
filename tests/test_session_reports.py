# -*- coding: utf-8 -*-
"""The reports of a playback reach the server in the order they were made, and
a pause is one of them.

Two faults of the player, both read in the server's own log on 2026-12-12:

  * each report - started, progress, stopped, tear the encode down - left on
    a thread of its own and nothing kept them in order. A progress report
    handed in 3 s before the stop reached the server 8 ms AFTER the stop
    report; the server took it for a playback starting again, kept a session
    nobody was watching and, when that one timed out a minute later, stored
    the resume point a minute too far in;
  * a pause was never reported. The progress ticker was simply stopped, so
    the server went on advancing the position by itself, dropped the session
    about a minute later and stored the resume point that far ahead.

What these tests pin: the queue (one report at a time, in order, the caller
never waits, no progress after the stop), that a report says what was true
when it was MADE - the library may be preparing the next title by the time it
leaves - and that the pause follows the seek state enigma2 settles on, which
is not always the pause key's doing.

DP_Player cannot be imported offline, so its handlers are compiled from the
source and run against stand-ins, as tests/test_dts_to_ac3.py does. The
library and the HTTP requests are the real ones, against the mock server.
"""
from __future__ import absolute_import

import ast
import os
import sys
import threading
import unittest

from tests import helpers
from tests.embymock import MockEmby

helpers.setup_environment()

from src.__common__ import SessionReports, PlaybackClock  # noqa: E402

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
PLAYER = os.path.join(SRC, "DP_Player.py")

MOVIE_ID = "104906"
OTHER_ID = "222847"
LENGTH = 6000  # seconds

STARTED = "/Sessions/Playing"
PROGRESS = "/Sessions/Playing/Progress"
STOPPED = "/Sessions/Playing/Stopped"
ENCODINGS = "/Videos/ActiveEncodings"

# the calls of the library that tell the server about a playback
REPORTS = ("reportPlaybackStart", "reportProgress", "reportStopped", "stopEncoding", "markWatched")

HANDLERS = (
	"handleProgress", "stopTranscoding", "leavePlayerConfirmed", "updateTimeline",
	"getPlaybackPosition", "pauseService", "unPauseService", "onSeekStateChanged",
	"forgetWinding", "stopWinding", "DoSeekAction", "whereWindingEnds",
	"playNextEntry", "playPreviousEntry", "doEofInternal", "nextPlaylistEntryAvailable", "__evEOF",
	"bufferEmpty", "bufferFull",
)

WAIT = 10    # seconds a test waits for something that has to happen
GRACE = 0.5  # seconds it gives something that must NOT happen


def wire_auth(mock):
	mock.add_json("/Users/AuthenticateByName", helpers.fixture_json("auth_ok_emby.json"), method="POST")
	mock.add_json("/System/Info/Public", helpers.fixture_json("system_info_public_emby.json"))


def drain(reports):
	"""Wait until the queue has sent everything handed in so far."""
	done = threading.Event()
	reports.send(done.set)
	if not done.wait(WAIT):
		raise AssertionError("the queue never sent what it was given")


class Held(object):
	"""A report that stays on its way to the server until the test lets it
	arrive - the slow request of the measurement."""

	def __init__(self, work):
		self.work = work
		self.leaving = threading.Event()
		self.arrive = threading.Event()
		self.gaveUp = False

	def __call__(self, *args, **kwargs):
		self.leaving.set()
		if not self.arrive.wait(WAIT):
			self.gaveUp = True
		return self.work(*args, **kwargs)


#===============================================================================
# THE QUEUE
#===============================================================================

class TestTheQueue(unittest.TestCase):

	def setUp(self):
		self.reports = SessionReports()
		self.sent = []

	def report(self, name):
		return lambda: self.sent.append(name)

	def held(self, name):
		held = Held(self.report(name))
		self.addCleanup(held.arrive.set)
		return held

	def test_reports_leave_in_the_order_they_were_handed_in(self):
		for name in ("started", "progress", "stopped", "torn down"):
			self.reports.send(self.report(name))
		drain(self.reports)

		self.assertEqual(self.sent, ["started", "progress", "stopped", "torn down"])

	def test_the_caller_never_waits_for_a_report(self):
		slow = self.held("slow")
		self.reports.send(slow)  # a synchronous send would sit here

		self.assertTrue(slow.leaving.wait(WAIT), "the report was never sent")
		self.assertEqual(self.sent, [], "send() only came back once the report had arrived")
		slow.arrive.set()
		drain(self.reports)
		self.assertFalse(slow.gaveUp)
		self.assertEqual(self.sent, ["slow"])

	def test_nothing_overtakes_a_report_that_is_on_its_way(self):
		progress = self.held("progress")
		stopLeft = threading.Event()

		def stopped():
			stopLeft.set()
			self.sent.append("stopped")

		self.reports.sendProgress("playback-A", progress)
		self.assertTrue(progress.leaving.wait(WAIT))
		self.reports.close("playback-A")
		self.reports.send(stopped)
		self.reports.send(self.report("torn down"))

		self.assertFalse(stopLeft.wait(GRACE), "the stop report left while a progress report was still on its way")
		progress.arrive.set()
		drain(self.reports)
		self.assertEqual(self.sent, ["progress", "stopped", "torn down"])

	def test_a_progress_report_still_waiting_is_dropped_when_its_playback_closes(self):
		started = self.held("started")
		self.reports.send(started)
		self.assertTrue(started.leaving.wait(WAIT))
		self.assertTrue(self.reports.sendProgress("playback-A", self.report("progress")))

		self.reports.close("playback-A")
		self.reports.send(self.report("stopped"))
		started.arrive.set()
		drain(self.reports)

		self.assertEqual(self.sent, ["started", "stopped"])

	def test_no_progress_report_is_taken_once_the_playback_is_closed(self):
		self.reports.close("playback-A")

		self.assertFalse(self.reports.sendProgress("playback-A", self.report("late progress")))
		drain(self.reports)
		self.assertEqual(self.sent, [])

	def test_closing_one_playback_leaves_the_next_one_alone(self):
		started = self.held("started")
		self.reports.send(started)
		self.assertTrue(started.leaving.wait(WAIT))
		self.reports.sendProgress("playback-A", self.report("progress of A"))
		self.reports.sendProgress("playback-B", self.report("progress of B"))

		self.reports.close("playback-A")
		started.arrive.set()
		drain(self.reports)

		self.assertEqual(self.sent, ["started", "progress of B"])
		self.assertTrue(self.reports.sendProgress("playback-B", self.report("more of B")))
		drain(self.reports)
		self.assertEqual(self.sent, ["started", "progress of B", "more of B"])

	def test_a_slow_server_gets_the_newest_progress_not_a_backlog(self):
		started = self.held("started")
		self.reports.send(started)
		self.assertTrue(started.leaving.wait(WAIT))

		for second in (5, 10, 15):
			self.assertTrue(self.reports.sendProgress("playback-A", self.report("progress at %d" % second)))
		started.arrive.set()
		drain(self.reports)

		self.assertEqual(self.sent, ["started", "progress at 15"])

	def test_a_report_that_fails_does_not_hold_up_the_ones_behind_it(self):
		def dead_server():
			raise IOError("connection refused")

		self.reports.send(dead_server)
		self.reports.send(self.report("stopped"))
		drain(self.reports)

		self.assertEqual(self.sent, ["stopped"])

	def test_no_thread_is_left_waiting_between_two_playbacks(self):
		workers = []
		self.reports.send(lambda: workers.append(threading.current_thread()))
		drain(self.reports)
		workers[0].join(WAIT)
		self.assertFalse(workers[0].is_alive(), "the worker went on living with nothing to send")
		self.assertIsNot(workers[0], threading.current_thread())

		# ... and the next playback still gets its reports out
		self.reports.send(self.report("started"))
		drain(self.reports)
		self.assertEqual(self.sent, ["started"])


#===============================================================================
# THE LIBRARY
#===============================================================================

class ServerCase(unittest.TestCase):
	"""The real library against the mock server."""

	def setUp(self):
		self.mock = MockEmby().start()
		self.addCleanup(self.mock.stop)
		wire_auth(self.mock)
		for path in (STARTED, PROGRESS, STOPPED):
			self.mock.add_json(path, {}, method="POST")
		self.mock.add_json(ENCODINGS, {}, method="DELETE")
		self.lib = helpers.make_emby_instance(self.mock)
		self.assertTrue(self.lib.authenticate())
		self.watchedPath = "/Users/%s/PlayedItems/%s" % (self.lib.g_userId, MOVIE_ID)
		self.mock.add_json(self.watchedPath, {}, method="POST")
		self.mock.reset_requests()

	def said(self):
		"""What the server was told about playbacks, in the order it heard it."""
		heard = []
		for request in self.mock.requests:
			path, body = request["path"], request.get("body") or {}
			if path == ENCODINGS:
				heard.append(("torn down", request["query"].get("PlaySessionId")[0]))
			elif path == self.watchedPath:
				heard.append(("watched",))
			elif path == STOPPED:
				heard.append(("stopped", body["PlaySessionId"], body["PositionTicks"] // 10000000))
			elif path == PROGRESS:
				heard.append(("progress", body["PlaySessionId"], body["PositionTicks"] // 10000000,
						"paused" if body["IsPaused"] else "playing"))
			elif path == STARTED:
				heard.append(("started", body["PlaySessionId"], body["PlayMethod"]))
		return heard

	def the_library_moves_on_to_the_next_title(self):
		self.lib.g_playSessionId = "playback-B"
		self.lib.g_currentMediaSourceId = "source-B"
		self.lib.g_transcode = "false"
		self.lib.g_audioOnlyTranscode = False


class TestAReportNamesItsPlayback(ServerCase):

	def test_the_start_report_says_what_it_was_told_not_what_the_library_holds_by_now(self):
		self.the_library_moves_on_to_the_next_title()

		self.assertTrue(self.lib.reportPlaybackStart(MOVIE_ID, 0, False, "source-A", "playback-A", True))

		body = self.mock.requests_for(STARTED)[-1]["body"]
		self.assertEqual(body["PlaySessionId"], "playback-A")
		self.assertEqual(body["MediaSourceId"], "source-A")
		self.assertEqual(body["PlayMethod"], "Transcode")

	def test_a_direct_playback_is_not_called_a_transcode_because_the_next_title_is_one(self):
		self.lib.g_transcode = "true"

		self.lib.reportPlaybackStart(MOVIE_ID, 0, False, "source-A", "playback-A", False)

		self.assertEqual(self.mock.requests_for(STARTED)[-1]["body"]["PlayMethod"], "DirectStream")

	def test_unnamed_the_reports_are_about_the_title_the_library_holds(self):
		self.the_library_moves_on_to_the_next_title()

		self.lib.reportPlaybackStart(MOVIE_ID)
		self.lib.reportProgress(MOVIE_ID, 5000)
		self.lib.reportStopped(MOVIE_ID, 5000)
		self.lib.stopEncoding()

		self.assertEqual(self.said(), [
			("started", "playback-B", "DirectStream"),
			("progress", "playback-B", 5, "playing"),
			("stopped", "playback-B", 5),
			("torn down", "playback-B"),
		])
		for path in (STARTED, PROGRESS, STOPPED):
			self.assertEqual(self.mock.requests_for(path)[-1]["body"]["MediaSourceId"], "source-B")


#===============================================================================
# THE PLAYER
#===============================================================================

def _compile_player(namespace):
	"""HANDLERS of DP_Player as plain functions compiled against namespace,
	and the class attributes the real class sets to a literal."""
	with open(PLAYER, "rb") as handle:
		tree = ast.parse(handle.read(), filename=PLAYER)
	classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DP_Player"]
	if not classes:
		raise AssertionError("class DP_Player not found in DP_Player.py")
	# the tick the handlers start the ticker with: the module's own
	for node in tree.body:
		if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", None) == "TIMELINE_TICK_MS":
			namespace["TIMELINE_TICK_MS"] = ast.literal_eval(node.value)
	found, attributes = {}, {}
	for node in classes[0].body:
		if isinstance(node, ast.FunctionDef) and node.name in HANDLERS:
			if sys.version_info >= (3, 8):
				module = ast.Module(body=[node], type_ignores=[])
			else:
				module = ast.Module(body=[node])
			exec(compile(module, PLAYER, "exec"), namespace)
			found[node.name] = namespace[node.name]
		elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
			try:
				attributes[node.targets[0].id] = ast.literal_eval(node.value)
			except ValueError:
				pass
	missing = [name for name in HANDLERS if name not in found]
	if missing:
		raise AssertionError("DP_Player has no %s" % ", ".join(missing))
	return found, attributes


class _InfoBarSeek(object):
	"""What InfoBarSeek does with a pause, as far as the player can tell
	(read in InfoBarGenerics of OpenATV 6.4, 7.6 and 8.0): every way in and
	out of a pause ends in setSeekState(), a service that cannot pause stays
	playing, and the listeners are told the state it settled on."""

	SEEK_STATE_PLAY = (0, 0, 0, ">")
	SEEK_STATE_PAUSE = (1, 0, 0, "||")
	canPause = True

	def __init__(self):
		self.seekstate = self.SEEK_STATE_PLAY
		self.lastseekstate = self.SEEK_STATE_PLAY
		self.onPlayStateChanged = []

	def setSeekState(self, state):
		if not self.canPause:
			state = self.SEEK_STATE_PLAY
		self.seekstate = state
		for listener in self.onPlayStateChanged:
			listener(self.seekstate)
		return True

	def pauseService(self):
		self.lastseekstate = self.seekstate
		self.setSeekState(self.SEEK_STATE_PAUSE)

	def resumeAsBeforeThePause(self):
		"""The pause key with "resume as before the pause" picked in the
		image's seek settings: it does not go through unPauseService()."""
		self.setSeekState(self.lastseekstate)
		self.lastseekstate = self.SEEK_STATE_PLAY

	def hide(self):
		pass


class _Timer(object):

	def __init__(self):
		self.started = []
		self.stopped = 0

	def start(self, ms, singleShot=False):
		self.started.append((ms, singleShot))

	def stop(self):
		self.stopped += 1


class _Anything(object):
	"""A widget, the navigation, the settings: whatever is asked of it."""

	value = False

	def __getattr__(self, name):
		return _Anything()

	def __call__(self, *args, **kwargs):
		return None


class _Wall(object):
	"""The wall clock, moved by the test."""

	def __init__(self):
		self.now = 1000.0

	def __call__(self):
		return self.now


class Outbox(object):
	"""Stands in for the queue: keeps what the player hands in, in order, and
	sends none of it until the test says so - as a busy worker would."""

	def __init__(self):
		self.handed = []  # ("close", playback) | ("send", work) | ("progress", playback, work)

	def send(self, work):
		self.handed.append(("send", work))

	def sendProgress(self, playback, work):
		self.handed.append(("progress", playback, work))
		return True

	def close(self, playback):
		self.handed.append(("close", playback))

	def kinds(self):
		return [entry[0] for entry in self.handed]

	def deliver(self):
		handed, self.handed = self.handed, []
		for entry in handed:
			if entry[0] != "close":
				entry[-1]()


class PlayerCase(ServerCase):
	"""The player's own handlers, wired to the real library: a transcoded
	title, 600 s in, on playback-A."""

	SEEK = _InfoBarSeek

	def setUp(self):
		ServerCase.setUp(self)
		self.reports = self.the_queue()
		self.wall = _Wall()
		namespace = {
			"sessionReports": self.reports,
			"printl": lambda *args, **kwargs: None,
			"config": _Anything(),
		}
		handlers, attributes = _compile_player(namespace)
		self.namespace = namespace
		members = dict(attributes)
		members.update(handlers)
		members.update({
			"getPlayPosition": lambda player: (-1, 0),  # an HLS stream: the decoder has no position
			"getMediaDuration": lambda player: LENGTH,
			"__getitem__": lambda player, name: _Anything(),
			"close": lambda player, *args: None,
		})
		player = type("DP_Player", (self.SEEK,), members)()
		namespace["DP_Player"] = type(player)
		player.onPlayStateChanged.append(player.onSeekStateChanged)  # as __init__ does, see TestTheWiring
		player.session = _Anything()
		player.plexInstance = self.lib
		player.id = MOVIE_ID
		player.transcodingSession = "playback-A"
		player.mediaSourceId = "source-A"
		player.playbackType = "1"
		player.multiUserServer = True
		player.calculateEndingTime = False
		player.resumeStamp = None
		player.timelineWatcher = _Timer()
		player.playbackClock = PlaybackClock(timeSource=self.wall)
		player.playbackClock.start(600)
		self.player = player

	def the_queue(self):
		return Outbox()

	def later(self, seconds):
		self.wall.now += seconds

	def player_tick(self):
		"""The interval the player's own code starts its ticker with."""
		return self.namespace["TIMELINE_TICK_MS"]

	def the_player_moves_on_to_the_next_title(self):
		self.the_library_moves_on_to_the_next_title()
		self.player.id = OTHER_ID
		self.player.transcodingSession = "playback-B"
		self.player.mediaSourceId = "source-B"


class TestLeavingAPlayback(PlayerCase):

	def test_the_playback_is_closed_first_then_the_stop_then_the_tear_down(self):
		self.player.leavePlayerConfirmed(True)

		self.assertEqual(self.reports.handed[0], ("close", "playback-A"))
		self.assertEqual(self.reports.kinds(), ["close", "send", "send"])
		self.reports.deliver()
		self.assertEqual(self.said(), [("stopped", "playback-A", 600), ("torn down", "playback-A")])

	def test_what_the_reports_say_is_read_when_they_are_made(self):
		self.player.leavePlayerConfirmed(True)
		self.the_player_moves_on_to_the_next_title()
		self.reports.deliver()

		self.assertEqual(self.said(), [("stopped", "playback-A", 600), ("torn down", "playback-A")])
		body = self.mock.requests_for(STOPPED)[-1]["body"]
		self.assertEqual(body["ItemId"], MOVIE_ID)
		self.assertEqual(body["MediaSourceId"], "source-A")

	def test_a_progress_report_is_about_the_playback_it_was_made_in(self):
		self.player.updateTimeline()
		self.assertEqual(self.reports.handed[0][:2], ("progress", "playback-A"))
		self.the_player_moves_on_to_the_next_title()
		self.reports.deliver()

		self.assertEqual(self.said(), [("progress", "playback-A", 600, "playing")])
		body = self.mock.requests_for(PROGRESS)[-1]["body"]
		self.assertEqual(body["ItemId"], MOVIE_ID)
		self.assertEqual(body["MediaSourceId"], "source-A")

	def test_leaving_before_there_is_a_position_still_closes_the_playback(self):
		self.player.playbackClock.start(0)

		self.player.leavePlayerConfirmed(True)

		self.assertEqual(self.reports.handed[0], ("close", "playback-A"))
		self.reports.deliver()
		self.assertEqual(self.said(), [("torn down", "playback-A")], "there is no position to store a resume point at")

	def test_near_the_end_the_title_is_marked_watched_after_the_stop_report(self):
		self.player.playbackClock.start(5900)

		self.player.leavePlayerConfirmed(True)
		self.reports.deliver()

		self.assertEqual(self.said(), [("stopped", "playback-A", 5900), ("watched",), ("torn down", "playback-A")])


class TestTheRaceMeasuredOnTheBox(PlayerCase):
	"""The same handlers on the real queue, with a progress report that is
	slow to reach the server."""

	def the_queue(self):
		return SessionReports()

	def a_slow_progress_report(self):
		slow = Held(self.lib.reportProgress)
		self.lib.reportProgress = slow
		self.addCleanup(slow.arrive.set)
		return slow

	def test_a_progress_report_on_its_way_reaches_the_server_before_the_stop(self):
		slow = self.a_slow_progress_report()
		stopLeft = threading.Event()
		reportStopped = self.lib.reportStopped

		def watched_stop(*args, **kwargs):
			stopLeft.set()
			return reportStopped(*args, **kwargs)

		self.lib.reportStopped = watched_stop

		self.later(54)
		self.player.updateTimeline()  # the tick at 654 s
		self.assertTrue(slow.leaving.wait(WAIT))
		self.later(3)
		self.player.leavePlayerConfirmed(True)  # STOP at 657 s

		self.assertFalse(stopLeft.wait(GRACE), "the stop report left while the progress report was still on its way")
		slow.arrive.set()
		drain(self.reports)
		self.assertEqual(self.said(), [
			("progress", "playback-A", 654, "playing"),
			("stopped", "playback-A", 657),
			("torn down", "playback-A"),
		])

	def test_a_progress_report_waiting_behind_it_never_leaves(self):
		slow = self.a_slow_progress_report()
		self.player.updateTimeline()
		self.assertTrue(slow.leaving.wait(WAIT))
		self.later(5)
		self.player.updateTimeline()  # waits behind the slow one

		self.later(1)
		self.player.leavePlayerConfirmed(True)
		slow.arrive.set()
		drain(self.reports)

		self.assertEqual(self.said(), [
			("progress", "playback-A", 600, "playing"),
			("stopped", "playback-A", 606),
			("torn down", "playback-A"),
		])

	def test_a_tick_that_fires_after_leaving_is_not_reported(self):
		self.player.leavePlayerConfirmed(True)
		self.later(5)
		self.player.updateTimeline()
		drain(self.reports)

		self.assertEqual(self.said(), [("stopped", "playback-A", 600), ("torn down", "playback-A")])


class TestAPause(PlayerCase):

	def heard(self):
		self.reports.deliver()
		return self.said()

	def test_a_pause_is_reported_at_once_and_goes_on_being_reported(self):
		self.player.pauseService()

		self.assertEqual(self.heard(), [("progress", "playback-A", 600, "paused")])
		self.assertEqual(self.player.timelineWatcher.stopped, 0, "the ticker was stopped: the server drops a silent session")

		# two minutes into the pause: still there, still at the same second
		self.later(120)
		self.player.updateTimeline()
		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 600, "paused"))

	def test_a_pause_says_where_the_decoder_was(self):
		"""The clock hears from the decoder once per report, every five
		seconds. After winding it was still where the last one left it."""
		self.player.getPlayPosition = lambda: (0, 660 * 90000)

		def silent_once_paused(state):
			self.player.getPlayPosition = lambda: (0, 0)  # as the box answers in a pause

		self.player.onPlayStateChanged.insert(0, silent_once_paused)
		self.player.pauseService()

		self.assertEqual(self.heard(), [("progress", "playback-A", 660, "paused")])

	def test_the_end_of_a_pause_is_reported_at_once(self):
		self.player.pauseService()
		self.later(120)

		self.player.unPauseService()

		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 600, "playing"))
		self.later(30)
		self.player.updateTimeline()
		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 630, "playing"))

	def test_a_pause_ended_without_unPauseService_restarts_the_clock_and_says_so(self):
		self.player.pauseService()
		self.later(120)

		self.player.resumeAsBeforeThePause()

		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 600, "playing"))
		self.later(30)
		self.player.updateTimeline()
		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 630, "playing"))

	def test_a_pause_the_box_turns_down_is_not_reported(self):
		self.player.canPause = False

		self.player.pauseService()

		self.assertEqual(self.heard(), [])
		self.later(30)
		self.player.updateTimeline()
		self.assertEqual(self.heard(), [("progress", "playback-A", 630, "playing")])

	def test_a_seek_state_that_changes_nothing_sends_nothing(self):
		self.player.setSeekState(self.player.SEEK_STATE_PLAY)  # every service start does this
		self.player.onSeekStateChanged((0, 8, 0, ">> 8x"))     # winding by jumps

		self.assertEqual(self.reports.handed, [])
		self.assertEqual(self.player.timelineWatcher.started, [], "winding by jumps would keep pushing the next tick away")
		self.later(30)
		self.assertEqual(self.player.getPlaybackPosition(), 630)

	def test_a_ticker_the_buffer_stopped_is_set_going_again_by_a_pause(self):
		# bufferEmpty() stops the ticker and only a buffer filled to the brim
		# starts it again - which never comes on an HLS stream. The other way
		# back has always been a pause, in or out
		tick = (self.player_tick(), False)
		self.player.bufferEmpty()
		self.assertEqual(self.player.timelineWatcher.stopped, 1)

		self.player.pauseService()

		self.assertEqual(self.player.timelineWatcher.started, [tick], "a paused playback nobody reports is dropped by the server")

		self.player.bufferEmpty()
		self.player.unPauseService()

		self.assertEqual(self.player.timelineWatcher.started, [tick, tick])

	def test_a_pause_ended_without_unPauseService_sets_the_ticker_going_too(self):
		tick = (self.player_tick(), False)
		self.player.pauseService()
		self.player.bufferEmpty()

		self.player.resumeAsBeforeThePause()

		self.assertEqual(self.player.timelineWatcher.started, [tick, tick])

	def test_the_report_of_a_pause_leaves_before_the_ticker_is_set_going(self):
		# the tick after a pause comes a whole interval after its report, not
		# on top of it
		order = []
		handIn = self.reports.sendProgress
		self.reports.sendProgress = lambda playback, work: order.append("report") or handIn(playback, work)
		self.player.timelineWatcher.start = lambda ms, singleShot=False: order.append("ticker")

		self.player.pauseService()

		self.assertEqual(order, ["report", "ticker"])

	def test_the_next_title_of_a_list_does_not_start_with_the_end_of_a_pause(self):
		# next/previous pressed while paused: the service of the new title
		# starts playing, and that must not go out as a progress report ahead
		# of the new title's own start report
		self.player.pauseService()
		self.player.handleProgress()  # as playNextEntry() does
		self.reports.deliver()
		self.the_player_moves_on_to_the_next_title()

		self.player.setSeekState(self.player.SEEK_STATE_PLAY)

		self.assertEqual(self.reports.handed, [])

	def test_what_counts_as_paused_is_what_the_reports_say(self):
		# winding by jumps hands over a made-up state; the pause is the one in
		# seekstate, which is what every progress report is filled in from
		self.player.pauseService()
		self.assertEqual(self.heard(), [("progress", "playback-A", 600, "paused")])

		self.player.onSeekStateChanged((0, 8, 0, ">> 8x"))

		self.assertEqual(self.reports.handed, [])
		self.later(30)
		self.assertEqual(self.player.getPlaybackPosition(), 600)


class TestADecoderThatAnswersZero(PlayerCase):
	"""A plain file over HTTP on the SF8008 (OpenATV 7.6.0, measured
	2026-12-12): the decoder knows the position while playing, and answers
	(0, 0) - valid, second zero - while paused and for the first moments
	after."""

	def setUp(self):
		PlayerCase.setUp(self)
		self.player.playbackType = "0"
		self.decoder = (0, 640 * 90000)
		type(self.player).getPlayPosition = lambda player: self.decoder

	def heard(self):
		self.reports.deliver()
		return self.said()

	def the_decoder_says(self, seconds):
		self.decoder = (0, seconds * 90000)

	def paused_three_seconds_after_the_tick_at_640(self):
		self.player.updateTimeline()
		self.later(3)
		self.the_decoder_says(0)
		self.player.pauseService()

	def test_a_decoder_that_knows_is_believed_and_the_clock_follows_it(self):
		self.player.updateTimeline()
		self.assertEqual(self.heard(), [("progress", "playback-A", 640, "playing")])

		self.decoder = (-1, 0)
		self.later(10)
		self.assertEqual(self.player.getPlaybackPosition(), 650)

	def test_a_pause_is_reported_where_playback_was(self):
		self.paused_three_seconds_after_the_tick_at_640()

		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 643, "paused"))
		self.later(60)
		self.player.updateTimeline()
		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 643, "paused"))

	def test_a_stop_while_paused_is_reported_and_keeps_the_position(self):
		self.paused_three_seconds_after_the_tick_at_640()
		self.later(60)

		self.player.leavePlayerConfirmed(True)

		self.assertEqual(self.heard()[-1], ("stopped", "playback-A", 643))

	def test_the_first_moments_after_a_pause_are_the_clock_s(self):
		self.paused_three_seconds_after_the_tick_at_640()
		self.later(60)

		self.player.unPauseService()

		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 643, "playing"))
		self.later(3)
		self.player.updateTimeline()
		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 646, "playing"))

		# the image picks playback up at the key frame before the pause, and
		# the decoder says so once it has a picture again
		self.the_decoder_says(632)
		self.later(5)
		self.player.updateTimeline()
		self.assertEqual(self.heard()[-1], ("progress", "playback-A", 632, "playing"))

	def test_a_resume_point_not_reached_yet_is_not_set_back_to_zero(self):
		# the clock starts at the resume point; the decoder is at second zero
		# until the resume seek has run
		self.player.playbackClock.start(3000)
		self.the_decoder_says(0)

		self.player.updateTimeline()

		self.assertEqual(self.heard(), [("progress", "playback-A", 3000, "playing")])

	def test_the_first_second_of_a_file_is_second_zero(self):
		self.player.playbackClock.start(0)
		self.the_decoder_says(0)

		self.assertEqual(self.player.getPlaybackPosition(), 0)


class TestTheWiring(unittest.TestCase):
	"""What the compiled handlers cannot show: __init__ and play() are not
	run by these tests, so the source is read instead."""

	@classmethod
	def setUpClass(cls):
		with open(PLAYER, "rb") as handle:
			tree = ast.parse(handle.read(), filename=PLAYER)
		cls.player = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DP_Player"][0]

	@staticmethod
	def _is_method_call(node, owner, names):
		return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in names \
				and (owner is None or (isinstance(node.func.value, ast.Name) and node.func.value.id == owner))

	def queued(self):
		"""The lambdas handed to the queue."""
		found = []
		for node in ast.walk(self.player):
			if self._is_method_call(node, "sessionReports", ("send", "sendProgress")):
				found.extend(arg for arg in node.args if isinstance(arg, ast.Lambda))
		return found

	def test_the_player_listens_to_the_seek_state_once_the_seek_bar_exists(self):
		init = [node for node in self.player.body if isinstance(node, ast.FunctionDef) and node.name == "__init__"][0]
		listens = [node.lineno for node in ast.walk(init)
				if self._is_method_call(node, None, ("append",))
				and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "onPlayStateChanged"
				and isinstance(node.args[0], ast.Attribute) and node.args[0].attr == "onSeekStateChanged"]
		mixins = [node.lineno for node in ast.walk(init) if self._is_method_call(node, "x", ("__init__",))]

		self.assertEqual(len(listens), 1, "__init__ must hook onSeekStateChanged into onPlayStateChanged, once")
		self.assertTrue(mixins, "the loop that initialises the InfoBar mixins is gone: check this test")
		self.assertGreater(listens[0], max(mixins), "InfoBarSeek.__init__ creates the list: hook in after it")

	def test_every_report_of_a_playback_goes_through_the_queue(self):
		everywhere = set(node.lineno for node in ast.walk(self.player) if self._is_method_call(node, None, REPORTS))
		inTheQueue = {}
		for work in self.queued():
			for node in ast.walk(work):
				if self._is_method_call(node, None, REPORTS):
					inTheQueue[node.lineno] = node.func.attr

		self.assertEqual(sorted(everywhere), sorted(inTheQueue), "a report is sent past the queue, so nothing keeps it in order")
		self.assertEqual(sorted(set(inTheQueue.values())), sorted(REPORTS))

	def test_a_queued_report_reads_nothing_from_the_player_when_it_runs(self):
		for work in self.queued():
			names = [node.id for node in ast.walk(work) if isinstance(node, ast.Name)]
			self.assertNotIn("self", names,
					"line %d: the report reads the player when it RUNS - by then it may be on the next title" % work.lineno)


if __name__ == "__main__":
	unittest.main()
