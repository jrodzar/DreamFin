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
import threading

from os import remove, rename
from time import sleep, localtime, time, strftime

from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.MinuteInput import MinuteInput
from Screens.ChoiceBox import ChoiceBox
from Screens.HelpMenu import HelpableScreen
from Tools.ISO639 import LanguageCodes

#noinspection PyUnresolvedReferences
from enigma import eServiceReference, eConsoleAppContainer, iPlayableService, eTimer, eServiceCenter, iServiceInformation, ePicLoad, eDVBVolumecontrol

from Tools import Notifications
from Tools.Directories import fileExists

from Components.VolumeControl import VolumeControl
from Components.AVSwitch import AVSwitch
from Components.config import config
from Components.Pixmap import Pixmap
from Components.Label import Label
from Components.ActionMap import ActionMap
from Components.Slider import Slider
from Components.Sources.StaticText import StaticText
from Components.Language import language
from Components.ServiceEventTracker import ServiceEventTracker, InfoBarBase

from Screens.AudioSelection import AudioSelection
from Screens.InfoBarGenerics import InfoBarShowHide, \
	InfoBarSeek, InfoBarAudioSelection, \
	InfoBarServiceNotifications, InfoBarSimpleEventView, \
	InfoBarExtensions, InfoBarNotifications, \
	InfoBarSubtitleSupport, InfoBarServiceErrorPopupSupport, InfoBarCueSheetSupport, InfoBarMoviePlayerSummary

from .DPH_Singleton import Singleton
#from .DP_Summary import DreamplexPlayerSummary
from .DPH_ScreenHelper import DPH_ScreenHelper

from .__common__ import printl2 as printl, buildMediaChoiceName, encodeThat, runInThread, sessionReports, IMAGE_SIZE_PLACEHOLDER, isCompleteImage, PlaybackClock, isMissingVideoSinkError, STREAM_CUT
from .__init__ import _  # _ is translation


# we need this to see the states for subtitles also in audioselction with yellow button
SUBTITLES_ENABLED = False
SUBTITLES_CONTENT = None

# how often the progress ticker reports to the server. It doubles as the
# transcode keepalive, so it must keep beating for the whole playback
TIMELINE_TICK_MS = 5000
# "Convert DTS audio to AC3": how long into the playback the server is asked
# whether it really copies the video, and how many times while it does not say
COPY_GUARD_MS = 6000
COPY_GUARD_TRIES = 3
# any stream handed to the image's player: how long into the playback the
# server is asked, the way the player asks, whether it serves it; how many
# times again while it gives no answer; and how many refusals in a row stop
# the playback - a single one could be a hiccup the player gets over
STREAM_GUARD_MS = 4000
STREAM_GUARD_TRIES = 3
STREAM_GUARD_REFUSALS = 2
# a subtitle handed to the image as a file of its own: how long into the
# playback it is looked for among the tracks, and how often and how many
# times again while the image has no track list yet
EXTERNAL_SUBTITLE_FIRST_MS = 5000
EXTERNAL_SUBTITLE_RETRY_MS = 3000
EXTERNAL_SUBTITLE_TRIES = 10


#===============================================================================
#
#===============================================================================


class InfobarAudioSelectionExtended(InfoBarAudioSelection):
	def __init__(self):
		InfoBarAudioSelection.__init__(self)

	#===========================================================================
	#
	#===========================================================================
	def audioSelection(self):
		printl("mh: audioSelection", self, "D")
		self.session.openWithCallback(self.audioSelectionClosed, myAudioSelection, infobar=self.session.infobar or self)

	#===========================================================================
	#
	#===========================================================================
	def audioSelectionClosed(self, result=None):
		# our own callback: the one this used to borrow,
		# InfoBarAudioSelection.audioSelected, is gone since OpenATV 7.6, and
		# AUDIO during playback crashed with AttributeError
		printl("result: " + str(result), self, "D")

#===============================================================================
#
#===============================================================================


class myAudioSelection(AudioSelection):
	def __init__(self, session, infobar=None):
		printl("mh: myAudioSelection.__init__: session=" + str(session) + ", infobar=" + str(infobar), self, "D")

		AudioSelection.__init__(self, session, infobar)
		self.skinName = ["AudioSelection"]

		# check if we are active and we have content
		if SUBTITLES_CONTENT and SUBTITLES_ENABLED:
			printl("mh: myAudioSelection.__init__ (2)", self, "D")

			# run to set subtitle active in screen
			self.enableSubtitle(SUBTITLES_CONTENT)

#===============================================================================
#
#===============================================================================


