# -*- coding: utf-8 -*-
"""Where the stop report says a playback was left, around the resume question.

A title with a resume point asks "Do you want to resume?". On a Yes the player
seeks there a moment after the playback starts, and until it has, the stop
report says the resume point - the position the decoder gives before the seek
is the start of the file, and reporting that would wipe what the server kept.

On a No nothing ever seeks, and the resume point the title came with stayed in
the player for good: a title started over and stopped before that point was
reported as left AT it (seen in a server log, 2026-12-15: progress at 9, 14 and
19 s, then "stopped" at 327 s). The title went back to where the user had just
said they did not want to be.

What the stop report needs to know is whether THIS player started the title
from the beginning (play() says so in startedOver). A player put back over a
title that is still playing (the exit key set to leave it playing) never
asked and never started anything: for it the report is left as it was.

handleProgress is compiled out of DP_Player.py, which cannot be imported
offline, and run on a small stand-in for the player.
"""
from __future__ import absolute_import

import ast
import os
import sys
import unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
PLAYER = os.path.join(SRC, "DP_Player.py")


def _compile_handle_progress(namespace):
	"""-> (handleProgress as a plain function, the literal class attributes)"""
	with open(PLAYER, "rb") as handle:
		tree = ast.parse(handle.read(), filename=PLAYER)
	classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DP_Player"]
	if not classes:
		raise AssertionError("class DP_Player not found in DP_Player.py")
	scope = dict(namespace)
	attributes = {}
	for node in classes[0].body:
		if isinstance(node, ast.FunctionDef) and node.name == "handleProgress":
			if sys.version_info >= (3, 8):
				module = ast.Module(body=[node], type_ignores=[])
			else:
				module = ast.Module(body=[node])
			exec(compile(module, PLAYER, "exec"), scope)
		elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
			try:
				attributes[node.targets[0].id] = ast.literal_eval(node.value)
			except ValueError:
				pass
	if "handleProgress" not in scope:
		raise AssertionError("DP_Player has no handleProgress")
	return scope["handleProgress"], attributes


class _Reports(object):
	"""sessionReports: what is queued runs when the test says so."""

	def __init__(self):
		self.queued = []

	def close(self, playback):
		pass

	def send(self, report):
		self.queued.append(report)

	def run(self):
		for report in self.queued:
			report()


class _Library(object):

	def __init__(self):
		self.stopped = []
		self.watched = []

	def reportStopped(self, itemId, positionMs, sourceId, playback):
		self.stopped.append(positionMs)

	def markWatched(self, itemId):
		self.watched.append(itemId)


LENGTH = 6000  # seconds
PUT_BACK = "put back"
OLD_POINT = 327  # seconds: where the title was left the time before


class StopReportCase(unittest.TestCase):

	def player(self, position, answer, seeked=False, resumePoint=OLD_POINT):
		"""A player stopped with its position (seconds) at position.

		answer: what the resume question got - True, False, None when the
		title had no resume point and nothing was asked, or PUT_BACK for a
		player opened over a title that was still playing. seeked: the resume
		seek has run (it is what clears resumeStamp)."""
		self.reports = _Reports()
		self.logged = []
		test = self

		def _printl(text, parent=None, dmode="U", *args, **kwargs):
			test.logged.append(str(text))

		handleProgress, attributes = _compile_handle_progress({"sessionReports": self.reports, "printl": _printl})
		for name in ("resume", "startedOver"):
			self.assertIn(name, attributes, "DP_Player no longer has a class attribute %r" % name)
			self.assertIs(attributes[name], False)
		members = dict(attributes)
		members.update(handleProgress=handleProgress,
			getPlaybackPosition=lambda player: position, getMediaDuration=lambda player: LENGTH)
		player = type("_Player", (object,), members)()
		player.plexInstance = _Library()
		player.transcodingSession = "playback-1"
		player.id, player.mediaSourceId = "7", "source-7"
		player.timelineWatcher = None
		if answer is PUT_BACK:
			# resumePlayerData: setPlayerData sets the resume point, play() never runs
			player.resumeStamp = resumePoint
		else:
			# setPlayerData sets it whatever the answer; play(resume) records the answer
			player.resumeStamp = 0 if answer is None else (None if seeked else resumePoint)
			player.resume = bool(answer)
			player.startedOver = not bool(answer)
		return player

	def stopped_at(self, player, EOF=False):
		player.handleProgress(EOF=EOF)
		self.reports.run()
		self.assertEqual([line for line in self.logged if "no progress data" in line], [],
			"handleProgress blew up and swallowed it")
		self.assertEqual(len(player.plexInstance.stopped), 1, "expected one stop report")
		return player.plexInstance.stopped[0]


