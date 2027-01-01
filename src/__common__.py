# -*- coding: utf-8 -*-
"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Some of the code is from other plugins:
all credits to the coders :-)

DreamPlex Plugin is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 2 of the License, or
(at your option) any later version.

DreamPlex Plugin is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
"""
#===============================================================================
# IMPORT
#===============================================================================
import sys
import os
import re
import binascii
import datetime
import shutil
import math
import time
import calendar
import uuid
import glob
import threading
from collections import deque
from six import PY2

from enigma import addFont, loadPNG, loadJPG, getDesktop
from skin import loadSkin
from Components.config import config
from Components.AVSwitch import AVSwitch

try:
	from twisted.internet import reactor
except ImportError:
	reactor = None

from .DPH_Singleton import Singleton

#===============================================================================
# import cProfile
#===============================================================================
try:
# Python 2.5
	import xml.etree.cElementTree as etree
	#printl2("running with cElementTree on Python 2.5+", __name__, "D")
except ImportError:
	try:
		# Python 2.5
		import xml.etree.ElementTree as etree
	#printl2("running with ElementTree on Python 2.5+", __name__, "D")
	except ImportError:
		#printl2("something went wrong during etree import" + str(e), self, "E")
		etree = None
		raise Exception

#===============================================================================
# CONSTANTS
#===============================================================================
version = "0.1.32"

# size literal baked into every image URL the backend hands out; the UI
# swaps it for the real skin dimensions before downloading (posters,
# backdrops, the player mini poster)
IMAGE_SIZE_PLACEHOLDER = "&maxWidth=999&maxHeight=999"
boxResoltion = None
skinAuthors = ""
skinResolution = "HD"
skinCompatibility = "v2"
skinDebugMode = False
skinHighlightedColor = "#e69405"
skinNormalColor = "#ffffff"
# Phase 5: per-server accent -> the highlight/selection colour (green Emby /
# lilac Jellyfin). Overrides the amber params highlight at each plugin open.
ACCENT_HIGHLIGHT = {"emby": "#52b54b", "jellyfin": "#aa5cc3"}
skinFolder = None
g_boxData = None
screens = []
liveTv = None
g_uuid = None
STARTING_MESSAGE = ">>>>>>>>>>"
CLOSING_MESSAGE = "<<<<<<<<<<"
#===============================================================================
#
#===============================================================================


def printl2(string, parent=None, dmode="U", obfuscate=False, steps=4):
	"""
	@param string:
	@param parent:
	@param dmode: default = "U" undefined
							"E" shows error
							"W" shows warning
							"I" shows important information to have better overview if something really happening or not
							"D" shows additional debug information for better debugging
							"S" shows started functions/classes etc.
							"C" shows closing functions/classes etc.
	@return: none
	"""

	debugMode = config.plugins.dreamfin.debugMode.value

	if debugMode:

		offset = string.find("X-Plex-Token")
		if not string.find("X-Plex-Token") == -1:
			steps = 8
			start = offset + 13
			end = start + steps
			new_string = string[0:start] + "********" + string[end:]
			string = new_string

		if obfuscate is True:
			string = string[:-steps]
			for i in range(steps):
				string += "*"

		if parent is None:
			out = str(string)
		else:
			classname = str(parent.__class__).rsplit(".", 1)
			if len(classname) == 2:
				classname = classname[1]
				classname = classname.rstrip("\'>")
				classname += "::"
				out = str(classname) + str(sys._getframe(1).f_code.co_name) + " -> " + str(string)
			else:
				out = str(parent) + " -> " + str(string)

		if dmode == "E":
			print("[DreamPlex] " + "E" + "  " + str(out))
			writeToLog(dmode, out)

		elif dmode == "W":
			print("[DreamPlex] " + "W" + "  " + str(out))
			writeToLog(dmode, out)

		elif dmode == "I":
			print("[DreamPlex] " + "I" + "  " + str(out))
			writeToLog(dmode, out)

		elif dmode == "D":
			print("[DreamPlex] " + "D" + "  " + str(out))
			writeToLog(dmode, out)

		elif dmode == "S":
			print("[DreamPlex] " + "S" + "  " + str(out) + STARTING_MESSAGE)
			writeToLog(dmode, out + STARTING_MESSAGE)

		elif dmode == "C":
			print("[DreamPlex] " + "C" + "  " + str(out) + CLOSING_MESSAGE)
			writeToLog(dmode, out + CLOSING_MESSAGE)

		elif dmode == "U":
			print("[DreamPlex] " + "U  specify me!!!!!" + "  " + str(out))
			writeToLog(dmode, out)

		elif dmode == "X":
			print("[DreamPlex] " + "D" + "  " + str(out))
			writeToLog(dmode, out)

		else:
			print("[DreamPlex] " + "OLD CHARACTER CHANGE ME !!!!!" + "  " + str(out))

#===============================================================================
#
#===============================================================================


def isScreenClosed(screen):
	"""
	True once enigma2 has closed a screen: Screen.doClose() takes its session
	away, destroys its elements and empties its __dict__ (the same in OpenATV
	6.4 to 8.0), so it is left with what its class defines and no more.
	"""
	return getattr(screen, "session", None) is None

#===============================================================================
#
#===============================================================================


def runInThread(work, onDone, screen=None):
	"""
	Run a blocking call (network I/O) in a worker thread and deliver the
	result back on the enigma2 main loop.

	DreamPlex talks to the PMS and to plex.tv synchronously. Done on the
	main thread that freezes the whole enigma2 GUI while a request is in
	flight - and a long enough freeze makes enigma2 die (the image's hang
	detector kills it), which is exactly what an unreachable plex.tv used
	to do. Keep the callers' logic untouched, just move the waiting off
	the main loop.

	@param work: callable executed in the worker thread
	@param onDone: callable(result, error) executed on the main loop
	@param screen: the screen that asks. EXIT works while the answer is on its
		way, and onDone is not called for a screen that was closed meanwhile
	"""
	printl2("", "__common__::runInThread", "S")

	def deliver(result, error):
		if screen is not None and isScreenClosed(screen):
			printl2("the screen was closed meanwhile, its answer is dropped (error: " + str(error) + ")", "__common__::runInThread", "D")
			return
		onDone(result, error)

	if reactor is None:
		# no reactor (offline tests): stay synchronous
		try:
			deliver(work(), None)
		except Exception as e:
			deliver(None, e)

		printl2("", "__common__::runInThread", "C")
		return

	def worker():
		try:
			result, error = work(), None
		except Exception as e:
			result, error = None, e

		# hop back onto the main loop before touching any GUI state
		reactor.callFromThread(deliver, result, error)

	thread = threading.Thread(target=worker)
	thread.daemon = True
	thread.start()

	printl2("", "__common__::runInThread", "C")

#===============================================================================
#
#===============================================================================


def fireAndForget(work):
	"""
	Run a blocking call in a worker thread and ignore its result. Used for
	reports we do not need an answer from (progress/scrobble, transcoder
	keep-alive) - they must never stall the GUI.
	"""
	def onDone(result, error):
		if error is not None:
			printl2("background request failed: " + str(error), "__common__::fireAndForget", "W")

	runInThread(work, onDone)

#===============================================================================
#
#===============================================================================


class SessionReports(object):
	"""The reports that tell the server how a playback is going - started,
	progress, stopped, tear the encode down - sent one at a time, in the
	order they were handed in.

	Each of them used to leave on a thread of its own (fireAndForget), and
	nothing kept two of them in order. Measured on a box, 2026-12-12: a
	progress report handed in 3 s before the stop reached the server 8 ms
	AFTER the stop report. The server took it for a playback starting again,
	kept a session nobody was watching and, when that one timed out a minute
	later, stored the resume point a minute too far in.

	One worker thread at a time empties the queue and ends when nothing is
	left, so none sits waiting between two playbacks - and the caller never
	waits: these are still requests whose answer nobody needs.

	A progress report carries the key of its playback. The newest one takes
	the place of an older one still waiting (a slow server is not owed a
	backlog), and close() of that playback throws the waiting one away and
	refuses any that comes later: after the stop there is no progress.

	The work handed in runs LATER, on the worker: whatever it says - which
	title, which playback - has to be read when it is handed in, not when it
	runs. By then the library may be busy with the next title.
	"""

	CLOSED_KEPT = 8  # playbacks whose late progress is still refused

	def __init__(self):
		self._lock = threading.Lock()
		self._queue = deque()
		self._working = False
		self._waiting = {}  # playback -> its progress entry still in the queue
		self._closed = deque(maxlen=self.CLOSED_KEPT)

	def send(self, work):
		"""Queue a report that has to go out, after all those before it."""
		with self._lock:
			self._queue.append([None, work])
			self._wake()

	def sendProgress(self, playback, work):
		"""Queue a progress report of that playback. False when it is not
		going to be sent, because the playback has been closed."""
		if playback is None:
			self.send(work)
			return True

		with self._lock:
			if playback in self._closed:
				return False

			waiting = self._waiting.get(playback)
			if waiting is not None:
				# same place in the queue, newer position
				waiting[1] = work
				return True

			entry = [playback, work]
			self._waiting[playback] = entry
			self._queue.append(entry)
			self._wake()

		return True

	def close(self, playback):
		"""That playback is over: forget its progress report still waiting,
		refuse the ones to come. The one being sent right now is not undone -
		it left first, and whatever is queued next goes out after it."""
		if playback is None:
			return

		with self._lock:
			if playback not in self._closed:
				self._closed.append(playback)

			waiting = self._waiting.pop(playback, None)
			if waiting is not None:
				self._queue = deque(entry for entry in self._queue if entry is not waiting)

	def _wake(self):
		# the lock is held
		if self._working:
			return

		self._working = True
		thread = threading.Thread(target=self._work)
		thread.daemon = True
		try:
			thread.start()
		except Exception as e:
			# no thread to be had: the queue keeps what it has, and the next
			# report handed in tries again
			self._working = False
			printl2("no worker for the session reports: " + str(e), "__common__::SessionReports", "W")

	def _work(self):
		while True:
			with self._lock:
				if not self._queue:
					self._working = False
					return

				playback, work = self._queue.popleft()
				if playback is not None:
					self._waiting.pop(playback, None)

			try:
				work()
			except Exception as e:
				printl2("session report failed: " + str(e), "__common__::SessionReports", "W")


sessionReports = SessionReports()

# what EmbyLibrary.streamRefusal() tells the player when there is no HTTP
# status to tell: the server took the request for the file and closed the
# connection without an answer
STREAM_CUT = "cut"

#===============================================================================
#
#===============================================================================


def getVersion():
	return str(version)

#===============================================================================
#
#===============================================================================


def getSkinAuthors():
	return skinAuthors

#===============================================================================
#
#===============================================================================


def getSkinHighlightedColor():
	return skinHighlightedColor

#===============================================================================
#
#===============================================================================


def getSkinNormalColor():
	return skinNormalColor

#===============================================================================
#
#===============================================================================


def getSkinCompatibility():
	return skinCompatibility

#===============================================================================
#
#===============================================================================


def getSkinDebugMode():
	return skinDebugMode

#===============================================================================
#
#===============================================================================


def getSkinResolution():
	return skinResolution

#===============================================================================
#
#===============================================================================


def revokeCacheFiles():
	printl2("", "__common__::revokeCacheFiles", "S")
	cachePath = config.plugins.dreamfin.cachefolderpath.value

	try:
		os.chdir(cachePath)
		files = glob.glob('*.cache')
		for filename in files:
			os.unlink(filename)

		printl2("", "__common__::revokeCacheFiles", "C")

	except Exception as ex:
		printl2("Exception(" + str(type(ex)) + "): " + str(ex), "__common__::revokeCacheFiles", "E")

		printl2("", "__common__::revokeCacheFiles", "C")

#===============================================================================
#
#===============================================================================


def writeToLog(dmode, out):
	"""
	singleton handler for the log file

	@param dmode: E, W, S, H, A, C, I
	@param out: message string
	@return: none
	"""
	if config.plugins.dreamfin.writeDebugFile.value:
		try:
			instance = Singleton()
			if instance.getLogFileInstance() == "":
				openLogFile()
				gLogFile = instance.getLogFileInstance()
				gLogFile.truncate()
			else:
				gLogFile = instance.getLogFileInstance()

			now = datetime.datetime.now()
			gLogFile.write("%02d:%02d:%02d.%07d " % (now.hour, now.minute, now.second, now.microsecond) + " >>> " + str(
				dmode) + " <<<  " + str(out) + "\n")
			gLogFile.flush()

		except Exception as ex:
			config.plugins.dreamfin.writeDebugFile.value = False
			config.plugins.dreamfin.debugMode.save()

			printl2("Exception(" + str(type(ex)) + "): " + str(ex), "__common__::writeToLog", "E")

#===============================================================================
#
#===============================================================================


def openLogFile():
	"""
	singleton instance for logfile
	"""
	#printl2("", "openLogFile", "S")

	logDir = config.plugins.dreamfin.logfolderpath.value

	try:
		if os.path.exists(logDir + "dreamplex_former.log"):
			os.remove(logDir + "dreamplex_former.log")

		if os.path.exists(logDir + "dreamplex.log"):
			shutil.copy2(logDir + "dreamplex.log", logDir + "dreamplex_former.log")

		instance = Singleton()
		instance.getLogFileInstance(open(logDir + "dreamplex.log", "w"))

	except Exception as ex:
		printl2("Exception(" + str(type(ex)) + "): " + str(ex), "openLogFile", "E")

	#printl2("", "openLogFile", "C")

#===============================================================================
#
#===============================================================================


def testInetConnectivity(target="https://www.google.com"):
	"""
	test if we get an answer from the specified url

	@param target:
	@return: bool
	"""
	printl2("", "__common__::testInetConnectivity", "S")

	try:
		from urllib.request import build_opener
	except:
		from urllib2 import build_opener

	try:
		opener = build_opener()
		page = opener.open(target, timeout=2)
		if page is not None:
			printl2("success, returning TRUE", "__common__::testInetConnectivity", "D")
			printl2("", "__common__::testInetConnectivity", "C")
			return True
		else:
			printl2("failure, returning FALSE", "__common__::testInetConnectivity", "D")
			printl2("", "__common__::testInetConnectivity", "C")
			return False
	except:
		printl2("exception, returning FALSE", "__common__::testInetConnectivity", "D")
		printl2("", "__common__::testInetConnectivity", "C")
		return False

#===============================================================================
#
#===============================================================================


def testServerConnectivity(address):
	"""
	test if something accepts a connection at the server's own address

	The connection is opened the way EmbyLibrary opens its own (an
	HTTPConnection on "host:port"), so an address that works there works
	here - IPv6 ones included. Nothing is sent: accepting the connection is
	enough, whatever the server would answer to a request. 5 seconds, as for a
	server set up by IP; the main loop waits for it.

	@param address: e.g. jellyfin.example.com:443
	@return: bool
	"""
	printl2("", "__common__::testServerConnectivity", "S")

	import socket

	try:
		from http.client import HTTPConnection, HTTPException
	except ImportError:
		from httplib import HTTPConnection, HTTPException

	try:
		connection = HTTPConnection(address, timeout=5)
		connection.connect()
		connection.close()

		printl2("", "__common__::testServerConnectivity", "C")
		return True
	except (socket.error, HTTPException, ValueError, OverflowError) as e:
		# beyond the network's own errors: a name that cannot be one, a port
		# past 65535
		printl2("no connection to the server: %s" % e, "__common__::testServerConnectivity", "W")

		printl2("", "__common__::testServerConnectivity", "C")
		return False

#===============================================================================
#
#===============================================================================


def testPlexConnectivity(ip, port):
	"""
	test if the plex server is online on the specified port

	@param ip: e.g. 192.168.0.1
	@param port: e.g. 32400
	@return: bool
	"""
	printl2("", "__common__::testPlexConnectivity", "S")

	import socket

	sock = socket.socket()

	printl2("IP => " + str(ip), "__common__::testPlexConnectivity", "I")
	printl2("PORT => " + str(port), "__common__::testPlexConnectivity", "I")

	try:
		sock.settimeout(5)
		sock.connect((ip, port))
		sock.close()

		printl2("", "__common__::testPlexConnectivity", "C")
		return True
	except (socket.error, OverflowError) as e:
		# OverflowError: a port past 65535, which the settings let through up to
		# 0.1.28 and which is still loaded from there
		printl2("Strange error creating socket: %s" % e, "__common__::testPlexConnectivity", "E")
		sock.close()

		printl2("", "__common__::testPlexConnectivity", "C")
		return False


#===============================================================================
#
#===============================================================================
def registerPlexFonts():
	"""
	registers fonts for skins

	@param: none
	@return none
	"""
	printl2("", "__common__::registerPlexFonts", "S")

	printl2("adding fonts", "__common__::registerPlexFonts", "D")

	tree = Singleton().getSkinParamsInstance()

	for font in tree.findall('font'):
		path = str(font.get('path'))
		printl2("path: " + str(font.get('path')), "__common__::registerPlexFonts", "D")

		size = int(font.get('size'))
		printl2("size: " + str(font.get('size')), "__common__::registerPlexFonts", "D")

		name = str(font.get('name'))
		printl2("name: " + str(font.get('name')), "__common__::registerPlexFonts", "D")

		addFont(path, name, size, False)
		printl2("added => " + name, "__common__::registerPlexFonts", "D")

	printl2("", "__common__::registerPlexFonts", "C")

#===============================================================================
#
#===============================================================================


def getBoxResolution():
	printl2("", "__common__::getBoxResolution", "S")
	global boxResoltion

	if boxResoltion is None:
		screenwidth = getDesktop(0).size().width()
		printl2("screenwidth => " + str(screenwidth), "__common__::getBoxResolution", "D")

		if screenwidth and screenwidth == 1920:
			boxResoltion = "FHD"
		else:
			boxResoltion = "HD"

	printl2("boxResoltion => " + str(boxResoltion), "__common__::getBoxResolution", "D")

	printl2("", "__common__::getBoxResolution", "C")
	return boxResoltion

#===============================================================================
#
#===============================================================================


def boxSupportsHdr(root=""):
	"""True when HDR video would reach the screen as HDR: the box can output
	it, the user has not turned it off, and the TV takes it.

	A box without HDR shows an HDR transcode black: Emby never tone-maps HLG,
	and keeps its BT.2020/HLG signalling (measured on a Zgemma H8.2H,
	2026-10-05). The settings and the TV checks follow DreamPlex: a box that
	CAN do HDR is not necessarily DOING it. root is for the tests."""
	if not _boxCanOutputHdr(root):
		return False
	if _userTurnedHdrOff(root):
		return False
	return _tvTakesHdr(root) is not False


def _readProc(path, binary=False):
	try:
		with open(path, "rb" if binary else "r") as handle:
			return handle.read()
	except (IOError, OSError):
		return None


def _boxCanOutputHdr(root):
	"""What OpenATV 7.0 and 8.0 read to offer the HDR settings
	(Components/AVSwitch): Broadcom boxes have hlg_support_choices, Amlogic ones
	the amhdmitx config, HiSilicon ones hdmi_hdrtype (with its choices). And a
	box that offers no 2160p video mode does not count: the Zgemma H8.2H, a
	1080p chip (hi3716mv430), lists "dolby hdr10 hlg" in hdmi_hdrtype_choices
	all the same."""
	modes = _readProc(root + "/proc/stb/video/videomode_choices")
	if modes is not None and "2160p" not in modes:
		return False
	if os.path.exists(root + "/proc/stb/hdmi/hlg_support_choices"):
		return True
	if os.path.exists(root + "/sys/class/amhdmitx/amhdmitx0/config"):
		return True
	choices = _readProc(root + "/proc/stb/video/hdmi_hdrtype_choices")
	if choices is not None:
		return "hdr10" in choices.lower() or "hlg" in choices.lower()
	return os.path.exists(root + "/proc/stb/video/hdmi_hdrtype")


def _userTurnedHdrOff(root):
	"""The video settings the box obeys: HiSilicon's HDR type set to "none"
	(SDR in the menu), or Broadcom's HLG and HDR10 support both set to "no"."""
	hdrType = _readProc(root + "/proc/stb/video/hdmi_hdrtype")
	if hdrType is not None and hdrType.strip().lower() == "none":
		return True
	hlg = _readProc(root + "/proc/stb/hdmi/hlg_support")
	hdr10 = _readProc(root + "/proc/stb/hdmi/hdr10_support")
	return (hlg is not None and hdr10 is not None
			and hlg.strip().lower() == "no" and hdr10.strip().lower() == "no")


