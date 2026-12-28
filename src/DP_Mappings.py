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
#=================================
#IMPORT
#=================================
from enigma import eListboxPythonMultiContent, gFont, RT_HALIGN_LEFT, RT_VALIGN_CENTER

from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.config import config
from Components.Pixmap import Pixmap
from Components.Label import Label

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from .__common__ import printl2 as printl, checkXmlFile, getXmlContent, writeXmlContent
from .__init__ import _  # _ is translation

from .DP_PathSelector import DPS_PathSelector
from .DP_ViewFactory import getGuiElements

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
		etree = None
		raise Exception
		#printl2("something weng wrong during xml parsing" + str(e), self, "E")


#===============================================================================
#
#===============================================================================
class DPS_Mappings(Screen):

	remotePath = None
	localPath = None

	def __init__(self, session, serverID, serverpaths):
		printl("", self, "S")

		Screen.__init__(self, session)
		self["actions"] = ActionMap(["ColorActions", "SetupActions"],
		{
		"cancel": self.cancel,
		"red": self.redKey,
		"green": self.greenKey,
		}, -1)

		self.guiElements = getGuiElements()
		self.serverpaths = serverpaths
		self.choice = None

		self.location = config.plugins.dreamfin.configfolderpath.value + "mountMappings"

		checkXmlFile(self.location)

		tree = getXmlContent(self.location)

		if tree is not None:
			self["content"] = DPS_MappingsEntryList([], serverID, tree)
			self.updateList()
			self.error = False
		else:
			self.error = True

		self["Title"] = Label(_("Mappings"))

		self["btn_red"] = Pixmap()
		self["btn_redText"] = Label()

		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label()

		self.onShown.append(self.finishLayout)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def finishLayout(self):
		printl("", self, "S")

		self["btn_red"].instance.setPixmapFromFile(self.guiElements["key_red"])
		self["btn_redText"].setText(_("Delete Entry"))

		self["btn_green"].instance.setPixmapFromFile(self.guiElements["key_green"])
		self["btn_greenText"].setText(_("Add Entry"))

		if self.error:
			self.session.open(MessageBox, _("Something went wrong while opening mappings xml!"), MessageBox.TYPE_INFO)
			self.close()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def updateList(self):
		printl("", self, "S")

		self["content"].buildList()

		printl("", self, "C")

	#===================================================================
	#
	#===================================================================
	def cancel(self):
		printl("", self, "S")

		self.close(False, self.session)

		printl("", self, "C")

	#===================================================================
	#
	#===================================================================
	def greenKey(self):
		printl("", self, "S")

		self.choice = None
		indexCount = 0
		functionList = []
		for serverpaths in self.serverpaths:
			functionList.append((serverpaths, serverpaths, indexCount, ))
			indexCount += 1

		if functionList:
			self.session.openWithCallback(self.setSelectedRemotePath, ChoiceBox, title=_("Select folder"), list=functionList)
		else:
			# no folder of the server to pick from: the box would be empty and
			# only there to be left again, so the folder of the box comes first
			self.setSelectedRemotePath()
#		self.session.openWithCallback(self.setLocalPathCallback, DPS_PathSelector, "/", "mapping")

		printl("", self, "C")

	#===================================================================
	#
	#===================================================================

	def setSelectedRemotePath(self, choice=None):
		printl("", self, "S")

		if choice:
			self.choice = choice[1]
		self.session.openWithCallback(self.setLocalPathCallback, DPS_PathSelector, "/", "mapping")

		printl("", self, "C")

	#===================================================================
	#
	#===================================================================

	def setLocalPathCallback(self, callback=None, myType=None):
		printl("", self, "S")
		printl("myType: " + str(myType), self, "S")
		printl("choice: " + str(self.choice), self, "S")

		if callback is not None and len(callback):
			printl("localPath: " + str(callback), self, "D")
			self.localPath = str(callback)
			if self.choice:
				self.setRemotePathCallback(self.choice)
			else:
				# the field starts empty. It used to start with three examples in
				# it, as its text: they had to be deleted before the path could be
				# typed, and accepted as they were they became the mapping
				self.session.openWithCallback(self.setRemotePathCallback, VirtualKeyBoard, title=(_("Enter your remote path segment here:")), text="")
		else:
			self.session.open(MessageBox, _("Adding new mapping was not completed"), MessageBox.TYPE_INFO)
			self.close()

	#===================================================================
	#
	#===================================================================
	def setRemotePathCallback(self, callback=None):
		printl("", self, "S")

		if callback is not None and len(callback):
			printl("remotePath: " + str(callback), self, "D")
			self.remotePath = str(callback)

			if not self["content"].addNewMapping(self.remotePath, self.localPath):
				# the file stopped being readable while this screen was open
				self.session.open(MessageBox, _("Something went wrong while opening mappings xml!"), MessageBox.TYPE_INFO)
		else:
			self.session.open(MessageBox, _("Adding new mapping was not completed"), MessageBox.TYPE_INFO)

		self.close()
		printl("", self, "C")

	#===================================================================
	#
	#===================================================================
	def redKey(self):
		printl("", self, "S")

		content = self["content"].getCurrent()
		if content is not None:
			currentId = content[1][7]
			printl("currentId: " + str(currentId), self, "D")

			if not self["content"].deleteSelectedMapping(currentId):
				# the file stopped being readable while this screen was open
				self.session.open(MessageBox, _("Something went wrong while opening mappings xml!"), MessageBox.TYPE_INFO)
		self.close()

		printl("", self, "C")