class DP_Player(Screen, InfoBarBase, InfoBarShowHide, InfoBarCueSheetSupport,
		InfoBarSeek, InfobarAudioSelectionExtended, HelpableScreen,
		InfoBarServiceNotifications, InfoBarSimpleEventView,
		InfoBarSubtitleSupport, InfoBarServiceErrorPopupSupport, InfoBarExtensions, InfoBarNotifications, DPH_ScreenHelper):

	ENIGMA_SERVICE_ID = None
	ENIGMA_SERVICETS_ID = 0x1		#1
	ENIGMA_SERVIDEM2_ID = 0x3		#3
	ENIGMA_SERVICEGS_ID = 0x1001  # 4097

	seek = None
	resume = False
	# this player started the title from the beginning: the resume question got
	# a "No", or there was nothing to resume (see handleProgress)
	startedOver = False
	resumeStamp = 0
	server = None
	id = None
	url = None
	transcodingSession = None
	mediaSourceId = None
	reportedPaused = False
	universalTranscoder = False
	transcoderHeartbeat = None
	videoData = None
	mediaData = None
	multiUser = False

	tagline = ""
	summary = ""
	year = ""
	studio = ""
	duration = ""
	contentRating = ""

	audioCodec = ""
	videoCodec = ""
	videoResolution = ""
	videoFrameRate = ""

	nTracks = False
	switchedLanguage = False
	timeshift_enabled = False
	isVisible = False
	playbackType = None
	timelineWatcher = None
	playbackClock = None
	whatPoster = None
	subtitleStreams = None
	subtitleLanguageCode = None
	subtitleWatcher = None
	seekwatcherThread = None
	missingVideoSinkNotified = False
	audioOnlyTranscode = False
	throughServer = False  # a .ts file the server hands over, all of it copied
	copyGuard = None
	# (title, resumed) of the title that playTheFileItself starts again
	resumeAnswered = None
	copyGuardTries = 0
	streamGuard = None
	streamGuardTries = 0
	streamGuardRefusals = 0
	streamRefused = False
	originalUrl = ""
	# the server has not said yet whether it serves this stream: until it does
	# the progress reports stay where the playback started (updateTimeline)
	streamUnproven = False

	# the image said "playing" when this title ended, see doEofInternal()
	endHandled = False
	startedAtMs = 0
	positionBeforeMs = 0
	externalSubtitle = False
	externalSubtitleTimer = None
	externalSubtitleTries = 0

	#mh
	mhSeekHack = 0

	#===========================================================================
	#
	#===========================================================================

	def __init__(self, session, listViewList, currentIndex, libraryName, autoPlayMode, resumeMode, playbackMode, forceResume=False, isExtraData=False, sessionData=None, subtitleData=None, startedByRemotePlayer=False):
		printl("", self, "S")
		Screen.__init__(self, session)

		if libraryName == "music":
			self.skinName = "DPS_MusicPlayer"
			self.calculateEndingTime = False
		else:
			self.skinName = "DPS_VideoPlayer"
			self.calculateEndingTime = True

		for x in HelpableScreen, InfoBarShowHide, InfoBarBase, InfoBarSeek, \
				InfobarAudioSelectionExtended, InfoBarSimpleEventView, \
				InfoBarServiceNotifications, InfoBarSubtitleSupport, \
				InfoBarServiceErrorPopupSupport, InfoBarExtensions, InfoBarNotifications:
			printl("x: " + str(x), self, "D")
			x.__init__(self)

		# InfoBarSeek tells us every seek state it settles on: that, and not
		# the pause key, is what the clock and the pause reports follow
		self.onPlayStateChanged.append(self.onSeekStateChanged)
		printl("currentIndex: " + str(currentIndex), self, "D")

		self.listViewList = listViewList
		self.currentIndex = currentIndex
		self.listCount = len(self.listViewList) - 1  # list starts counting with 0
		self.playerData = {}
		self.autoPlayMode = autoPlayMode
		self.resumeMode = resumeMode
		self.forceResume = forceResume  # we use this to able to resume out of android or ios
		self.playbackMode = playbackMode
		self.isExtraData = isExtraData
		self.sessionData = sessionData
		self.subtitleData = subtitleData
		self.startedByRemotePlayer = startedByRemotePlayer
		self.onChangedEntry = []

		printl("mh: subtitleData=" + str(subtitleData), self, "D")

		# we add this for vix images due to their long press button support
		self.LongButtonPressed = False

		self.libraryName = libraryName

		self.plexInstance = Singleton().getBackendInstance()

		self.initScreen(self.skinName)

		self.bufferslider = Slider(0, 100)
		self["bufferslider"] = self.bufferslider

		self.bufferSeconds = 0
		self.bufferPercent = 0
		self.bufferSecondsLeft = 0
		self.bitrate = 0
		self.endReached = False

		self["actions"] = ActionMap(["DPS_Player"],
		{
		#"ok": self.ok,
		"cancel": self.hide,
		"exitFunction": self.exitFunction,
		"keyTv": self.leavePlayer,
		"stop": self.leavePlayer,
		"seekManual": self.seekManual,
		"playNext": self.playNextEntry,
		"playPrevious": self.playPreviousEntry,
		}, -2)

		self["poster"] = Pixmap()
		self["shortDescription"] = Label()
		self["mediaTitle"] = StaticText()
		self["endingTime"] = Label()

		# init volume object
		self.volumeHandler = eDVBVolumecontrol.getInstance()
		# only images >= 05.08.2010, must use try/except
		try:
			self.volumeControlInstance = VolumeControl.instance
		except:
			pass

		# Poster
		self.EXpicloadPoster = ePicLoad()

		# it will stop up/down/movielist buttons opening standard movielist whilst playing movie in plex
		if "MovieListActions" in self:
			self["MovieListActions"].setEnabled(False)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap={
			iPlayableService.evUser + 10: self.__evAudioDecodeError,
			iPlayableService.evUser + 11: self.__evVideoDecodeError,
			iPlayableService.evUser + 12: self.__evPluginError,
			iPlayableService.evBuffering: self.__evUpdatedBufferInfo,
			iPlayableService.evEOF: self.__evEOF,
			iPlayableService.evUpdatedInfo: self.__evUpdatedInfo,
		})

		self.resume = False

		if not sessionData:
			if self.isExtraData:
				self.media_id = isExtraData[0]  # "125629"
				mediaFileUrl = isExtraData[1]  # "http://92.60.8.106:34400/services/iva/assets/853333/video.mp4?bitrate=1500"
				self.buildPlayerData(mediaFileUrl, isExtraData=True)
			else:
				# from here we go on
				self.onFirstExecBegin.append(self.playMedia)
		else:
			service1 = self.session.nav.getCurrentService()
			self.seek = service1 and service1.seek()
			self.setSeekState(self.SEEK_STATE_PLAY)

			self.onLayoutFinish.append(self.resumePlayerData)

	def __evUpdatedInfo(self):
		if self.resume and self.resumeStamp is not None and self.resumeStamp > 0.0:
			# evUpdatedInfo fires again and again while playing, and this used to
			# build a NEW eTimer on every one of them, dropping the previous one
			# without stopping it. enigma2 dispatches service events SYNCHRONOUSLY
			# from C++, so the timer being replaced can be the very one whose
			# callback is on the stack - releasing the last reference to a live
			# object mid-call. Build it once and reuse it: one watcher is all
			# this ever wanted. (Restarting a running eTimer is harmless.)
			if self.seekwatcherThread is None:
				self.seekwatcherThread = eTimer()
				self.seekwatcherThread.callback.append(self.seekWatcher)

			self.mhSeekHack = 0
			self.seekwatcherThread.start(900, False)
			return

	#==============================================================================
	#
	#==============================================================================
	def resumePlayerData(self):
		printl("", self, "S")

		self.playerData = self.sessionData[0]

		self.ptr = self.sessionData[1]

		self.renderPoster()

		self.setPlayerData()

		self.startTimelineWatcher()

		if self.timelineWatcher is not None:
			self.timelineWatcher.start(TIMELINE_TICK_MS, False)

		printl("", self, "C")

	#==============================================================================
	# is called automatically
	#==============================================================================

	def createSummary(self):
		printl("", self, "S")

		printl("", self, "C")
		# return DreamplexPlayerSummary
		return InfoBarMoviePlayerSummary

	#==============================================================================
	#
	#==============================================================================
	def getVolume(self):
		printl("", self, "S")

		currentVolume = self.volumeHandler.getVolume()

		printl("", self, "C")
		return currentVolume

	#==============================================================================
	#
	#==============================================================================
	def setVolume(self, volume):
		printl("", self, "S")

		# set new volume
		self.volumeHandler.setVolume(volume, volume)
		if self.volumeControlInstance is not None:
			self.volumeControlInstance.volumeDialog.setValue(volume)  # update progressbar value
			self.volumeControlInstance.volumeDialog.show()
			self.volumeControlInstance.hideVolTimer.start(3000, True)

		printl("", self, "C")

	#==============================================================================
	#
	#==============================================================================
	def playMedia(self):
		printl("", self, "S")

		selection = self.listViewList[self.currentIndex]
		printl("selection: " + str(selection), self, "D")

		if "parentRatingKey" in selection[1]:  # this is the case with shows
			self.show_id = selection[1]['parentRatingKey']
			self.isShow = True
		else:
			self.isShow = False

		self.media_id = selection[1]['ratingKey']
		self.selection = selection
		server = selection[1]['server']

		self.setPoster()

		# resolving the media options and building the player data are two
		# network round trips; hint that we are working until setPlayerData
		# replaces this with the real title
		try:
			self["mediaTitle"].setText(_("Loading..."))
		except Exception:
			pass

		# asking the server for the media options is a network round trip:
		# keep it off the enigma2 main loop so the GUI cannot freeze
		def work():
			backend = Singleton().getBackendInstance()
			# the backend orders the versions by how they will play (a re-encoded
			# HDR version goes after the SDR one), so it needs this playback's
			# mode now, not from the previous playback
			backend.setPlaybackType(str(self.playbackMode))
			return backend.getMediaOptionsToPlay(self.media_id, server, False, myType=selection[1]['tagType'])

		runInThread(work, self.onMediaOptionsReady, screen=self)

		printl("", self, "C")

	#===========================================================
	#
	#===========================================================
	def onMediaOptionsReady(self, mediaOptions, error):
		printl("", self, "S")

		if error is not None or not mediaOptions:
			printl("could not get media options: " + str(error), self, "E")
			self.session.open(MessageBox, (_("Error:") + "\n%s") % str(error), MessageBox.TYPE_INFO)

			printl("", self, "C")
			return

		self.count, self.options, self.server = mediaOptions

		self.selectMedia(self.count, self.options, self.server)

		printl("", self, "C")

	#===========================================================
	#
	#===========================================================
	def selectMedia(self, count, options, server):
		printl("", self, "S")

		#if we have two or more files for the same movie, then present a screen
		self.options = options
		self.server = server
		self.dvdplayback = False

		if not self.options:
			response = Singleton().getBackendInstance().getLastResponse()
			self.session.open(MessageBox, (_("Error:") + "\n%s") % response, MessageBox.TYPE_INFO)
		else:
			if count > 1:
				printl("we have more than one playable part ...", self, "I")
				indexCount = 0
				functionList = []

				for items in self.options:
					printl("item: " + str(items), self, "D")
					name = buildMediaChoiceName(items)

					printl("name " + str(name), self, "D")
					functionList.append((name, indexCount, ))
					indexCount += 1

				self.session.openWithCallback(self.setSelectedMedia, ChoiceBox, title=_("Select media to play"), list=functionList)

			else:
				# only one version: play it directly with an explicit choice,
				# so a None choice can only mean "dialog cancelled"
				self.setSelectedMedia((None, 0))

			printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setSelectedMedia(self, choice=None):
		printl("", self, "S")
		result = 0
		printl("choice: " + str(choice), self, "D")

		if choice is None:
			# the version dialog was cancelled (EXIT) -> go back, do not play
			printl("selection cancelled, leaving player", self, "I")
			self.close((False, ))
			printl("", self, "C")
			return

		result = int(choice[1])

		printl("result: " + str(result), self, "D")

		# remember which VERSION was picked so the transcoder serves it too
		selectedOption = self.options[result]
		if len(selectedOption) > 7 and selectedOption[7] is not None:
			Singleton().getBackendInstance().setSelectedVersion(selectedOption[7])

		Singleton().getBackendInstance().setPlaybackType(str(self.playbackMode))

		mediaFileUrl = Singleton().getBackendInstance().mediaType({'key': self.options[result][0], 'file': self.options[result][1]}, self.server)
		printl("We have selected media at " + mediaFileUrl, self, "I")

		self.buildPlayerData(mediaFileUrl)

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def buildPlayerData(self, mediaFileUrl, isExtraData=False):
		printl("", self, "S")

		# playLibraryMedia talks to the server (and starting a transcode
		# session can take seconds): off the main loop it goes
		def work():
			return Singleton().getBackendInstance().playLibraryMedia(self.media_id, mediaFileUrl, isExtraData=isExtraData)

		runInThread(work, self.onPlayerDataReady, screen=self)

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def onPlayerDataReady(self, playerData, error):
		printl("", self, "S")

		if error is not None or not playerData:
			printl("could not build player data: " + str(error), self, "E")
			self.session.open(MessageBox, (_("Error:") + "\n%s") % str(error), MessageBox.TYPE_INFO)

			printl("", self, "C")
			return

		self.playerData[self.currentIndex] = playerData

		# populate addional data
		self.setPlayerData()

		self.playSelectedMedia()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def playSelectedMedia(self):
		printl("", self, "S")

		if self.isExtraData:
			self.play()
		else:
			resumeStamp = self.playerData[self.currentIndex]['resumeStamp']
			printl("resumeStamp: " + str(resumeStamp), self, "I")

			if self.playerData[self.currentIndex]['fallback']:
				message = _("Sorry I didn't find the file on the provided locations")
				locations = _("Location:") + "\n " + self.playerData[self.currentIndex]['locations']
				suggestion = _("Please verify you direct local settings")
				fallback = _("I will now try to play the file via transcode.")

				self.session.openWithCallback(self.checkResume, MessageBox, _("Warning:") + "\n%s\n\n%s\n\n%s\n\n%s" % (message, locations, suggestion, fallback), MessageBox.TYPE_ERROR)
			else:
				self.checkResume(resumeStamp)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def checkResume(self, resumeStamp):
		printl("", self, "S")

		# a title that starts again from its file (playTheFileItself) was
		# asked already, or was not to be asked: not a second time
		answered, self.resumeAnswered = self.resumeAnswered, None

		if answered is not None and answered[0] == self.media_id:
			self.play(resume=answered[1] and resumeStamp > 0)

		elif resumeStamp > 0 and self.resumeMode:
			#mh - resume locks up too often so disable #
			self.session.openWithCallback(self.handleResume, MessageBox, _(" This file was partially played.\n\n Do you want to resume?"), MessageBox.TYPE_YESNO)

			#printl("mh: not resuming as it's fucked too often", self, "D")
			#resumeStamp = 0
			#self.play()

		elif self.forceResume:
			self.play(resume=True)

		else:
			self.play()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def handleResume(self, confirm):
		printl("", self, "S")

		if confirm:
			self.play(resume=True)

		else:
			self.play()

		printl("", self, "C")

	#==============================================================================
	#
	#==============================================================================
	def setPoster(self):
		"""
		set params for poster via ePicLoad object
		"""
		printl("", self, "S")

		self.EXscale = (AVSwitch().getFramebufferScale())

		self.EXpicloadPoster.setPara([self["poster"].instance.size().width(), self["poster"].instance.size().height(), self.EXscale[0], self.EXscale[1], 0, 1, "#002C2C39"])

		if self.whatPoster is None:
			self.buildPosterData()

		# buildPosterData drops the file when the download came back truncated;
		# without a complete poster, skip the decode so we never render a grey
		# half-image (the skin's poster background shows through instead)
		if not self.whatPoster or not fileExists(self.whatPoster):
			printl("no complete poster to render", self, "C")
			return

		self.EXpicloadPoster.startDecode(self.whatPoster, 0, 0, False)

		self.ptr = self.EXpicloadPoster.getData()

		self.renderPoster()

		printl("", self, "C")

	#==============================================================================
	#
	#==============================================================================
	def renderPoster(self):
		printl("", self, "S")

		try:
			self["poster"].instance.setPixmap(self.ptr)
		except:
			pass

		printl("", self, "C")
	#===========================================================================
	#
	#===========================================================================

	def setServiceReferenceData(self):
		printl("", self, "S")

		self.setEnigmaServiceId()

		self.sref = eServiceReference(self.ENIGMA_SERVICE_ID, 0, self.url)
		self.sref.setName(self.title)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setEnigmaServiceId(self):
		printl("", self, "S")

		# check for playable services
		printl("Checking for usable gstreamer service (builtin)... ", self, "I")

		# lets built the sref for the movieplayer out of the gathered information
		if self.url[:4] == "http":  # this means we are in streaming mode so we will use sref 4097
			self.ENIGMA_SERVICE_ID = self.ENIGMA_SERVICEGS_ID

		elif self.url[-3:] == ".ts" or self.url[-4:] == ".iso":  # seems like we have a real ts file ot a iso file so we will use sref 1
			self.ENIGMA_SERVICE_ID = self.ENIGMA_SERVICETS_ID

		elif self.url[-5:] == ".m2ts":
			self.ENIGMA_SERVICE_ID = self.ENIGMA_SERVIDEM2_ID

		else:  # if we have a real file but no ts but for eg mkv we will use sref 4097
			if self.isValidServiceId(self.ENIGMA_SERVICEGS_ID):
				printl("we are able to stream over 4097", self, "I")
				self.ENIGMA_SERVICE_ID = self.ENIGMA_SERVICEGS_ID
			else:
				raise Exception

		printl("self.ENIGMA_SERVICE_ID = " + str(self.ENIGMA_SERVICE_ID), self, "I")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def playNextEntry(self):
		printl("", self, "S")
		# first we write back the state of the current file to the plex server
		self.handleProgress()

		printl("currentIndex: " + str(self.currentIndex), self, "D")
		# increase position
		self.currentIndex += 1

		printl("nextIndex: " + str(self.currentIndex), self, "D")
		printl("self.listCount: " + str(self.listCount), self, "D")

		# check if we are at the end of the list we start all over
		if self.currentIndex > self.listCount:
			self.currentIndex = 0

		printl("finalIndex: " + str(self.currentIndex), self, "D")

		# the image drops a winding by itself only if the next title takes longer
		# to start than a tick of its timer: with a quick server it would start
		# without sound, or jumping
		self.forgetWinding()

		# stop current playback if exists
		self.session.nav.stopService()

		# play
		self.playMedia()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def playPreviousEntry(self):
		printl("", self, "S")
		# first we write back the state of the current file to the plex server
		self.handleProgress()

		self.currentIndex -= 1

		# check if we are at the begining of the list we start at the end
		if self.currentIndex < 0:
			self.currentIndex = self.listCount

		# the image drops a winding by itself only if the next title takes longer
		# to start than a tick of its timer: with a quick server it would start
		# without sound, or jumping
		self.forgetWinding()

		# stop current playback if exists
		self.session.nav.stopService()

		# play
		self.playMedia()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def play(self, resume=False):
		printl("", self, "S")

		self.session.nav.stopService()

		# populate self.sref with new data
		self.setServiceReferenceData()

		# start playback
		self.session.nav.playService(self.sref)

		service1 = self.session.nav.getCurrentService()
		self.seek = service1 and service1.seek()

		self.resume = resume
		self.startedOver = not resume
		#if resume == True and self.resumeStamp is not None and self.resumeStamp > 0.0:
		#	self.seekwatcherThread = eTimer()
		#	self.seekwatcherThread.callback.append(self.seekWatcher)
		#	self.seekwatcherThread_conn = self.seekwatcherThread.timeout.connect(self.seekWatcher)
		#	self.seekwatcherThread.start(990,False)

		self.startTimelineWatcher()

		# tell the server a playback session has started; the resume point is
		# then kept by the periodic progress reports and the stop report. Never
		# for extras/trailers, and never block the GUI waiting for the answer.
		# On a resume, report the resume position (self.resumeStamp is seconds,
		# still set here - the async seekWatcher only clears it once it seeks),
		# else the dashboard sits at 0 until the first 30s progress tick.
		if not self.isExtraData:
			startMs = int((self.resumeStamp or 0) * 1000) if self.resume else 0
			self.startedAtMs = startMs
			# the report is queued and leaves a moment later: all it says is
			# read HERE, while this title is still the one being started
			library, itemId, sourceId, playback = self.plexInstance, self.id, self.mediaSourceId, self.transcodingSession
			transcoding = self.playbackType == "1"
			sessionReports.send(lambda: library.reportPlaybackStart(itemId, startMs, False, sourceId, playback, transcoding))
			if self.audioOnlyTranscode or self.throughServer:
				self.startCopyGuard()
			self.startStreamGuard()

		self.startSubtitles()

		printl("mh: playbackType=" + str(self.playbackType), self, "D")

		if self.playbackType == "2":
			self["bufferslider"].setValue(100)

			if self.timelineWatcher is not None:
				# we start here too because it seems that direct local does not hit the buffer full function
				self.timelineWatcher.start(TIMELINE_TICK_MS, False)

			if self.subtitleWatcher is not None:
				self.subtitleWatcher.start(10000, False)

		else:
			self["bufferslider"].setValue(1)

		printl("", self, "C")

	#===========================================================================
	# what happens to the subtitles as a title starts
	#===========================================================================
	def startSubtitles(self):
		printl("", self, "S")

		#mh
		sesd = self.plexInstance.getSelectedEmbeddedSubtitleData()
		printl("mh: g_SelectedEmbeddedSubtitleData=" + str(sesd), self, "D")
		if sesd != None:
			self.subtitleData = sesd

		printl("mh: subtitleData=" + str(self.subtitleData), self, "D")

		self.stopExternalSubtitleCheck()
		if self.externalSubtitle:
			# the address carries the subtitle picked for this title as a
			# file: nothing is switched off here - some images switch it on
			# by themselves - and a little later it is looked for
			self.startExternalSubtitleCheck()

		elif self.subtitleData is not None:
			if self.subtitleData["id"] != -1:
				printl("mh: subtitleData.id=" + str(self.subtitleData["id"]), self, "D")
				printl("starting subtitleWatcher ...")
				self.startSubtitleWatcher()
			#mh
			else:
				self.disableSubtitleNow()
		#mh
		else:
			self.disableSubtitleNow()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def startSubtitleWatcher(self):
		printl("", self, "S")

		self.subtitleWatcher = eTimer()
		self.subtitleWatcher.callback.append(self.subtitleChecker)

		printl("", self, "C")

	#===========================================================================
	# parts from AudioSelction.py from fillList()
	#===========================================================================
	def subtitleChecker(self):
		printl("", self, "S")

		try:
			#printl("mh: stc 1", self, "S")
			subtitles = self.getCurrentServiceSubtitle()
			#printl("mh: stc 2", self, "S")
			subtitlelist = subtitles.getSubtitleList()
			#printl("mh: stc 3", self, "S")

			subtitleStreams = []
			printl("subtitles: " + str(subtitles), self, "D")
			printl("what: " + str(subtitlelist), self, "D")

			matched = False
			foundDefined = False

			if len(subtitlelist):
				for x in subtitlelist:

					number = str(x[1])
					description = "?"
					myLanguage = _("<unknown>")
					# myLanguage is a LABEL: it goes on screen, so it is
					# translated. The forced-subtitle test below used to compare
					# it against the literal "<unknown>", which only ever matches
					# in English - es.po turns it into "<desconocido>" and fr.po
					# into "<inconnu>". Carry the fact in a flag no catalogue can
					# reach. Found on the DreamPlex side, 2026-07-25
					languageIsUnknown = True
					selected = ""

					if x[4] != "und":
						foundDefined = True  # mh
						languageIsUnknown = False

						if x[4] in LanguageCodes:
							myLanguage = LanguageCodes[x[4]][0]
						else:
							myLanguage = x[4]

					if x[0] == 0:
						description = "DVB"
						number = "%x" % (x[1])

					elif x[0] == 1:
						description = "TTX"
						number = "%x%02x" % (x[3], x[2])

					elif x[0] == 2:
						types = (_("<unknown>"), "UTF-8 text", "SSA", "AAS", ".SRT file", "VOB", "PGS (unsupported)")
						description = types[x[2]]

					printl("mh: myLanguage=" + myLanguage + " description=" + description, self, "D")

					subs = (x, "", number, description, myLanguage, selected)
					printl("mh: subs=" + str(subs), self, "D")

					myLanguageFromPlex = self.subtitleData["languageCode"]

					try:
						if myLanguageFromPlex in LanguageCodes:
							myLanguageFromPlex = LanguageCodes[myLanguageFromPlex][0]

						printl("myLanguage: " + str(myLanguage) + " / myLanguageFromPlex: " + str(myLanguageFromPlex), self, "D")

						#mh : external force subs are first in list and are undefined
						forceMatch = False
						if self.plexInstance.getServerConfig().useForcedSubtitles.value:
							if foundDefined == False:
								if languageIsUnknown:
									if description == "UTF-8 text":
										try:
											if self.playerData[self.currentIndex]['usingExtForcedSubs'] == True:
												forceMatch = True
												printl("mh: force match", self, "D")

										except Exception as e:
											printl("Subtitle Message (3): " + str(e), self, "D")
											pass

						if myLanguageFromPlex == myLanguage or forceMatch:  # check force match
							printl("we have a match ...", self, "D")

							if matched == False:
								subtitleStreams.append((x, "", number, description, myLanguage, selected))  # mh

								self.disableSubtitleNow()  # mh : fixes subs being enabled on audio selection dialog but not appearing until toggled - no idea why

								self.enableSubtitleNow(subs[0])
								self.subtitleWatcher.stop()
								matched = True
								break  # mh - uncomment to trace subsequent subs streams for debugging
							else:
								printl("already set first match - just continuing for debugging", self, "D")

						else:
							printl("mh: no match", self, "D")
							print(self.subtitleData)
							print(myLanguage)
							#mh //raise Exception

							# just for debugging
							subtitleStreams.append((x, "", number, description, myLanguage, selected))

					except Exception as e:
						printl("Subtitle Message (2): " + str(e), self, "D")
						pass

			printl("subtitleStreams: " + str(subtitleStreams), self, "D")

		except Exception as e:
			printl("Subtitle Message: " + str(e), self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def enableSubtitleNow(self, subtitles):
		printl("", self, "S")
		success = False
		try:
			self.setSelectedSubtitle(subtitles)
			self.setSubtitlesEnable()
			success = True

		except Exception as e:
			printl("Subtitle Message: " + str(e), self, "D")

			try:
				printl("maybe we are openpli, trying their subtitle function", self, "D")
				# maybe we are openpli
				self.enableSubtitle(subtitles)
				success = True

			except Exception as e:
				printl("Subtitle Message (2): " + str(e), self, "D")

		if success:
			printl("success", self, "D")  # mh

			global SUBTITLES_ENABLED
			global SUBTITLES_CONTENT
			SUBTITLES_ENABLED = True
			SUBTITLES_CONTENT = subtitles

		printl("", self, "C")

	#===========================================================================
	# mh:
	#===========================================================================
	def disableSubtitleNow(self):
		printl("", self, "S")
		success = False
		try:
			self.setSelectedSubtitle(None)
			self.setSubtitlesEnable(False)
			self.setSubtitlesDisable()
			success = True

		except Exception as e:
			printl("Subtitle Message: " + str(e), self, "D")

			try:
				printl("maybe we are openpli, trying their subtitle function", self, "D")
				# maybe we are openpli
				self.enableSubtitle(None)
				success = True

			except Exception as e:
				printl("Subtitle Message (2): " + str(e), self, "D")

		if True:  # success:
			printl("success", self, "D")  # mh

			global SUBTITLES_ENABLED
			global SUBTITLES_CONTENT
			SUBTITLES_ENABLED = False
			SUBTITLES_CONTENT = None

		printl("", self, "C")

	#===========================================================================
	# A subtitle handed to the image as a file of its own (the address carries
	# it behind "&suburi="). The image lists it as its FIRST text track.
	# OpenATV 6.4 and 7.2 switch it on by themselves and 8.0 does on the marker
	# in the address - switched on by hand there, the text came and went; 7.6
	# lists it and leaves it off (2026-12-12, with the image's own player).
	# So: a few seconds in, look, and switch it on unless it already is. A
	# track that is on is never touched again.
	#===========================================================================
	def startExternalSubtitleCheck(self):
		printl("", self, "S")

		self.stopExternalSubtitleCheck()
		self.externalSubtitleTries = EXTERNAL_SUBTITLE_TRIES
		self.externalSubtitleTimer = eTimer()
		self.externalSubtitleTimer.callback.append(self.checkExternalSubtitle)
		self.externalSubtitleTimer.start(EXTERNAL_SUBTITLE_FIRST_MS, True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def stopExternalSubtitleCheck(self):
		printl("", self, "S")

		if self.externalSubtitleTimer is not None:
			self.externalSubtitleTimer.stop()
			self.externalSubtitleTimer = None

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def checkExternalSubtitle(self):
		printl("", self, "S")

		if self.externalSubtitleTimer is None:
			# the player is gone, or on a title without one
			printl("", self, "C")
			return

		track = None
		try:
			subtitles = self.getCurrentServiceSubtitle()
			for row in (subtitles and subtitles.getSubtitleList()) or []:
				# (2 = a text track of the stream, its number, kind, -, language)
				if row[0] == 2 and row[1] == 0:
					track = row
					break
		except Exception as e:
			printl("external subtitle, track list: " + str(e), self, "D")

		if track is None:
			# no track list yet
			self.externalSubtitleTries -= 1
			if self.externalSubtitleTries > 0:
				self.externalSubtitleTimer.start(EXTERNAL_SUBTITLE_RETRY_MS, True)
			else:
				printl("the image lists no subtitle track: the file was not taken", self, "W")
				self.externalSubtitleTimer = None
			printl("", self, "C")
			return

		self.externalSubtitleTimer = None
		selected = getattr(self, "selected_subtitle", None)
		if selected and tuple(selected)[:2] == (2, 0):
			printl("the image has the subtitle file on already", self, "D")
		else:
			printl("switching the subtitle file on", self, "I")
			self.enableSubtitleNow(track)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================

	def startTimelineWatcher(self):
		"""Build the progress ticker (and our clock) and set it going.

		It has to start HERE. It used to be only created here and started
		elsewhere - by resumePlayerData(), by the direct-local branch of play(),
		by bufferFull() - and for a streamed or transcoded playback none of
		those won: resumePlayerData() starts a timer that play() then throws
		away by calling this again, and the buffer-full event never arrives on
		an HLS stream. The ticker never beat, so DreamFin reported no progress
		at all and the PlaybackClock sat there doing nothing (measured on the
		box 2026-07-25: updateTimeline 0 calls in a whole playback).
		"""
		printl("", self, "S")

		self.timelineWatcher = eTimer()
		self.timelineWatcher.callback.append(self.updateTimeline)

		# our own clock: during transcoded HLS the decoder never has a position
		# to offer. It starts AT the resume point, not at zero, so the first
		# report says where playback really begins - otherwise the server shows
		# the media as restarted from the beginning until a later report catches up
		startAt = 0
		try:
			if self.resume and self.resumeStamp:
				startAt = int(self.resumeStamp)
		except (TypeError, ValueError):
			startAt = 0
		self.playbackClock = PlaybackClock()
		self.playbackClock.start(startAt)

		# 5s like the other places that (used to) start it; updateTimeline
		# drops the tick by itself while there is no valid position yet, so
		# starting before the stream is up costs nothing
		self.timelineWatcher.start(TIMELINE_TICK_MS, False)

		if self.multiUserServer:
			printl("we are a multiuser server", self, "D")
			self.multiUser = True

		printl("", self, "C")

	#===========================================================================
	# "Convert DTS audio to AC3" asks the server to COPY the video. Should it
	# re-encode it instead, that is a whole 4K encode nobody asked for (or a
	# thumbnail-sized picture, depending on the server): a few seconds in, ask
	# the server what it is doing, and stop if so. A single-shot timer and a
	# worker thread - nothing here may wait on the main loop.
	#
	# The same goes for a .ts file the server hands over because this box loses
	# its place in it (throughServer) - but that is the plugin's own doing, not
	# an option anybody turned on: the title then plays from the file itself.
	#===========================================================================
	def startCopyGuard(self):
		printl("", self, "S")

		if self.copyGuard is not None:
			self.copyGuard.stop()
		self.copyGuardTries = COPY_GUARD_TRIES
		self.copyGuard = eTimer()
		self.copyGuard.callback.append(self.checkVideoCopy)
		self.copyGuard.start(COPY_GUARD_MS, True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def checkVideoCopy(self):
		printl("", self, "S")

		playback, itemId = self.transcodingSession, self.id
		runInThread(lambda: self.plexInstance.videoCopyState(itemId),
			lambda state, error: self.onVideoCopyChecked(playback, state, error), screen=self)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onVideoCopyChecked(self, playback, state, error):
		"""state: True (the video is copied), False (it is being re-encoded) or
		None - the server does not say: not yet, not to this user, or not at
		all. Only an outright False stops anything."""
		printl("state: %s, error: %s" % (state, error), self, "S")

		if self.copyGuard is None or playback != self.transcodingSession:
			# the player is gone, or already on another title
			printl("", self, "C")
			return

		if state is False:
			if not self.execing:
				# one of our dialogs is on top, and a screen cannot close
				# under it: come back when it is gone
				self.copyGuard.start(COPY_GUARD_MS, True)
			elif self.throughServer:
				printl("the server re-encodes the video of this .ts instead of copying it: playing the file itself", self, "W")
				self.playTheFileItself()
			else:
				printl("the server re-encodes the video instead of copying it: stopping", self, "W")
				Notifications.AddNotification(MessageBox, _("The server is converting the video of this title instead of copying it, so playback was stopped.\nPlay it with the Transcoded playback type, or turn off 'Convert DTS audio to AC3' for this server."), type=MessageBox.TYPE_INFO, timeout=20)
				self.leavePlayer()

		elif state is None:
			self.copyGuardTries -= 1
			if self.copyGuardTries > 0:
				self.copyGuard.start(COPY_GUARD_MS, True)

		printl("", self, "C")

	#===========================================================================
	# the title that is playing once more, the way next and previous start one:
	# the library no longer asks the server for a .ts
	#===========================================================================
	def playTheFileItself(self):
		printl("", self, "S")

		self.copyGuard = None
		self.resumeAnswered = (self.media_id, bool(self.resume))
		self.plexInstance.playTransportStreamsAsTheyAre()
		self.handleProgress()
		self.stopTranscoding()
		self.forgetWinding()
		self.session.nav.stopService()
		self.playMedia()

		printl("", self, "C")

	#===========================================================================
	# Any stream handed to the image's player. When the server answers the
	# player with an error - a token it does not take, a title it cannot
	# prepare - the image shows a black screen and says nothing, and no event
	# reaches us (seen with 401 and with 500, OpenATV 6.4 to 8.0). So, a few
	# seconds in, the server is asked for the same address the same way, and
	# an error it gives twice running stops the playback with a message. Only
	# an answer from the server does that: a server that is slow or silent, a
	# decoder that shows nothing, are not for this guard to judge. A
	# single-shot timer and a worker thread, as above.
	#===========================================================================
	def startStreamGuard(self):
		printl("", self, "S")

		if self.streamGuard is not None:
			self.streamGuard.stop()
			self.streamGuard = None
		self.streamRefused = False
		self.streamUnproven = False
		self.streamGuardTries = STREAM_GUARD_TRIES
		self.streamGuardRefusals = 0
		if str(self.url)[:4] == "http":
			self.streamUnproven = True
			self.streamGuard = eTimer()
			self.streamGuard.callback.append(self.checkStream)
			self.streamGuard.start(STREAM_GUARD_MS, True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def checkStream(self):
		printl("", self, "S")

		playback, url, originalUrl = self.transcodingSession, self.url, self.originalUrl
		runInThread(lambda: self.plexInstance.streamRefusal(url, originalUrl),
			lambda status, error: self.onStreamChecked(playback, status, error), screen=self)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onStreamChecked(self, playback, status, error):
		"""status: the HTTP error the server gives the player for this stream
		(400 and up), STREAM_CUT (it hangs up instead of sending the file),
		False (it serves it) or None - it did not say. Only the first two,
		STREAM_GUARD_REFUSALS times in a row, stop anything."""
		printl("status: %s, error: %s" % (status, error), self, "S")

		if self.streamGuard is None or playback != self.transcodingSession:
			# the player is gone, or already on another title
			printl("", self, "C")
			return

		refused = error is None and status == STREAM_CUT
		if not refused and error is None and status is not None and status is not False:
			try:
				refused = int(status) >= 400
			except (TypeError, ValueError):
				pass

		if refused:
			self.streamGuardRefusals += 1
			if self.streamGuardRefusals < STREAM_GUARD_REFUSALS:
				self.streamGuard.start(STREAM_GUARD_MS, True)
			elif not self.execing:
				# one of our dialogs is on top, and a screen cannot close
				# under it: come back when it is gone
				self.streamGuardRefusals -= 1
				self.streamGuard.start(STREAM_GUARD_MS, True)
			else:
				self.streamRefused = True
				if status == STREAM_CUT:
					printl("the server hangs up instead of sending the file: stopping", self, "W")
					text = _("The server closed the connection instead of sending the video, so playback was stopped.\nIt may not be able to read the file.")
				else:
					printl("the server answers the player with HTTP %s: stopping" % str(status), self, "W")
					text = _("The server answered with an error (HTTP %s) instead of the video, so playback was stopped.\nTry another playback type for this server.") % str(status)
				Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO, timeout=20)
				self.leavePlayer()

		elif status is False and error is None:
			# served: nothing left to ask about this playback
			self.streamUnproven = False
			self.streamGuardRefusals = 0
			self.streamGuard.stop()
			self.streamGuard = None

		else:
			self.streamGuardRefusals = 0
			self.streamGuardTries -= 1
			if self.streamGuardTries > 0:
				self.streamGuard.start(STREAM_GUARD_MS, True)
			else:
				# it never said: no reason to doubt what our clock counts
				self.streamUnproven = False

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def pauseService(self):
		printl("", self, "S")

		if self.playbackType == "1" and self.universalTranscoder:
			self.transcoderHeartbeat = eTimer()
			self.transcoderHeartbeat.callback.append(self.keepTranscoderAlive)
			self.transcoderHeartbeat.start(10000, False)

		# the last word of the decoder before the pause. While it lasts the
		# clock is all there is, see getPlaybackPosition(), and it has not
		# heard from the decoder since the last report, up to five seconds
		# ago - much longer ago in playback time after winding
		self.getPlaybackPosition()

		# not from the middle of a fast forward: paused, the service forgets
		# where it was (it answers second zero, see getPlaybackPosition()), and
		# going back to normal speed is a jump to where it thinks it is. So the
		# end of such a pause started the title all over again. At normal speed
		# there is no jump
		self.stopWinding()

		# the progress ticker is NOT stopped: a paused playback goes on being
		# reported (as paused) or the server drops the session after a minute.
		# The clock and the pause report follow the seek state this ends in,
		# see onSeekStateChanged()
		super(DP_Player, self).pauseService()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def forgetWinding(self):
		"""Drop what the image keeps of a fast forward or a rewind, and give
		the sound back: it is muted from the first press on.

		A new seek state does neither. At 2x and 4x the service plays faster,
		and going back to normal speed leaves it without sound. From 8x on, and
		backwards, it jumps with seekstate at "playing", and goes on jumping
		(InfoBarGenerics of OpenATV 6.4, 7.6 and 8.0, with the settings of the
		image as they come).
		"""
		# not every image has it
		if getattr(self, "seekAction", 0):
			self.seekAction = 0
			self.LastseekAction = False
			# to the image this is "not muted any more", it pauses nothing
			self.doPause(False)

	#===========================================================================
	#
	#===========================================================================
	def DoSeekAction(self):
		"""One step of the image's winding by jumps: from 8x on, and backwards.

		A repeating timer calls it, every 0.2 s as the image comes. Over HTTP a
		jump takes longer than that, and enigma2 makes up for every tick it
		missed before it looks at the remote again. Each time that takes longer
		than the time before: at 8x a key had to wait for 13 s, and later one
		for more than 80 s (OpenATV 7.6.0, 2026-12-30). So the next tick counts
		from the end of this jump, and none is missed.

		Nor does the image look where the title ends: it went on jumping, 2588 s
		into a title of 151, and PLAY gave a black picture without an end
		(7.6.0, 2026-12-31). So it stops just before, and the rest is played.
		"""
		end = self.whereWindingEnds()
		if end is not None:
			self.forgetWinding()
			self.doSeek(end)
			self.setSeekState(self.SEEK_STATE_PLAY)
			return

		super(DP_Player, self).DoSeekAction()

		# a pause, or the end of the title, may have stopped it in between
		if self.activityTimer.isActive():
			self.activityTimer.start(int(config.seek.withjumps_repeat_ms.value), False)

	#===========================================================================
	#
	#===========================================================================
	def whereWindingEnds(self):
		"""One second before the end, in pts, if the next jump forward would go
		further than that. As the image itself does it since OpenATV 8.0, for a
		service that can only jump.

		Of a .ts file the player only guesses the length: 102 s of a title of
		151 (7.6.0, 2026-12-31). To stop there is early, and the title plays
		on; to wind up to the length the server gave left a black picture in 4
		of 6 times. But nobody who is past the guess is sent back to it.

		Of a converted title the length is that of the list of segments, and
		the server rounds the last one up: 603 s for a title of 600. Up there
		is nothing to play, and a jump to 602 left a still picture without an
		end (8.0.1, 2026-12-31). So the length the server gave comes first,
		unless the title is past it already and it cannot be right.
		"""
		# at 2x and 4x the service says that the title is over
		if self.seekAction <= int(config.seek.withjumps_after_ff_speed.value):
			return None

		seek = self.getSeek()
		if seek is None:
			return None

		position, length = seek.getPlayPosition(), seek.getLength()
		if position[0] or length[0] or length[1] < 2 * 90000:
			return None

		end, lastSecond = length[1] - 90000, (self.getMediaDuration() - 1) * 90000
		if lastSecond < end and position[1] < lastSecond + 90000:
			end = lastSecond
		elif position[1] >= end:
			# one jump can land in the very last second, past both
			end = max(end, lastSecond)

		jump = self.seekAction * int(config.seek.withjumps_forwards_ms.value) * 90
		return end if position[1] + jump >= end else None

	#===========================================================================
	#
	#===========================================================================
	def stopWinding(self):
		"""End a fast forward, a rewind or a slow motion, as PLAY does."""
		self.forgetWinding()

		# not at normal speed yet
		if not self.seekstate[0] and (self.seekstate[1] or self.seekstate[2]):
			self.setSeekState(self.SEEK_STATE_PLAY)

	#===========================================================================
	#
	#===========================================================================
	def onSeekStateChanged(self, state):
		"""Follow the pause: stop and restart our clock, and tell the server.

		enigma2 calls this with every seek state it settles on. The clock and
		the ticker used to hang on pauseService()/unPauseService() instead:

		- the server was never told of a pause. pauseService() stopped the
		  ticker without a word, so the server went on advancing the position
		  by itself, dropped the session about a minute later and stored the
		  resume point that far ahead (measured 2026-12-12);
		- unPauseService() is not the only way out of a pause. With "resume
		  as before the pause" picked in the image's seek settings the pause
		  key ends it through setSeekState(), and nothing restarted the ticker
		  or the clock (read in InfoBarGenerics of OpenATV 6.4, 7.6 and 8.0);
		- a pause that enigma2 turns down (a service that cannot pause) was
		  taken for one.

		The seek state covers the three. It is read from self.seekstate, as
		updateTimeline() reads it: while winding by jumps the state handed
		over is a made-up one.
		"""
		paused = (self.seekstate == self.SEEK_STATE_PAUSE)

		if self.playbackClock is not None:
			if paused:
				self.playbackClock.pause()
			else:
				self.playbackClock.resume()

		if paused != self.reportedPaused:
			self.reportedPaused = paused

			if self.timelineWatcher is not None:
				# now, not at the next tick up to five seconds away ...
				self.updateTimeline()

				# ... and the next one a whole tick after this. Started rather
				# than left alone: bufferEmpty() stops this timer too, and the
				# end of a pause has always set it going again
				self.timelineWatcher.start(TIMELINE_TICK_MS, False)

	#===========================================================================
	#
	#===========================================================================
	def unPauseService(self):
		printl("", self, "S")

		self.hide()

		# not only the end of a pause: the image sends OK here as well, in the
		# middle of a fast forward too
		self.forgetWinding()
		self.setSeekState(self.SEEK_STATE_PLAY)

		if self.transcoderHeartbeat is not None:
			self.transcoderHeartbeat.stop()

		# clock and report: onSeekStateChanged(), called by the line above

		printl("", self, "S")
	#===========================================================================
	#
	#===========================================================================

	def getTitle(self):
		printl("", self, "S")

		printl("", self, "C")
		# applySkin asks for the title while the version-selection dialog is
		# still open, i.e. before playerData is filled - never crash here
		try:
			return str(self.playerData[self.currentIndex]['videoData']['title'])
		except (KeyError, TypeError, IndexError):
			return ""

	#===========================================================================
	#
	#===========================================================================
	def setPlayerData(self):
		printl("", self, "S")

		self.playbackData = self.playerData[self.currentIndex]
		self.videoData = self.playerData[self.currentIndex]['videoData']

		# not used for now
		#self.mediaData = self.playerData[self.currentIndex]['mediaData']

		# go through the data out of the function call
		self.resumeStamp = int(self.playbackData['resumeStamp']) / 1000  # plex stores seconds * 1000
		# where the server has this title for this user, before this playback
		self.positionBeforeMs = int(self.playbackData['resumeStamp'])
		self.server = str(self.playbackData['server'])
		self.id = str(self.playbackData['id'])
		self.multiUserServer = self.playbackData['multiUserServer']
		self.url = str(self.playbackData['playUrl'])
		self.originalUrl = str(self.playbackData.get('originalUrl') or "")
		self.transcodingSession = str(self.playbackData['transcodingSession'])
		self.mediaSourceId = self.playbackData.get('mediaSourceId') or None
		self.playbackType = str(self.playbackData['playbackType'])
		self.audioOnlyTranscode = bool(self.playbackData.get('audioOnlyTranscode'))
		self.throughServer = bool(self.playbackData.get('throughServer'))
		self.externalSubtitle = bool(self.playbackData.get('externalSubtitle'))
		self.connectionType = str(self.playbackData['connectionType'])
		self.universalTranscoder = self.playbackData['universalTranscoder']
		self.localAuth = self.playbackData['localAuth']

		self.title = encodeThat(self.videoData['title'])
		self["mediaTitle"].setText(self.title)

		self.shortDescription = encodeThat(self.videoData['summary'])
		self["shortDescription"].setText(self.shortDescription)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def isValidServiceId(self, myId):
		printl("", self, "S")

		testSRef = eServiceReference(myId, 0, "Just a TestReference")
		info = eServiceCenter.getInstance().info(testSRef)

		printl("", self, "C")
		return info is not None

	#===========================================================================
	#
	#===========================================================================
	def __evUpdatedBufferInfo(self):
		#printl("", self, "S")

		if self.playbackType == "2":
			self.bufferFull()
		else:
			self.bufferInfo()

		#printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def toggleShow(self):
		#printl("", self, "S")

		if self.playbackType != "2":
			self.bufferInfo()

		super(DP_Player, self).toggleShow()

		#printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def bufferInfo(self):
		#printl("", self, "S")

		try:
			bufferInfo = self.session.nav.getCurrentService().streamed().getBufferCharge()

			self.bufferPercent = bufferInfo[0]
			self.buffer1 = bufferInfo[1]
			self.bufferAvgOutRate = bufferInfo[2]
			self.buffer3 = bufferInfo[3]
			self.buffersize = bufferInfo[4]

			if int(self.bufferPercent) > 10:
				self["bufferslider"].setValue(int(self.bufferPercent))
				#printl("Buffersize[4]: %d BufferPercent[0]: %d Buffer[1]: %d Buffer[3]: %d BufferAvgOutRate[2]: %d" % (self.buffersize, self.bufferPercent, self.buffer1, self.buffer3, self.bufferAvgOutRate), self, "D")
			else:
				self["bufferslider"].setValue(1)

			if self.bufferPercent > 95:
				self.bufferFull()

			if self.bufferPercent == 0 and not self.endReached and (bufferInfo[1] != 0 and bufferInfo[2] != 0):
				self.bufferEmpty()
		except:
			pass

		#printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def __evAudioDecodeError(self):
		printl("", self, "S")

		try:
			currPlay = self.session.nav.getCurrentService()
			sTagAudioCodec = currPlay.info().getInfoString(iServiceInformation.sTagAudioCodec)
			printl("audio-codec %s can't be decoded by hardware" % sTagAudioCodec, self, "I")
			Notifications.AddNotification(MessageBox, _("This Box can't decode %s streams!") % sTagAudioCodec, type=MessageBox.TYPE_INFO, timeout=10)

		except Exception as e:
			printl("exception: " + str(e), self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def __evVideoDecodeError(self):
		printl("", self, "S")

		try:
			currPlay = self.session.nav.getCurrentService()
			sTagVideoCodec = currPlay.info().getInfoString(iServiceInformation.sTagVideoCodec)
			printl("video-codec %s can't be decoded by hardware" % sTagVideoCodec, self, "I")
			Notifications.AddNotification(MessageBox, _("This Box can't decode %s streams!") % sTagVideoCodec, type=MessageBox.TYPE_INFO, timeout=10)

		except Exception as e:
			printl("exception: " + str(e), self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def __evPluginError(self):
		printl("", self, "S")

		try:
			currPlay = self.session.nav.getCurrentService()
			message = currPlay.info().getInfoString(iServiceInformation.sUser + 12)
			printl("[PlexPlayer] PluginError " + message, self, "I")
			self.notifyPluginError(message)

		except Exception as e:
			printl("exception: " + str(e), self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def notifyPluginError(self, message):
		"""Tells the user what the 4097 service reports as its error. On a box
		with no GStreamer video sink that report names the video's codec ("H.265
		decoder not available"), and it is not the codec: say what is missing.
		Once per player: the service raises its error again after every seek,
		and keeps it until the end of the stream."""
		printl("", self, "S")

		if isMissingVideoSinkError(message):
			printl("this box has no GStreamer video sink", self, "W")
			if self.missingVideoSinkNotified:
				printl("", self, "C")
				return
			self.missingVideoSinkNotified = True
			text = _("The video cannot be shown: the package gstreamer1.0-plugin-dvbmediasink is missing on this receiver.\nInstall it from the feed and restart the interface.")
			timeout = 30  # there is a package name to take down
		else:
			text = _("Your Box can't decode this video stream!\n%s") % message
			timeout = 10
		Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO, timeout=timeout)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def __evEOF(self):
		printl("", self, "S")

		# whatever the image had to say of this end, see doEofInternal(), it
		# says in one go
		self.endHandled = False

		printl("got evEOF", self, "W")

		try:
			err = self.session.nav.getCurrentService().info().getInfoString(iServiceInformation.sUser + 12)
			printl("Error: " + str(err), self, "W")

			if err != "":
				self.notifyPluginError(err)

		except Exception as e:
			printl("exception: " + str(e), self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	#noinspection PyUnusedLocal
	def seekWatcher(self, *args):
		"""ONE resume attempt per tick - the eTimer already repeats every 900ms.

		This used to be `while self.resumeStamp is not None: seekToStartPos();
		sleep(1)`, and despite its name seekwatcherThread is an eTimer, not a
		thread: that loop ran on the enigma2 MAIN LOOP and blocked the whole GUI
		for as long as the resume took - keys pressed meanwhile were not lost,
		there was simply nobody reading them.

		Measured on the box with this fix in (2026-07-25): resume started at
		15:42:10.096, BLUE was accepted at 15:42:13.609 and the resume only
		landed at 15:42:15.024 - the GUI answered a key 1.4s BEFORE the watcher
		was done, which the old loop made impossible.

		That also sizes the old freeze honestly: about 4-5 seconds, measured
		repeatedly on 1080 and on 4K, on the old build and on the new one. It is
		NOT the tens of seconds of dead remote seen separately that morning -
		that one never reproduced in any condition and is most likely what one
		confirmed case of it turned out to be: a dialog left open on screen,
		quietly eating every key.

		And it could block forever: seekToStartPos() returns WITHOUT clearing
		resumeStamp when the decoder has no position to give - and whether it
		gives one depends on the image, not just on the stream - so the loop had
		no exit and the GUI stayed frozen until the image's hang detector killed
		enigma2. Same family as the synchronous network I/O that runInThread()
		moved off the main loop; this explicit sleep was the one left behind.

		Found on the DreamPlex side, 2026-07-25.
		"""
		if self.resumeStamp is None:
			if self.seekwatcherThread is not None:
				self.seekwatcherThread.stop()
			return

		try:
			self.seekToStartPos()
		except Exception as e:
			printl("stopping the resume watcher, eg. playback stopped before ready ..." + str(e), self, "W")
			if self.seekwatcherThread is not None:
				self.seekwatcherThread.stop()

	#===========================================================================
	#
	#===========================================================================
	def seekToStartPos(self):
		printl("", self, "S")
		try:
			if self.resumeStamp is not None:
				service = self.session.nav.getCurrentService()
				seek = service and service.seek()
				if seek is not None:

					# bound before the call: when getLength() fails, r[0] is
					# truthy and the assignment below never happens - and the
					# log line further down reads it, so an unbound name would
					# raise inside the try and kill the resume without a word
					length = None

					r = seek.getLength()
					if not r[0]:
						printl("got duration", self, "D")
						if r[1] == 0:
							printl("duration 0", self, "D")
							return
						length = r[1]

					r = seek.getPlayPosition()
					if not r[0]:
						printl("playbacktime " + str(r[1]), self, "D")

						if r[1] < 90000:  # ~2 sekunden

							self.mhSeekHack = self.mhSeekHack + 1
							if self.mhSeekHack < 5:

								printl("do not seek yet (mhSeekHack:" + str(self.mhSeekHack) + ") " + str(r[1]), self, "D")
								printl("", self, "C")
								return

							self.mhSeekHack = 0
					else:
						printl("", self, "C")
						return

					elapsed = self.resumeStamp * 90000
					# `time` here used to be the imported time() function, so the
					# line read "seeking to <built-in function time>": say where
					# we are actually going instead
					printl("seeking to " + str(self.resumeStamp) + "s length " + str(length), self, "D")

					#mh //if elapsed < 90000:
					#mh //	printl("skip seeking < 10s", self, "D")
					#mh //	printl("", self, "C")
					#mh //	return

					self.doSeek(int(elapsed))
					self.resumeStamp = None

		except Exception as e:
			printl("exception: " + str(e), self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def bufferFull(self):
		#printl("", self, "S")

		if self.seekstate != self.SEEK_STATE_PLAY:
			printl("Buffer filled start playing", self, "I")
			self.setSeekState(self.SEEK_STATE_PLAY)

		if self.timelineWatcher is not None:
			self.timelineWatcher.start(TIMELINE_TICK_MS, False)

		#printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def bufferEmpty(self):
		#printl("", self, "S")

		if self.timelineWatcher is not None:
			self.timelineWatcher.stop()

		#printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================

	def leavePlayer(self):
		printl("", self, "S")

		self.leavePlayerConfirmed(True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def exitFunction(self):
		printl("", self, "S")

		if config.plugins.dreamfin.exitFunction.value == "2":
			self.close((True, (self.playerData, self.ptr, self.id, self.currentIndex)))

		elif config.plugins.dreamfin.exitFunction.value == "1":
			self.leavePlayer()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def leavePlayerConfirmed(self, answer):
		printl("", self, "S")

		if answer != "EOF":
			self.handleProgress()

		else:
			self.handleProgress(EOF=True)

		if self.playbackType == "1":
			self.stopTranscoding()

		if config.plugins.dreamfin.lcd4linux.value:
			remove(self.tempPoster)

		# we destroy here all variables to be sure that they are away
		if self.timelineWatcher is not None:
			self.timelineWatcher.stop()

		# nobody stopped this one: while a resume was still pending it went on
		# firing after the player was gone
		if self.seekwatcherThread is not None:
			self.seekwatcherThread.stop()

		if self.copyGuard is not None:
			self.copyGuard.stop()
			self.copyGuard = None

		if self.streamGuard is not None:
			self.streamGuard.stop()
			self.streamGuard = None

		if self.externalSubtitleTimer is not None:
			self.externalSubtitleTimer.stop()
			self.externalSubtitleTimer = None

		# left in the middle of a fast forward, the box would stay without sound
		self.forgetWinding()

		# we stop playback here
		self.session.nav.stopService()

		# if self.startedByRemotePlayer:
		# 	self.session.nav.playService(getLiveTv())

		self.close((False, ))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def doEofInternal(self, playing):
		printl("", self, "S")

		# a title that ends at 2x or 4x: the image says so twice, the second
		# time with playing False, and the next title of a list was skipped
		# (InfoBarGenerics of OpenATV 6.4, 7.6 and 8.0). In a pause that is the
		# only call
		if self.endHandled and not playing:
			printl("", self, "C")
			return
		self.endHandled = playing

		if self.autoPlayMode:
			if not self.nextPlaylistEntryAvailable():
				self.leavePlayerConfirmed("EOF")
			else:
				#start next file
				self.playNextEntry()
		else:
			self.leavePlayerConfirmed("EOF")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def nextPlaylistEntryAvailable(self):
		printl("", self, "S")

		# listCount is the index of the last entry, not how many there are:
		# taken for a count, the last title of a list never followed the one
		# before it, and in a list of two nothing followed at all
		available = self.currentIndex < self.listCount

		printl("", self, "C")
		return available

	#===========================================================================
	#
	#===========================================================================
	def handleProgress(self, EOF=False):
		printl("", self, "S")

		# this playback is over, whatever is found out below: its progress
		# report still waiting to leave is thrown away and none is taken after
		# this. Here, and not next to the stop report - there are ways out of
		# this function that send no stop report at all
		library, playback = self.plexInstance, self.transcodingSession
		sessionReports.close(playback)

		# ... and the next title of a list starts out not paused: left set, its
		# service start would pass for the end of a pause and report a progress
		# ahead of its own start report
		self.reportedPaused = False

		try:
			# decoder when it knows, our own clock in transcoded HLS. Reading
			# the decoder blindly used to leave currentTime negative here (the
			# pts is meaningless until the service is up), which fell through
			# to the "End of file" branch below and marked the media watched
			# without anybody having watched it
			currentTime = self.getPlaybackPosition()
			totalTime = self.getMediaDuration()
			valid = currentTime is not None and currentTime > 0 and totalTime > 0

			if not EOF and not valid:
				printl("no valid play position yet, reporting nothing", self, "D")
				printl("", self, "C")
				return

			if currentTime is None:
				currentTime = 0
			printl("progress data available, ...", self, "D")

			if not EOF and currentTime > 0 and totalTime > 0:
				progress = currentTime / float(totalTime / 100.0)
				printl("played time is %s secs of %s @ %s%%" % (currentTime, totalTime, progress), self, "I")
			else:
				progress = 100
				printl("End of file reached", self, "D")

			# sent while leaving the player: we do not need the answer, so
			# never block the GUI waiting for it
			if self.timelineWatcher is not None:
				self.timelineWatcher.stop()

			# report the final position so the server stores the resume point
			# (Emby/Jellyfin apply their own min/max resume thresholds)
			positionMs = currentTime * 1000
			# stopping BEFORE the async resume seek has run leaves currentTime
			# pre-seek (~0); reporting that would wipe the saved resume. While
			# resumeStamp is still set (not yet seeked) report the resume point.
			# Not when this player started the title over: after a "No" to the
			# question nothing ever seeks, resumeStamp stays set for good, and a
			# title stopped early went back to its old resume point. (A player put
			# back over a title that is still playing never asked: as it was.)
			if not self.startedOver and self.resumeStamp is not None:
				resumeMs = int(self.resumeStamp * 1000)
				if resumeMs > positionMs:
					positionMs = resumeMs
			# the server refused this stream and none of it was shown (see
			# onStreamChecked), while our clock counted all the same: the title
			# keeps the position it came with. Also when the user leaves the
			# black screen after the first refusal, before the second one
			refused = self.streamRefused or self.streamGuardRefusals > 0
			if refused:
				positionMs = self.positionBeforeMs
			# queued behind whatever report is on its way, so the server gets
			# them in this order; what they say is read here (see play())
			itemId, sourceId = self.id, self.mediaSourceId
			sessionReports.send(lambda: library.reportStopped(itemId, positionMs, sourceId, playback))

			# at (or past) 95% -> mark the item watched
			if progress >= 95 and not refused:
				printl("Over 95% complete, marking watched", self, "I")
				sessionReports.send(lambda: library.markWatched(itemId))

		except:
			printl("no progress data maybe playback never started, returning ...", self, "D")
			return

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def keepTranscoderAlive(self):
		printl("", self, "S")

		# no separate transcoder ping on Emby/Jellyfin: the periodic progress
		# report in updateTimeline() keeps the session (and any active
		# transcode) alive. Kept as a no-op so the heartbeat callback is valid.

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def stopTranscoding(self):
		printl("", self, "S")

		# sent while leaving playback: no answer needed, never block on it.
		# After the stop report, and for THIS playback: by the time it leaves
		# the library may hold the session of the next title
		library, playback = self.plexInstance, self.transcodingSession
		sessionReports.send(lambda: library.stopEncoding(playback))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def isPlaying(self):
		printl("", self, "S")
		try:
			if self.seekstate != self.SEEK_STATE_PLAY and self.seekstate != self.SEEK_STATE_PAUSE:

				printl("", self, "C")
				return False
			else:

				printl("", self, "C")
				return True
		except:

			printl("", self, "C")
			return False

	#===========================================================================
	# audioTrackWatcher
	#===========================================================================
	#noinspection PyUnusedLocal
	def audioTrackWatcher(self, *args):
		printl("", self, "S")

		try:
			while self.nTracks == False and self is not None:
				self.setAudioTrack()
				sleep(1)

		except Exception as e:
			printl("exception: " + str(e), self, "E")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def updateTimeline(self):
		printl("", self, "S")

		# same sources as handleProgress(): the decoder says nothing during
		# transcoded HLS, so the clock carries the position and the server
		# metadata carries the length. Reporting the raw pts sent the periodic
		# report out with a garbage (negative) time, which the server drops
		currentTime = self.getPlaybackPosition()
		totalTime = self.getMediaDuration()

		if currentTime is None or currentTime < 0 or totalTime <= 0:
			printl("no valid play position yet, skipping this report", self, "D")
			return

		try:
			progress = int((float(currentTime) / float(totalTime)) * 100)
		except (ZeroDivisionError, ValueError):
			return

		if self.calculateEndingTime:
			try:
				endingTime = localtime(time() + (totalTime - currentTime))
			except Exception as e:
				printl("something went wrong with ending time -> " + str(e), self, "D")
				endingTime = localtime()

			self["endingTime"].setText(strftime("%H:%M:%S", endingTime))
		else:
			self["endingTime"].hide()

		if self.multiUserServer:
			try:
				# runs on a timer WHILE playing: a slow server here would stutter
				# the GUI on every tick, so fire it in the background. This
				# periodic progress report doubles as the session keepalive.
				positionMs = currentTime * 1000
				# our clock counts in front of a black screen too, and a few
				# seconds are enough for the server to mark a short title as
				# played: no later report undoes that. So, until the server says
				# it serves this stream, the report goes out (it is the
				# keepalive) and says where the playback started
				if self.streamUnproven:
					positionMs = self.startedAtMs
					printl("not known to be served yet: reporting %s ms" % positionMs, self, "D")
				isPaused = (self.seekstate == self.SEEK_STATE_PAUSE)
				library, itemId, sourceId, playback = self.plexInstance, self.id, self.mediaSourceId, self.transcodingSession
				printl("progress %s secs of %s @ %s%% (paused=%s)" % (currentTime, totalTime, progress, isPaused), self, "D")
				sessionReports.sendProgress(playback, lambda: library.reportProgress(itemId, positionMs, isPaused, sourceId, playback))

			except Exception as e:
				printl("exception: " + str(e), self, "E")
				return False

		printl("", self, "C")
		return True

	#===========================================================================
	#
	#===========================================================================
	def getMediaDuration(self):
		"""Media length in SECONDS, from the metadata the server sent.

		getPlayLength() has nothing to say about a transcoded HLS stream, so
		taking the length from the decoder silences every report while
		transcoding. The server gave us the duration when the media was opened
		(videoData carries it in milliseconds); the decoder is only the
		fallback, for plain files whose metadata had no duration.
		"""
		try:
			duration = self.videoData.get("duration") if isinstance(self.videoData, dict) else None
			if duration:
				seconds = int(int(duration) / 1000)
				if seconds > 0:
					return seconds
		except (TypeError, ValueError):
			pass

		try:
			length = self.getPlayLength()
			if length[0] == 0 and length[1] > 0:
				return int(length[1] / 90000)
		except Exception:
			pass

		return 0

	#===========================================================================
	#
	#===========================================================================
	def getPlaybackPosition(self):
		"""Seconds into the media: the decoder when it knows, our clock when
		it does not.

		getPlayPosition() returns (result, pts) and the pts only means
		something when result is 0. Whether it ever is during a transcoded HLS
		stream turns out to depend on the IMAGE, not just on the stream: the
		DreamPlex side measured the same box answering (-1, garbage) for a whole
		playback on OpenATV 8.0, and answering properly on 7.6. So the clock is
		not a fallback for one exotic case - it is what carries the position
		wherever the decoder stays quiet. When the decoder IS valid it wins, and
		the clock is resynced to it so both stay together.

		Second zero is not an answer. Paused, and for the first moments after
		a pause, the decoder of the same box answers (0, 0) for a plain file
		played over HTTP: "valid, at the very beginning" (OpenATV 7.6.0,
		measured 2026-12-12). Believed, every report of a pause said position
		0, the clock was set back to 0 with it, and a stop while paused sent no
		stop report at all - handleProgress() takes 0 for "never started". The
		clock, stopped by the pause where playback was, knows better. In the
		first second of a file it says 0 by itself.
		"""
		try:
			position = self.getPlayPosition()
			if position[0] == 0:
				seconds = int(position[1] / 90000)
				if seconds > 0:
					if self.playbackClock is not None:
						self.playbackClock.syncTo(seconds)
					return seconds
		except Exception:
			pass

		if self.playbackClock is not None:
			return self.playbackClock.tell()

		return None

	#===========================================================================
	#
	#===========================================================================
	def doSeek(self, pts):
		# keep the clock on the jump target: without this a resume seek or a
		# skip would leave the estimate behind, and the reported position with
		# it (this is the "far seek reports a low position" follow-up)
		if self.playbackClock is not None:
			try:
				self.playbackClock.syncTo(int(pts) / 90000)
			except (TypeError, ValueError):
				pass

		super(DP_Player, self).doSeek(pts)

	#===========================================================================
	#
	#===========================================================================
	def doSeekRelative(self, pts):
		# the skip keys go through here, not through doSeek()
		if self.playbackClock is not None:
			try:
				self.playbackClock.add(int(pts) / 90000)
			except (TypeError, ValueError):
				pass

		super(DP_Player, self).doSeekRelative(pts)

	#===========================================================================
	#
	#===========================================================================
	def getPlayerState(self):
		printl("", self, "S")
		params = {}

		try:
			currentTime = self.getPlaybackPosition()
			totalTime = self.getMediaDuration()

			if currentTime is None or totalTime <= 0:
				raise Exception("no valid play position yet")

			params["duration"] = str(totalTime * 1000)

			params["progress"] = str(currentTime * 1000)

			if self.seekstate == self.SEEK_STATE_PAUSE:
				params["state"] = "paused"
			elif self.seekstate == self.SEEK_STATE_PLAY:
				params["state"] = "playing"
			elif self.seekstate == self.SEEK_STATE_STOP:
				params["state"] = "stopped"
			else:
				raise Exception

			params["lastKey"] = "/library/metadata/" + str(self.id)

			printl("", self, "C")
			return params

		except:

			printl("", self, "C")
			return False

	#===========================================================================
	#
	#===========================================================================
	def getPlayer(self):
		printl("", self, "S")
		ret = None

		if self.seekstate == self.SEEK_STATE_PAUSE or self.seekstate == self.SEEK_STATE_PLAY:
			ret = {}
			if self.getMediaType() == "video":
				player = {}
				player['playerid'] = int(1)
				player['type'] = "video"
				ret["video"] = player

		printl("", self, "C")
		return ret

	#===========================================================================
	#
	#===========================================================================
	def getMediaType(self):
		printl("", self, "S")

		# todo someday there might be music and photo if needed
		mediaType = "video"

		printl("", self, "C")
		return mediaType

	#===========================================================================
	#
	#===========================================================================
	def setAudioTrack(self):
		printl("", self, "S")
		if not self.switchedLanguage:
			try:
				service = self.session.nav.getCurrentService()

				tracks = service and self.getServiceInterface("audioTracks")
				nTracks = tracks and tracks.getNumberOfTracks() or 0

				if not nTracks:
					printl("no tracks found yet ... retrying later", self, "D")
					return

				self.nTracks = True
				trackList = []

				for i in xrange(nTracks):
					audioInfo = tracks.getTrackInfo(i)
					lang = audioInfo.getLanguage()
					printl("lang: " + str(lang), self, "D")
					trackList += [str(lang)]

				systemLanguage = language.getLanguage()[:2]  # getLanguage returns e.g. "fi_FI" for "language_country"
				printl("found systemLanguage: " + systemLanguage, self, "I")
				#systemLanguage = "en"

				self.tryAudioEnable(trackList, systemLanguage, tracks)

			except Exception as e:
				printl("audioTrack exception: " + str(e), self, "W")

		printl("", self, "C")

	#===========================================================================
	# tryAudioEnable
	#===========================================================================
	def tryAudioEnable(self, alist, match, tracks):
		printl("", self, "S")
		printl("alist: " + str(alist), self, "D")
		printl("match: " + str(match), self, "D")
		index = 0
		for e in alist:
			e.lower()
			if e.find(match) >= 0:
				printl("audio track match: " + str(e), self, "I")
				sleep(2)
				tracks.selectTrack(index)

				printl("", self, "S")
				index += 1
			else:
				printl("no audio track match with " + str(e), self, "I")

		self.switchedLanguage = True
		printl("", self, "S")

	#===========================================================================
	# getServiceInterface
	#===========================================================================

	def getServiceInterface(self, iface):
		printl("", self, "S")
		service = self.session.nav.getCurrentService()  # self.service
		if service:
			attr = getattr(service, iface, None)
			if callable(attr):
				printl("", self, "C")
				return attr()

		printl("", self, "C")
		return None

	#===========================================================================
	#
	#===========================================================================
	def seekToMinute(self, minutes):
		"""Jump to an absolute minute of the media (the MinuteInput dialog).

		Works the same transcoding or not: the HLS playlist the server hands
		out covers the WHOLE media (VOD, with ENDLIST - checked on Emby 4.9 and
		Jellyfin 10.11), so hlsdemux can move inside it. What used to break the
		jump was the road, not the seek: see the comment below.
		"""
		printl("minutes: " + str(minutes), self, "S")

		if minutes is None:
			printl("cancelled", self, "C")
			return

		try:
			seconds = int(minutes) * 60
		except (TypeError, ValueError):
			printl("not a number, ignoring", self, "C")
			return

		if seconds < 0:
			seconds = 0

		# never past the end: the server would answer an empty stream and the
		# decoder would sit on a dead playlist
		duration = self.getMediaDuration()
		if duration and seconds >= duration:
			seconds = max(0, int(duration) - 10)
			printl("clamped to " + str(seconds) + "s (duration " + str(duration) + "s)", self, "D")

		# Straight to the seek, deliberately NOT through seekToStartPos(): that
		# one first asks the decoder where it is and gives up when it cannot
		# say - and whether it can turns out to depend on the image as much as
		# on the stream (measured on the DreamPlex side: the same box mute on
		# OpenATV 8.0, talking on 7.6). Here it stayed quiet, so the jump was
		# dropped without a word and nothing moved. Going straight removes the
		# dependency entirely. Its retry dance is for resuming at the START of
		# playback, not for a jump in the middle. doSeek() also pulls the clock
		# to the target, so the reports follow immediately.
		self.resumeStamp = None
		self.doSeek(seconds * 90000)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def seekManual(self):
		printl("", self, "S")

		self.session.openWithCallback(self.seekToMinute, MinuteInput)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getPlayLength(self):
		printl("", self, "S")

		length = self.seek.getLength()

		printl("", self, "C")
		return length

	#===========================================================================
	#
	#===========================================================================
	def getPlayPosition(self):
		printl("", self, "S")

		try:
			position = self.seek.getPlayPosition()
		except:
			return None

		printl("", self, "C")
		return position

	#===========================================================================
	#
	#===========================================================================
	def buildPosterData(self):
		printl("", self, "S")

		image_prefix = Singleton().getBackendInstance().getImagePrefix()
		self.poster_postfix = "_poster_" + self.width + "x" + self.height + "_v2.jpg"

		# Honour the same picture-cache convention as the list (DP_View): with
		# the cache OFF the list writes the CURRENT item's poster to a fixed
		# "temp" file in the log folder while browsing. Reusing that exact file
		# means the player does NOT re-download the poster at playback time - a
		# re-download while a transcode saturates the link arrives truncated.
		if not config.plugins.dreamfin.usePicCache.value:
			mediaPath = config.plugins.dreamfin.logfolderpath.value
			posterId = "temp"
		else:
			mediaPath = config.plugins.dreamfin.mediafolderpath.value
			posterId = self.show_id if self.isShow else self.media_id

		self.whatPoster = mediaPath + image_prefix + "_" + posterId + self.poster_postfix

		printl("what poster: " + self.whatPoster, self, "D")

		printl("builded poster data: " + str(self.whatPoster), self, "D")

		# reuse the on-disk poster only if it is a COMPLETE image (the list may
		# have written it, or a previous play); a missing or truncated file
		# triggers a validated re-download
		reuse = False
		if fileExists(self.whatPoster):
			try:
				with open(self.whatPoster, "rb") as posterFile:
					reuse = isCompleteImage(posterFile.read())
			except Exception:
				reuse = False
		if not reuse:
			self.downloadPoster()

		if config.plugins.dreamfin.lcd4linux.value:
			self.preparePosterForExternalUsage()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def downloadPoster(self):
		printl("", self, "S")
		printl("self.width:" + str(self.width), self, "D")
		printl("self.height:" + str(self.height), self, "D")

		if self.isShow:
			download_url = self.selection[1]["art"]
		else:
			download_url = self.selection[1]["thumb"]

		if not download_url:
			printl("no posterdata in response, skipping ...", self, "D")
			printl("", self, "C")
			return

		download_url = download_url.replace(IMAGE_SIZE_PLACEHOLDER, '&maxWidth=' + self.width + '&maxHeight=' + self.height)
		printl("download url: " + download_url, self, "D")
		printl("what poster: " + self.whatPoster, self, "D")

		# A poster fetched WHILE a transcode saturates the link can arrive
		# truncated, and a half JPEG decodes with a grey bottom. Fetch a couple
		# of times, accept only a COMPLETE image, and write it atomically
		# (temp + rename) so whatPoster is never left as a partial file.
		for attempt in range(2):
			payload = self.plexInstance.doRequest(download_url)
			if payload and isCompleteImage(payload):
				tmpPath = self.whatPoster + ".part"
				try:
					with open(tmpPath, "wb") as local_file:
						local_file.write(payload)
					rename(tmpPath, self.whatPoster)
					printl("poster downloaded ok", self, "C")
					return
				except Exception as e:
					printl("download write error: " + str(e), self, "D")
			printl("poster download attempt %d incomplete/failed, retrying" % (attempt + 1), self, "W")

		# never leave a corrupt/partial poster behind: drop it so setPoster
		# renders no poster instead of a grey half-image
		try:
			if fileExists(self.whatPoster):
				remove(self.whatPoster)
		except Exception:
			pass

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def preparePosterForExternalUsage(self):
		printl("", self, "S")

		tempPath = config.plugins.dreamfin.logfolderpath.value
		self.tempPoster = tempPath + "dreamplex.jpg"

		from shutil import copy2
		try:
			copy2(self.whatPoster, self.tempPoster)
		except Exception as e:
			printl("error copy poster from '%s' to '%s' / '%s'" % (self.whatPoster, self.tempPoster, str(e)), self, "D")

		printl("", self, "C")