def _tvTakesHdr(root):
	"""Whether the TV's EDID announces HDR: True, False, or None when it cannot
	be told (no EDID, or a cut one). The paths are those eAVControl reads for
	OpenATV's own EDID page; Amlogic hands it over as hex text."""
	for path in ("/proc/stb/hdmi/raw_edid", "/sys/class/amhdmitx/amhdmitx0/rawedid"):
		raw = _readProc(root + path, binary=True)
		if raw:
			return edidTakesHdr(raw)
	return None


_HEX_TEXT = bytearray(b"0123456789abcdefABCDEF \t\r\n")  # ints on py2 and py3 alike


def edidTakesHdr(raw):
	"""True when an EDID announces HDR video - a CTA-861 HDR Static Metadata
	block with the PQ or HLG curve, or a Dolby Vision block -, False when it is
	complete and does not, None when it cannot be told."""
	edid = bytearray(raw)
	text = bytes(edid).strip()
	if text and all(c in _HEX_TEXT for c in bytearray(text)):
		try:
			edid = bytearray(binascii.unhexlify(b"".join(text.split())))
		except (TypeError, ValueError, binascii.Error):
			return None
	if len(edid) < 128 or edid[:8] != bytearray(b"\x00\xff\xff\xff\xff\xff\xff\x00"):
		return None
	extensions = edid[126]
	if len(edid) < 128 * (1 + extensions):
		return None  # cut short: the blocks that would say are missing
	for number in range(1, extensions + 1):
		block = edid[128 * number:128 * (number + 1)]
		if block[0] != 0x02:  # not a CTA-861 extension
			continue
		end = min(block[2], 127)  # the data blocks end where the timings start
		index = 4
		while index < end:
			tag, length = block[index] >> 5, block[index] & 0x1f
			payload = block[index + 1:index + 1 + length]
			if tag == 7 and len(payload) >= 2:  # extended tag
				if payload[0] == 6 and payload[1] & 0x0c:  # HDR static metadata: PQ or HLG
					return True
				if payload[0] == 1 and len(payload) >= 4 and payload[1:4] == bytearray(b"\x46\xd0\x00"):
					return True  # Dolby Vision vendor block (OUI 00-D0-46)
			index += 1 + length
	return False