class TestAfterANoToResume(StopReportCase):

	def test_stopped_before_the_old_point_it_says_where_it_was(self):
		# what the server log showed as 327000
		self.assertEqual(self.stopped_at(self.player(position=19, answer=False)), 19000)

	def test_a_few_seconds_in(self):
		self.assertEqual(self.stopped_at(self.player(position=3, answer=False)), 3000)

	def test_one_second_short_of_the_old_point(self):
		self.assertEqual(self.stopped_at(self.player(position=OLD_POINT - 1, answer=False)), (OLD_POINT - 1) * 1000)

	def test_stopped_past_the_old_point(self):
		self.assertEqual(self.stopped_at(self.player(position=500, answer=False)), 500000)

	def test_watched_to_the_end_it_is_marked_watched(self):
		player = self.player(position=5900, answer=False)
		self.assertEqual(self.stopped_at(player), 5900000)
		self.assertEqual(player.plexInstance.watched, ["7"])

	def test_stopped_early_it_is_not_marked_watched(self):
		player = self.player(position=19, answer=False)
		self.stopped_at(player)
		self.assertEqual(player.plexInstance.watched, [])


class TestAfterAYesToResume(StopReportCase):
	"""The guard this is all about must go on doing its job."""

	def test_stopped_before_the_seek_ran_it_keeps_the_resume_point(self):
		# the decoder still gives the start of the file
		self.assertEqual(self.stopped_at(self.player(position=2, answer=True)), OLD_POINT * 1000)

	def test_stopped_after_the_seek_it_says_where_it_was(self):
		self.assertEqual(self.stopped_at(self.player(position=400, answer=True, seeked=True)), 400000)

	def test_stopped_past_the_point_with_the_seek_still_pending(self):
		# our own clock starts AT the resume point: it is already ahead of it
		self.assertEqual(self.stopped_at(self.player(position=OLD_POINT + 12, answer=True)), (OLD_POINT + 12) * 1000)

	def test_a_resume_point_given_as_a_fraction_of_a_second(self):
		# setPlayerData divides milliseconds by 1000: a float on Python 3
		player = self.player(position=2, answer=True, resumePoint=327.4)
		self.assertEqual(self.stopped_at(player), 327400)


class TestATitleWithNoResumePoint(StopReportCase):

	def test_it_says_where_it_was(self):
		self.assertEqual(self.stopped_at(self.player(position=46, answer=None)), 46000)


class TestAPlayerPutBackOverATitleStillPlaying(StopReportCase):
	"""It never asked and never started the title: nothing changes for it."""

	def test_before_the_point_the_title_came_with_it_says_that_point_as_it_did(self):
		self.assertEqual(self.stopped_at(self.player(position=19, answer=PUT_BACK)), OLD_POINT * 1000)

	def test_past_that_point_it_says_where_it_was(self):
		self.assertEqual(self.stopped_at(self.player(position=500, answer=PUT_BACK)), 500000)


class TestTheAnswerIsRecorded(unittest.TestCase):
	"""play() and handleResume() need enigma2: what they must say is checked
	in the text of the source."""

	def source(self):
		with open(PLAYER, "rb") as handle:
			return handle.read().decode("utf-8")

	def test_play_records_what_the_question_got(self):
		text = self.source()
		start = text.index("\n\tdef play(self, resume=False")
		body = text[start:text.index("\n\tdef ", start + 10)]
		self.assertIn("\n\t\tself.resume = resume\n\t\tself.startedOver = not resume\n", body)
		self.assertEqual(body.count("self.startedOver"), 1)

	def test_a_no_starts_the_playback_without_resume(self):
		text = self.source()
		start = text.index("\n\tdef handleResume(self, confirm):")
		body = text[start:text.index("\n\tdef ", start + 10)]
		self.assertIn("\t\tif confirm:\n\t\t\tself.play(resume=True)\n", body)
		self.assertIn("\t\telse:\n\t\t\tself.play()\n", body)

	def test_the_stop_report_asks_who_started_the_title(self):
		text = self.source()
		self.assertEqual(text.count("self.startedOver = "), 1, "only play() says who started the title")
		start = text.index("\n\tdef handleProgress(self, EOF=False):")
		body = text[start:text.index("\n\tdef ", start + 10)]
		self.assertEqual(body.count("if not self.startedOver and self.resumeStamp is not None:"), 1)
		self.assertNotIn("\t\t\tif self.resumeStamp is not None:\n", body)


if __name__ == "__main__":
	unittest.main()
