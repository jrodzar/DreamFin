# -*- coding: utf-8 -*-
"""What the package asks opkg to install along with it: nothing.

Playback needs GStreamer's video sink (gstreamer1.0-plugin-dvbmediasink), and
the OpenATV 8.0.1 images for Zgemma HiSilicon receivers built after 31 October
2026 do not ship it. 0.1.25 made the package RECOMMEND the sink, and that had
to go: a recommendation can stop DreamFin itself from installing. Measured on
a freshly flashed Zgemma H8.2H Plus without the sink (OpenATV 8.0.1, opkg
0.10.0, 2026-12-05), with a test package of each kind:

- recommended, the feed's package lists loaded and the feed answering: opkg
  installs the sink with the plugin, on a first install and on an upgrade;
- recommended, no package lists - a box has none after every boot, until
  "opkg update": the plugin installs, without the sink;
- recommended, the lists loaded, and the sink cannot be downloaded - the feed
  does not answer, or the lists are older than the feed and name an .ipk
  that is no longer there: "opkg install" fails (exit 255) and the plugin is
  neither installed nor upgraded. Measured by DreamPlex, with this same line
  in their package;
- depended on, no package lists: opkg refuses the plugin ("nothing provides
  gstreamer1.0-plugin-dvbmediasink").

So the package names no other package, and installing DreamFin never hangs on
a download. The player says which package is missing
(tests/test_plugin_error.py) and the README says how to install it.
"""
from __future__ import absolute_import

import io
import os
import re
import unittest

CONTROL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CONTROL", "control")
SINK = "gstreamer1.0-plugin-dvbmediasink"


def _packages(field):
	"""The package names a field of the control file lists, without their
	version constraints."""
	with io.open(CONTROL, "r", encoding="utf-8") as handle:
		lines = handle.read().splitlines()
	names = []
	for line in lines:
		if line.lower().startswith(field.lower() + ":"):
			for item in line.split(":", 1)[1].split(","):
				name = re.sub(r"\(.*?\)", "", item).strip()
				if name:
					names.append(name)
	return names


class TestWhatThePackageAsksFor(unittest.TestCase):

	def test_the_control_file_is_read(self):
		"""Without this the cases below would pass on a control file that was
		not read at all (DreamPlex's point)."""
		self.assertEqual(_packages("Package"), ["enigma2-plugin-extensions-dreamfin"])

	def test_it_does_not_recommend_the_gstreamer_video_sink(self):
		self.assertNotIn(SINK, _packages("Recommends"),
			"with the feed's lists loaded and the sink not downloadable, opkg then refuses DreamFin itself")

	def test_it_does_not_depend_on_it(self):
		for field in ("Depends", "Pre-Depends"):
			self.assertNotIn(SINK, _packages(field),
				"a hard dependency makes opkg refuse DreamFin on a box without the feed's package lists")

	def test_installing_it_needs_no_other_package(self):
		"""Whatever opkg would have to fetch first can fail to download, and
		takes DreamFin down with it."""
		for field in ("Depends", "Pre-Depends", "Recommends"):
			self.assertEqual(_packages(field), [], "%s is not empty" % field)


if __name__ == "__main__":
	unittest.main()
