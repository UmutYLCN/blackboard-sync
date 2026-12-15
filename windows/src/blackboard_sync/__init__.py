"""Mirror Blackboard Learn Ultra course content into local folders."""

import sys

WINDOWS_VERSION = "2.0.1"
WINDOWS_DISPLAY_NAME = "Course Sync"
APP_DISPLAY_NAME = WINDOWS_DISPLAY_NAME if sys.platform == "win32" else "Blackboard Sync"
# The macOS packaging scripts read this literal for their bundle version.
__version__ = "2.0.0"
if sys.platform == "win32":
    __version__ = WINDOWS_VERSION
