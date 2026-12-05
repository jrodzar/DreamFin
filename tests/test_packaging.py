# -*- coding: utf-8 -*-
"""What the package asks opkg to install along with it.

Playback needs GStreamer's video sink (gstreamer1.0-plugin-dvbmediasink), and
the OpenATV 8.0.1 images for Zgemma HiSilicon receivers built after 31 October
2026 do not ship it. The package RECOMMENDS the sink and must not DEPEND on
it. Measured on a freshly flashed Zgemma H8.2H Plus (OpenATV 8.0.1,
2026-12-05), with a package of each kind:

- recommended, the feed's package lists loaded: opkg installs the sink with
  DreamFin, on a first install and on an upgrade from a version that did not
  recommend it;
- recommended, no package lists - a box has none after every boot, until
  "opkg update": DreamFin installs all the same, without the sink, and its
  player then says which package is missing;
- depended on, no package lists: opkg refuses to install DreamFin at all
  ("nothing provides gstreamer1.0-plugin-dvbmediasink").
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

	def test_it_recommends_the_gstreamer_video_sink(self):
		self.assertIn(SINK, _packages("Recommends"))

	def test_it_does_not_depend_on_it(self):
		for field in ("Depends", "Pre-Depends"):
			self.assertNotIn(SINK, _packages(field),
				"a hard dependency makes opkg refuse DreamFin on a box without the feed's package lists")


if __name__ == "__main__":
	unittest.main()