def gstVideoSinkMissing(root=""):
	"""True when the box has GStreamer but not its video sink for receivers:
	dvbvideosink, from the package gstreamer1.0-plugin-dvbmediasink.

	Without the sink nothing shows the video the 4097 service plays. GStreamer
	then reports a missing plugin for the video's own format, and the player
	passed that on as "H.265 decoder not available", which sent everyone to
	look at the codec. Reported from the fleet: Zgemma H8.2H boxes with OpenATV
	8.0.1 images built in December 2026. The Zgemma HiSilicon images built
	after 31 October 2026 no longer ship the package, and with servicehisilicon
	set aside nothing else plays the 4097.

	A box without a GStreamer plugin directory tells nothing. root is for the
	tests."""
	looked = False
	for libdir in ("/usr/lib", "/usr/lib64"):
		plugins = root + libdir + "/gstreamer-1.0"
		if os.path.isdir(plugins):
			if os.path.exists(plugins + "/libgstdvbvideosink.so"):
				return False
			looked = True
	return looked


def isMissingVideoSinkError(message, root=""):
	"""True when a plugin error of the 4097 service is GStreamer's "missing
	plugin" report - servicemp3 words it "GStreamer plugin <what> not
	available!" - on a box with no video sink: the report names the codec, but
	what is missing is the sink."""
	return (message or "").startswith("GStreamer plugin ") and gstVideoSinkMissing(root)