#===============================================================================
#
#===============================================================================


class DPS_MappingsEntryList(MenuList):

	lastMappingId = 0  # the id of the last row that buildList() made
	location = None

	def __init__(self, menuList, serverID, tree, enableWrapAround=True):
		printl("", self, "S")
		self.serverID = serverID
		self.tree = tree
		MenuList.__init__(self, menuList, enableWrapAround, eListboxPythonMultiContent)
		self.l.setFont(0, gFont("Regular", 20))
		self.l.setFont(1, gFont("Regular", 18))

		self.location = config.plugins.dreamfin.configfolderpath.value + "mountMappings"

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def postWidgetCreate(self, instance):
		printl("", self, "S")

		MenuList.postWidgetCreate(self, instance)
		instance.setItemHeight(20)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def buildList(self):
		printl("", self, "S")

		self.list = []

		printl("serverID: " + str(self.serverID), self, "D")
		for server in self.tree.findall("server"):
			printl("servername: " + str(server.get('id')), self, "D")
			if str(server.get('id')) == str(self.serverID):

				for mapping in server.findall('mapping'):
					self.lastMappingId = mapping.attrib.get("id")
					remotePathPart = mapping.attrib.get("remotePathPart")
					localPathPart = mapping.attrib.get("localPathPart")
					printl("self.lastMappingId: " + str(self.lastMappingId), self, "D")
					printl("remotePathPart: " + str(remotePathPart), self, "D")
					printl("localPathPart: " + str(localPathPart), self, "D")

					res = [mapping]
					res.append((eListboxPythonMultiContent.TYPE_TEXT, 5, 0, 200, 20, 1, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(self.lastMappingId)))
					res.append((eListboxPythonMultiContent.TYPE_TEXT, 50, 0, 300, 20, 1, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(localPathPart)))
					res.append((eListboxPythonMultiContent.TYPE_TEXT, 355, 0, 300, 20, 1, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(remotePathPart)))
					self.list.append(res)

		self.l.setList(self.list)
		self.moveToIndex(0)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def deleteSelectedMapping(self, mappingId):
		printl("", self, "S")
		tree = getXmlContent(self.location)
		if tree is None:
			# the file was readable when the screen opened and is not any
			# more: nothing is looked up in it and it is left as it is
			printl("the mappings file cannot be read, leaving it as it is", self, "E")
			printl("", self, "C")
			return False

		printl("serverID: " + str(self.serverID), self, "D")
		for server in tree.findall("server"):
			printl("servername: " + str(server.get('id')), self, "D")
			if str(server.get('id')) == str(self.serverID):

				for mapping in server.findall('mapping'):
					printl("mapping: " + str(mapping.get('id')), self, "D")
					if str(mapping.get('id')) == str(mappingId):
						server.remove(mapping)
						writeXmlContent(tree, self.location)
		printl("", self, "C")
		return True

	#===========================================================================
	#
	#===========================================================================
	def nextMappingId(self, server):
		printl("", self, "S")

		highest = 0
		for mapping in server.findall("mapping"):
			try:
				highest = max(highest, int(mapping.get("id")))
			except (TypeError, ValueError):
				# no id, or one written by hand that is not a number
				pass

		printl("", self, "C")
		return highest + 1

	#===========================================================================
	#
	#===========================================================================
	def addNewMapping(self, remotePath, localPath):
		printl("", self, "S")

		tree = getXmlContent(self.location)
		if tree is None:
			# the file was readable when the screen opened and is not any
			# more: nothing is added and it is left as it is
			printl("the mappings file cannot be read, leaving it as it is", self, "E")
			printl("", self, "C")
			return False

		printl("remotePath: " + str(remotePath), self, "D")
		printl("localPath: " + str(localPath), self, "D")

		existingServer = False

		for server in tree.findall("server"):
			printl("servername: " + str(server.get('id')), self, "D")
			if str(server.get('id')) == str(self.serverID):
				existingServer = True

				# one more than the highest id this server has in the file. It
				# used to be one more than the last id a list on screen had
				# shown, and "use for Mapping" adds without showing a list:
				# each of its mappings got the id 1, and RED deletes by id
				newId = self.nextMappingId(server)
				printl("newId: " + str(newId), self, "D")

				# the paths go in as attributes of a <mapping> element, so the
				# XML writer escapes whatever they hold. They used to be glued
				# into the element's NAME, which is written out untouched: one
				# & " or < in a path and the file never parsed again
				mapping = etree.Element("mapping")
				mapping.set("id", str(newId))
				mapping.set("remotePathPart", remotePath)
				mapping.set("localPathPart", localPath)
				server.append(mapping)
				writeXmlContent(tree, self.location)

		if not existingServer:  # this server has no node in the xml
			printl("expanding server list", self, "D")
			newServer = etree.Element("server")
			newServer.set("id", str(self.serverID))
			tree.append(newServer)
			writeXmlContent(tree, self.location)

			# now lets go through the xml again to add the mapping to the server
			printl("", self, "C")
			return self.addNewMapping(remotePath, localPath)

		printl("", self, "C")
		return True