def tsDemuxLosesItsPlace(root=""):
	"""True when the image's player loses its place in a .ts file it is handed
	as it is: after the first jump - a resume is one - the positions it gives
	are wrong, and winding or resuming no longer lands where it should.

	Seen on one receiver with OpenATV 7.6.0 and 8.0.1, not with 6.4 or 7.2
	(2026-12-31). What fits all of it is a patch oe-alliance-core gives its
	GStreamer since 1.28.3 (0009-tsdemux-cc-recovery-hls): it drops the clock
	of the file at every jump. 1.28.8-r1 mends it (0019-tsdemux-keep-the-pcr-
	observations-valid-over-a-seek). Through the server the same titles are
	fine: a playlist is not read that way.

	Only when GStreamer is what plays: not with servicehisilicon loaded, nor
	with serviceapp put in its place. serviceapp takes that place when its
	library is loaded and finds this file (serviceapp.cpp); the file alone
	says nothing - a box was seen with it and no serviceapp left to read it.
	root is for the tests."""
	loaded = _readProc(root + "/proc/self/maps", binary=True) or b""
	if b"servicehisilicon" in loaded:
		return False
	if b"serviceapp.so" in loaded and os.path.exists(root + "/etc/enigma2/serviceapp_replaceservicemp3"):
		return False
	for libdir in ("/var/lib", "/usr/lib"):
		control = _readProc(root + libdir + "/opkg/info/gstreamer1.0-plugins-bad-mpegtsdemux.control", binary=True)
		if control:
			version = re.search(r"^Version:\s*(\S+)", control.decode("utf-8", "replace"), re.M)
			return version is not None and _isTsDemuxThatLosesItsPlace(version.group(1))
	return False


def _isTsDemuxThatLosesItsPlace(version):
	"""The versions known to carry the first patch without the second. The 7.6
	images stay on 1.28.4 and had no fix up to r0.2: a later revision there may
	bring it, so it is not taken for a broken one. A version that does not read
	like these is not either: the file then plays as it always did."""
	match = re.match(r"(?:\d+:)?(\d+)\.(\d+)\.(\d+)-r(\d+)(?:\.(\d+))?$", version)
	if match is None:
		return False
	numbers = tuple(int(number or 0) for number in match.groups())
	release, revision = numbers[:3], numbers[3:]
	if release == (1, 28, 4):
		return revision <= (0, 2)
	if release == (1, 28, 8):
		return revision < (1, 0)
	return (1, 28, 3) <= release < (1, 28, 8)

#===============================================================================
#
#===============================================================================


def getEffectiveAccent():
	"""The server accent to theme by: config.plugins.dreamfin.lastAccent,
	defaulting to jellyfin (lilac) - the fresh-install look before any server
	has been entered."""
	accent = str(config.plugins.dreamfin.lastAccent.value)
	return accent if accent in ("emby", "jellyfin") else "jellyfin"


def getAccentHighlightColor():
	return ACCENT_HIGHLIGHT.get(getEffectiveAccent(), ACCENT_HIGHLIGHT["jellyfin"])

#===============================================================================
#
#===============================================================================


def loadSkinParams():
	printl2("", "__common__::loadSkinParams", "S")

	global skinAuthors
	global skinCompatibility
	global skinResolution
	global skinDebugMode
	global skinHighlightedColor
	global skinNormalColor

	tree = Singleton().getSkinParamsInstance()

	for skinParams in tree.findall('skinParams'):
		skinCompatibility = str(skinParams.get('compatibility'))
		skinAuthors = str(skinParams.get('skinner'))
		skinResolution = str(skinParams.get('resolution'))
		skinDebugMode = str(skinParams.get('debugMode'))
		skinHighlightedColor = str(skinParams.get('highlighted'))
		skinNormalColor = str(skinParams.get('normal'))

	# Phase 5: the server accent overrides the amber params highlight, so the
	# list selection (getSkinHighlightedColor consumers) turns green/lilac
	skinHighlightedColor = getAccentHighlightColor()

	printl2("", "__common__::loadSkinParams", "C")

#===============================================================================
#
#===============================================================================


def loadPlexSkin():
	"""
	loads the corresponding skin.xml file

	@param: none
	@return none
	"""
	printl2("", "__common__::loadPlexSkin", "S")

	accent = getEffectiveAccent()
	currentSkin = getSkinFolder() + "/skin_%s.xml" % accent
	# degraded fallback: if the per-accent variant is missing the amber base
	# still renders (the accent simply won't apply until the variant is built)
	if not os.path.isfile(currentSkin):
		currentSkin = getSkinFolder() + "/skin.xml"

	loadSkin(currentSkin)

	printl2("", "__common__::loadPlexSkin", "C")

#===============================================================================
#
#===============================================================================


def checkPlexEnvironment():
	"""
	checks needed file structure for plex

	@param: none
	@return none
	"""
	printl2("", "__common__::checkPlexEnvironment", "S")

	playerTempFolder = config.plugins.dreamfin.playerTempPath.value
	logFolder = config.plugins.dreamfin.logfolderpath.value
	mediaFolder = config.plugins.dreamfin.mediafolderpath.value
	configFolder = config.plugins.dreamfin.configfolderpath.value
	cacheFolder = config.plugins.dreamfin.cachefolderpath.value
	homeUsersFolder = config.plugins.dreamfin.configfolderpath.value

	checkDirectory(playerTempFolder)
	checkDirectory(logFolder)
	checkDirectory(mediaFolder)
	checkDirectory(configFolder)
	checkDirectory(cacheFolder)
	checkDirectory(homeUsersFolder)

	printl2("", "__common__::checkPlexEnvironment", "C")

#===============================================================================
#
#===============================================================================


def checkDirectory(directory):
	"""
	checks if dir exists. if not it is added

	@param directory: e.g. /media/hdd/
	@return: none
	"""
	printl2("", "__common__::checkDirectory", "S")
	printl2("checking ... " + directory, "__common__::checkDirectory", "D")

	try:
		if not os.path.exists(directory):
			os.makedirs(directory)
			printl2("directory not found ... added", "__common__::checkDirectory", "D")
		else:
			printl2("directory found ... nothing to do", "__common__::checkDirectory", "D")

	except Exception as ex:
		printl2("Exception(" + str(type(ex)) + "): " + str(ex), "__common__::checkDirectory", "E")

	printl2("", "__common__::checkDirectory", "C")

#===============================================================================
#
#===============================================================================


def getServerFromURL(url):  # CHECKED
	"""
	Simply split the URL up and get the server portion, sans port

	@param url: with or without protocol
	@return: the server URL
	"""
	printl2("", "__common__::getServerFromURL", "S")

	if url[0:4] == "http" or url[0:4] == "plex":

		printl2("", "__common__::getServerFromURL", "C")
		return url.split('/')[2]
	else:

		printl2("", "__common__::getServerFromURL", "C")
		return url.split('/')[0]

#===============================================================================
#
#===============================================================================


def getBoxInformation():
	"""
	@return: manu, model, arch, version
	"""
	printl2("", "__common__::getBoxtype", "S")

	if g_boxData is None:
		setBoxInformation()

	printl2("", "__common__::getBoxtype", "C")
	return g_boxData

#===============================================================================
#
#===============================================================================


def getUUID():
	printl2("", "__common__::getUUID", "S")
	global g_uuid

	if g_uuid is None:
		g_uuid = str(uuid.uuid4())

	printl2("", "__common__::getUUID", "C")
	return str(g_uuid)

#===============================================================================
#
#===============================================================================


def newPlaybackId():
	"""Fresh id for ONE playback, used as PlaySessionId.

	getUUID() identifies the box for as long as the plugin runs and is what
	goes out as DeviceId; this one has to change with every media started,
	because the server keys the playback session on it.
	"""
	return str(uuid.uuid4())

#===============================================================================
#
#===============================================================================


class PlaybackClock(object):
	"""Wall-clock estimate of the play position.

	enigma2 has no position to offer for a transcoded HLS stream -
	getPlayPosition() answers (-1, garbage) on every single tick - so
	somebody has to keep the time or the server can never be told where
	playback is. Seconds are counted while running and the caller syncs in
	the decoder position whenever that one IS valid, so plain files stay
	sample-accurate and HLS gets an honest estimate, off by at most the
	reporting interval.
	"""

	def __init__(self, timeSource=None):
		self._time = timeSource or time.time
		self._base = 0
		self._mark = None  # wall time the clock started running, None = paused

	def start(self, seconds=0):
		self._base = max(0, int(seconds))
		self._mark = self._time()

	def pause(self):
		if self._mark is not None:
			self._base = self.tell()
			self._mark = None

	def resume(self):
		if self._mark is None:
			self._mark = self._time()

	def syncTo(self, seconds):
		"""Adopt a known-good position, keeping the running state."""
		self._base = max(0, int(seconds))
		if self._mark is not None:
			self._mark = self._time()

	def add(self, seconds):
		"""Follow a relative jump (skip keys); clamped at zero."""
		self.syncTo(self.tell() + int(seconds))

	def tell(self):
		if self._mark is None:
			return int(self._base)

		return int(self._base + (self._time() - self._mark))

#===============================================================================
#
#===============================================================================


def setBoxInformation():
	printl2("", "__common__::_setBoxtype", "C")

	try:
		from Components.SystemInfo import BoxInfo
		manu = BoxInfo.getItem("displaybrand", "unknown")
		oe = BoxInfo.getItem("oe", "unknown")
		arch = BoxInfo.getItem("architecture", "unknown")
		model = BoxInfo.getItem("model", "unknown")
	except ImportError:
		from boxbranding import getMachineBuild
		model = getMachineBuild()
		arch = "unknown"
		oe = "unknown"
		manu = "unknown"

	global g_boxData
	g_boxData = (manu, model, arch, oe)

	printl2("", "__common__::_setBoxtype", "C")

#===========================================================================
#
#===========================================================================


def setSkinFolder(currentSkinFolder):
	printl2("", "__common__::setSkinFolder", "S")

	global skinFolder
	skinFolder = currentSkinFolder

	printl2("", "__common__::setSkinFolder", "C")

#===========================================================================
# there is no / at the end
#===========================================================================


def getSkinFolder():
	printl2("", "__common__::getSkinFolder", "S")

	printl2("", "__common__::getSkinFolder", "C")
	return skinFolder

#===============================================================================
#
#===============================================================================


def prettyFormatTime(msec):
	printl2("", "__common__::prettyFormatTime", "S")

	seconds = msec / 1000
	hours = seconds // (60 * 60)
	seconds %= (60 * 60)
	minutes = seconds // 60
	seconds %= 60
	hrstr = "hour"
	minstr = "min"
	secstr = "sec"

	if hours != 1:
		hrstr += "s"

	if minutes != 1:
		minstr += "s"

	if seconds != 1:
		secstr += "s"

	if hours > 0:
		printl2("", "__common__::prettyFormatTime", "C")
		return "%i %s %02i %s %02i %s" % (hours, hrstr, minutes, minstr, seconds, secstr)

	elif minutes > 0:
		printl2("", "__common__::prettyFormatTime", "C")
		return "%i %s %02i %s" % (minutes, minstr, seconds, secstr)

	else:
		printl2("", "__common__::prettyFormatTime", "C")
		return "%i %s" % (seconds, secstr)

#===============================================================================
#
#===============================================================================


def formatTime(msec):
	printl2("", "__common__::formatTime", "S")

	seconds = msec / 1000
	hours = seconds // (60 * 60)
	seconds %= (60 * 60)
	minutes = seconds // 60
	seconds %= 60

	if hours > 0:
		printl2("", "__common__::formatTime", "C")
		return "%i:%02i:%02i" % (hours, minutes, seconds)

	elif minutes > 0:
		printl2("", "__common__::formatTime", "C")
		return "%i:%02i" % (minutes, seconds)

	else:
		printl2("", "__common__::formatTime", "C")
		return "%i" % seconds

#===============================================================================
#
#===============================================================================


def getScale():
	printl2("", "__common__::getScale", "S")

	printl2("", "__common__::getScale", "C")
	return AVSwitch().getFramebufferScale()

#===========================================================================
#
#===========================================================================


def checkXmlFile(location):
	printl2("", "__common__::checkXmlFile", "S")

	if not os.path.isfile(location):

		try:
			printl2("xml file not found, generating ...", "__common__::checkXmlFile", "D")
			with open(location, "a") as writefile:
				writefile.write("<xml></xml>")
				printl2("writing xml file done", "__common__::checkXmlFile", "D")

		except IOError:
			printl2("io error writing xml", "__common__::checkXmlFile", "D")

		except Exception as e:
			printl2("unknow error writing xml: " + str(e), "__common__::checkXmlFile", "D")

	else:
		printl2("found xml file, nothing to do", "__common__::checkXmlFile", "D")

	printl2("", "__common__::checkXmlFile", "C")

#===========================================================================
#
#===========================================================================


def getXmlContent(location):
	printl2("", "__common__::getXmlContent", "S")

	checkXmlFile(location)

	xml = open(location).read()
	printl2("xml: " + str(xml), "__common__::getXmlContent", "D")

	tree = None

	try:
		tree = etree.fromstring(xml)
	except Exception as e:
		printl2("something weng wrong during xml parsing" + str(e), __name__, "E")

	printl2("", "__common__::getXmlContent", "C")
	return tree

#===========================================================================
#
#===========================================================================


def writeXmlContent(content, location):
	printl2("", "__common__::writeXmlContent", "S")

	indented = indentXml(content)
	xmlString = etree.tostring(indented)
	fobj = open(location, "wb")
	fobj.write(xmlString)
	fobj.close()
	printl2("xmlString: " + str(xmlString), "__common__::getXmlContent", "C")

	printl2("", "__common__::getXmlContent", "C")

#===========================================================================
#
#===========================================================================


def indentXml(elem, level=0, more_sibs=False):
	printl2("", "__common__::indentXml", "S")

	i = "\n"
	if level:
		i += (level - 1) * '  '
	num_kids = len(elem)
	if num_kids:
		if not elem.text or not elem.text.strip():
			elem.text = i + "  "
			if level:
				elem.text += '  '
		count = 0
		for kid in elem:
			indentXml(kid, level + 1, count < num_kids - 1)
			count += 1
		if not elem.tail or not elem.tail.strip():
			elem.tail = i
			if more_sibs:
				elem.tail += '  '
	else:
		if level and (not elem.tail or not elem.tail.strip()):
			elem.tail = i
			if more_sibs:
				elem.tail += '  '

	printl2("", "__common__::indentXml", "C")
	return elem

#===========================================================================
#
#===========================================================================


def durationToTime(duration):
	printl2("", "__common__::durationToTime", "S")

	# series/seasons/artists/albums carry no runtime, so duration is '' (or any
	# non-numeric value). int('') used to raise ValueError here and crash the
	# whole show view refresh - guard it and fall back to the '-' placeholder.
	try:
		ms = int(duration)
	except (ValueError, TypeError):
		printl2("", "__common__::durationToTime", "C")
		return " - "

	m, s = divmod(ms / 1000, 60)
	h, m = divmod(m, 60)

	printl2("", "__common__::durationToTime", "C")
	return "%d:%02d:%02d" % (h, m, s)

#===========================================================================
#
#===========================================================================

# no printl2 here: both helpers run once per list item (hot path), so logging
# them would flood the debug file and slow the whole list build down.


def parseServerDate(value):
	"""Emby/Jellyfin ISO-8601 UTC timestamp ('2026-07-18T04:45:31.0000000Z')
	-> epoch seconds, or None if missing / unparseable / the year-1
	'0001-01-01' sentinel some servers emit for an empty DateLastMediaAdded."""
	if not value or not isinstance(value, str):
		return None
	try:
		epoch = calendar.timegm(time.strptime(value[:19], "%Y-%m-%dT%H:%M:%S"))
	except (ValueError, TypeError):
		return None
	# library-add timestamps are always modern; <= 0 is the 0001 sentinel
	return epoch if epoch > 0 else None


def isRecentlyAdded(dateStrings, nowEpoch, days):
	"""True if the newest 'added to library' timestamp among dateStrings is
	within `days` of nowEpoch. `days` <= 0 (or non-numeric) disables it.

	Containers pass (DateLastMediaAdded, DateCreated) so a series/season lights
	up when it gains content on servers that expose the media-added date
	(Jellyfin); leaves pass just DateCreated. Release/premiere dates are NEVER
	passed - "new" means recently added, not recently aired."""
	try:
		days = int(days)
	except (ValueError, TypeError):
		return False
	if days <= 0:
		return False
	best = None
	for value in dateStrings:
		epoch = parseServerDate(value)
		if epoch is not None and (best is None or epoch > best):
			best = epoch
	if best is None:
		return False
	return best >= nowEpoch - days * 86400

#===========================================================================
#
#===========================================================================

# The fields that decide WHICH server we talk to and WHO we act as. A change in
# any of them invalidates a cached session; anything else (playback quality,
# codec, subtitle preferences...) leaves it perfectly valid.
SERVER_IDENTITY_FIELDS = ("connectionType", "ip", "dns", "port", "serverType",
						"username", "password", "accessToken")


def serverIdentityFingerprint(entry):
	"""Comparable snapshot of a server entry's connection/account fields.

	Used by the server config screen to tell "the user retyped the password"
	from "the user picked a different transcode codec". Missing attributes are
	rendered as "" so an older entry, saved before a field existed, compares
	equal to itself instead of looking like a change.
	"""
	values = []
	for name in SERVER_IDENTITY_FIELDS:
		item = getattr(entry, name, None)
		values.append("" if item is None else str(getattr(item, "value", "")))
	return tuple(values)

#===========================================================================
#
#===========================================================================


def convertSize(size):
	printl2("", "__common__::convertSize", "S")

	try:
		size = int(size)
	except (TypeError, ValueError):
		size = 0

	if size <= 0:
		printl2("", "__common__::convertSize", "C")
		return '0 B'

	# the exponent is computed on bytes, so the table must start at bytes -
	# otherwise every unit is shifted one step up (GB shown as TB)
	size_name = ("B", "KB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB")
	i = int(math.floor(math.log(size, 1024)))
	i = min(i, len(size_name) - 1)
	p = math.pow(1024, i)
	s = round(size / p, 2)

	printl2("", "__common__::convertSize", "C")
	return '%s %s' % (s, size_name[i])

#===========================================================================
#
#===========================================================================


def buildMediaChoiceName(items):
	"""Display label for one entry of the "Select media to play" dialog.

	items is one entry of the parts list from getMediaOptionsToPlay():
	(key, file, container, size, duration[, videoResolution, videoCodec, mediaIndex, videoRange])
	videoRange is "" for SDR, else the HDR kind ("HLG", "HDR10", ...).

	Always returns a native str: on Python 2 the enigma2 listbox renders a
	unicode label (any non-ascii file name) as "<not a string>".
	"""
	printl2("", "__common__::buildMediaChoiceName", "S")

	if items[1] is not None:
		name = items[1].split('/')[-1]
	else:
		size = convertSize(int(items[3]))
		duration = time.strftime('%H:%M:%S', time.gmtime(int(items[4])))
		# this is the case when there is no information of the real file name
		name = items[0] + " (" + items[2] + " / " + size + " / " + duration + ")"

	# prefix the VERSION properties (resolution/codec/size) so
	# multi-version items are distinguishable
	versionBits = []
	if len(items) > 5 and items[5]:
		versionBits.append("%s" % (items[5],))
	if len(items) > 6 and items[6]:
		versionBits.append("%s" % (items[6],))
	if len(items) > 8 and items[8]:
		versionBits.append("%s" % (items[8],))
	if versionBits:
		try:
			if items[3]:
				versionBits.append(convertSize(int(items[3])))
		except Exception:
			pass
		name = "[" + " / ".join(versionBits) + "]  " + name

	printl2("", "__common__::buildMediaChoiceName", "C")
	return encodeThat(name)

#===========================================================================
#
#===========================================================================


def getRatingValue(details):
	"""Return a 0-10 popularity score for an item.

	The Emby/Jellyfin backend maps the community score (CommunityRating)
	into entryData["rating"] already; "userRating" is an optional fallback
	(the user's own score) that stays empty until a later phase populates
	it. Reading through a small helper keeps the star widget from being
	left empty when only one of the keys carries a value.
	"""
	for key in ("rating", "userRating"):
		try:
			value = float(details.get(key, 0) or 0)
		except (ValueError, TypeError):
			value = 0.0
		if value:
			return value
	return 0.0

#===========================================================================
#
#===========================================================================


def isCompleteImage(data):
	"""True if data looks like a fully-downloaded JPEG/PNG (not truncated).

	A poster/artwork fetched WHILE a transcode saturates the link can arrive
	truncated; a half JPEG then decodes with a grey bottom. Checking the end
	marker lets callers reject a partial download instead of caching/showing
	a corrupt image.
	"""
	if not data or len(data) < 128:
		return False
	if data[:3] == b"\xff\xd8\xff":       # JPEG -> must end with EOI FF D9
		return data[-2:] == b"\xff\xd9"
	if data[:8] == b"\x89PNG\r\n\x1a\n":  # PNG -> must end with the IEND chunk
		return data[-8:] == b"IEND\xae\x42\x60\x82"
	return True  # unknown format: accept rather than reject

#===========================================================================
#
#===========================================================================


def loadPicture(filename):
	printl2("", "__common__::loadPicture", "S")
	ptr = None
	if filename is None:
		printl2("", "__common__::loadPicture", "C")
		return ptr

	if filename[-4:] == ".png":
		ptr = loadPNG(filename)
	elif filename[-4:] == ".jpg":
		ptr = loadJPG(filename)
		if not ptr:
			# kind of fallback if filetype is declared wrong
			ptr = loadPNG(filename)
	printl2("filename: " + str(filename), "__common__::loadPicture", "D")
	printl2("", "__common__::loadPicture", "C")
	return ptr

#===========================================================================
#
#===========================================================================

# Ephemeral (no-cache) artwork is keyed per item now, so a long scroll would
# otherwise pile up files in the tmpfs log dir. Keep a bounded LRU of what we
# wrote and drop the oldest; a persistent cache (usePicCache) is never routed
# here.
_ephemeralArt = deque()


def rememberEphemeralArt(path, cap=300):
	if not path or path in _ephemeralArt:
		return
	_ephemeralArt.append(path)
	while len(_ephemeralArt) > cap:
		old = _ephemeralArt.popleft()
		try:
			os.remove(old)
		except OSError:
			pass

#===========================================================================
#
#===========================================================================


def isValidSize(size):
	printl2("", "__common__::isValidSize", "S")
	valid = False
	result = size / 16
	if size % 16 == 0:
		valid = True

	printl2("", "__common__::isValidSize", "C")
	return valid, result

#===========================================================================
#
#===========================================================================


def saveLiveTv(currentService):
	printl2("", "__common__::saveLiveTv", "S")

	global liveTv

	liveTv = currentService

	printl2("", "__common__::saveLiveTv", "C")

#===========================================================================
#
#===========================================================================


def getLiveTv():
	printl2("", "__common__::restoreLiveTv", "S")

	printl2("liveTv: " + str(liveTv), "__common__::restoreLiveTv", "D")

	printl2("", "__common__::restoreLiveTv", "C")
	return liveTv

#===========================================================================
#
#===========================================================================


def addNewScreen(screen):
	printl2("", "__common__::addNewScreen", "S")

	screens.append(screen)

	printl2("", "__common__::addNewScreen", "C")

#===========================================================================
#
#===========================================================================


def closePlugin(session):
	printl2("", "__common__::closePlugin", "S")

	for screen in screens:
		try:
			screen.close()
		except Exception:
			# TODO check for memory usage if we are really free after close
			# this could take place if the screen was closed already manually
			pass
		finally:
			session.nav.playService(getLiveTv())

	printl2("", "__common__::closePlugin", "C")

#===========================================================================
#
#===========================================================================


def getUserAgentHeader(asDict=True):
	printl2("", "__common__::getUserAgentHeader", "S")

	if asDict:
		#Create the standard header structure and load with a User Agent to ensure we get back a response.
		header = {'User-Agent': 'Mozilla/5.0 (Windows; U; Windows NT 6.1; en-US;rv:1.9.2.3) Gecko/20100401 Firefox/3.6.3 ( .NET CLR 3.5.30729)', }
	else:
		header = []
		header.append('User-Agent: Mozilla/5.0 (Windows; U; Windows NT 6.1; en-US;rv:1.9.2.3) Gecko/20100401 Firefox/3.6.3 ( .NET CLR 3.5.30729)')

	printl2("", "__common__::getUserAgentHeader", "C")
	return header

#===========================================================================
#
#===========================================================================


def encodeThat(stringToEncode):
	#printl2("", "__common__::encodeThat", "S")
	if PY2:
		try:
			encodedString = stringToEncode.encode('utf-8', "ignore")
		except:
			encodedString = stringToEncode
	else:
		return stringToEncode

	#printl2("", "__common__::encodeThat", "C")
	return encodedString

#===========================================================================
#
#===========================================================================


def getMyIp():
	#printl2("", "__common__::getMyIp", "S")
	import socket

	try:
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		s.connect(('google.com', 0))
		myIp = s.getsockname()[0]

		#printl2("", "__common__::getMyIp", "S")
		return str(myIp)
	except Exception:
		#printl2("", "__common__::getMyIp", "S")
		return False

#===========================================================================
#
#===========================================================================


def timeToMillis(time):
	return (time['hours'] * 3600 + time['minutes'] * 60 + time['seconds']) * 1000 + time['milliseconds']

#===========================================================================
#
#===========================================================================


def millisToTime(t):
	millis = int(t)
	seconds = millis / 1000
	minutes = seconds / 60
	hours = minutes / 60
	seconds %= 60
	minutes %= 60
	millis %= 1000
	return {'hours': hours, 'minutes': minutes, 'seconds': seconds, 'milliseconds': millis}

