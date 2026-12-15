"""Start the AI tools in a terminal from the Mac App Store (App Sandbox) build.

App Sandbox lets the app neither run a terminal's AppleScript nor hand Terminal a script it
wrote (Gatekeeper refuses a ``.command`` file a sandboxed app made: it is quarantined). The
way Apple gives sandboxed apps is ``NSUserUnixTask``: it runs a script the student put in the
app's ``~/Library/Application Scripts/<bundle id>`` folder, outside the sandbox. The app can
read that folder but never write it; the student allows it once, in an ``NSOpenPanel`` the app
opens on that folder (``choose_and_install``) as a permission request: **Allow** grants write
access to the folder for that moment, and the app writes the script.

The script (``script_text``) is the app's own, generated from ``ai_launcher.TOOLS``, and does
only this: ``tools`` lists where the four AI tools are (the student's login shell, then the
usual install folders), and ``open`` starts one of them, in one of the terminals in
``TERMINAL_BUNDLES``, in a folder that exists, with the same ``.command`` file and resume
fallback as the direct build. It reports on standard output (``bbsync-ai <status>``), because
``NSUserUnixTask`` does not pass on the exit status. It takes the tool and terminal as names
it checks against its own list, so nothing the app sends is run as code.

An installed script that differs from ``script_text`` (an older app) counts as missing: the
card asks for the same one-time setup again.
"""

from __future__ import annotations

import enum
import functools
import hashlib
import logging
import os
import shlex
import threading
from dataclasses import dataclass
from pathlib import Path

from blackboard_sync.i18n import tr

log = logging.getLogger(__name__)

HELPER_NAME = "Blackboard Sync AI Launcher.sh"
OPEN = "/usr/bin/open"
RUN_TIMEOUT = 15.0  # seconds: a login shell (up to 3 s) and ``open``
LOGIN_SHELL_SECONDS = 3

# The terminals the script drives (``ai_launcher.TERMINALS`` keys), by bundle identifier, so
# ``open -b`` finds them wherever they are installed.
TERMINAL_BUNDLES = {
    "terminal": "com.apple.Terminal",
    "iterm2": "com.googlecode.iterm2",
    "ghostty": "com.mitchellh.ghostty",
    "wezterm": "com.github.wez.wezterm",
    "kitty": "net.kovidgoyal.kitty",
    "alacritty": "org.alacritty",
}

T_ALLOW_PROMPT = tr("Allow")
T_ALLOW_MESSAGE = tr("Allow Blackboard Sync to start AI tools in your terminal. You only do this once.")


class State(enum.Enum):
    READY = "ready"
    MISSING = "missing"  # or out of date


@dataclass(frozen=True)
class Run:
    """What the script printed; ``status`` is the word after ``bbsync-ai`` on its last such line."""

    status: str = ""
    detail: str = ""  # the rest of that line
    lines: tuple[str, ...] = ()  # every line of standard output
    error: str = ""  # the task did not run, or printed no status


# -- the script ------------------------------------------------------------------------------------

def _zsh_words(words: tuple[str, ...]) -> str:
    return " ".join(shlex.quote(word) for word in words)


def _body(open_program: str = OPEN) -> str:
    from blackboard_sync import ai_launcher

    names = " ".join(ai_launcher.TOOLS)
    dirs = " ".join(path if path.startswith("/") else "~/" + shlex.quote(path[2:])
                    for path in ai_launcher.MACOS_DIRS)
    tool_cases = "\n".join(
        f"    {key}) resume_args=({_zsh_words(tool.resume)}); fresh_args=({_zsh_words(tool.fresh)}) ;;"
        for key, tool in ai_launcher.TOOLS.items())
    bundle_cases = "\n".join(f"    {key}) bundle={value} ;;" for key, value in TERMINAL_BUNDLES.items())
    terminals = ", ".join(ai_launcher.TERMINALS[key].name for key in TERMINAL_BUNDLES)
    tools = ", ".join(tool.name for tool in ai_launcher.TOOLS.values())
    return f"""\
#
# Blackboard Sync from the Mac App Store runs this file when you click an AI tool on its
# "AI study session" card. It opens your terminal in your course folder and starts the tool
# there, as you would by hand. It does nothing else: it only starts {tools}
# ({names}), only in {terminals}.
# Delete this file to stop it; Blackboard Sync then asks before installing it again.
emulate zsh
setopt no_unset

shell_out=""
open={shlex.quote(open_program)}

shell_lookup() {{  # what the login shell finds for these names (Blackboard Sync's own list)
  local shell=${{SHELL:-/bin/zsh}}
  [[ $shell == /* ]] || shell=/bin/zsh
  shell_out=$("$shell" -lic "command -v $*" </dev/null 2>/dev/null & local pid=$!
    {{ sleep {LOGIN_SHELL_SECONDS}; kill $pid; }} >/dev/null 2>&1 &
    wait $pid)
}}

tool_program() {{  # the program for $1: from the login shell, else the usual install folders
  local name=$1 line dir
  for line in ${{(f)shell_out}}; do
    if [[ $line == /* && ${{line:t}} == $name && -f $line && -x $line ]]; then
      print -r -- $line; return 0
    fi
  done
  for dir in {dirs} ~/.nvm/versions/node/*/bin(N/nOn); do
    if [[ -f $dir/$name && -x $dir/$name ]]; then
      print -r -- $dir/$name; return 0
    fi
  done
  return 1
}}

list_tools() {{
  local name program
  shell_lookup {names}
  for name in {names}; do
    program=$(tool_program $name) && print -r -- "tool $name $program"
  done
  print -r -- "bbsync-ai listed"
}}

open_session() {{  # terminal folder tool resume(0/1) notice
  local terminal=$1 folder=$2 name=$3 resume=$4 notice=$5 bundle program dir script
  local -a resume_args fresh_args
  case $terminal in
{bundle_cases}
    *) print -r -- "bbsync-ai refused terminal"; return 0 ;;
  esac
  case $name in
{tool_cases}
    *) print -r -- "bbsync-ai refused tool"; return 0 ;;
  esac
  if [[ ! -d $folder ]]; then print -r -- "bbsync-ai no-folder"; return 0; fi
  shell_lookup $name
  if ! program=$(tool_program $name); then print -r -- "bbsync-ai missing $name"; return 0; fi
  dir=$(/usr/bin/mktemp -d "${{${{TMPDIR:-/tmp}}%/}}/bbsync-ai.XXXXXX") || {{ print -r -- "bbsync-ai failed mktemp"; return 0; }}
  script=$dir/start.command
  local resume_words=${{(j: :)${{(@qq)resume_args}}}} fresh_words=${{(j: :)${{(@qq)fresh_args}}}}
  {{
    print -r -- '#!/bin/zsh -l'
    print -r -- "rm -rf -- ${{(qq)dir}}"
    print -r -- "export PATH=${{(qq)program:h}}:\\"\\$PATH\\""
    print -r -- "cd -- ${{(qq)folder}} || exit 1"
    if [[ $resume == 1 ]]; then
      print -r -- 'start=$SECONDS'
      print -r -- "${{(qq)program}} $resume_words"
      print -r -- 'rc=$?'
      print -r -- 'if [ "$rc" -ne 0 ] && [ $((SECONDS - start)) -lt {_fallback_seconds()} ]; then'
      print -r -- "  printf '%s\\\\n' ${{(qq)notice}}"
      print -r -- "  exec ${{(qq)program}} $fresh_words"
      print -r -- 'fi'
    else
      print -r -- "exec ${{(qq)program}} $fresh_words"
    fi
  }} > $script || {{ print -r -- "bbsync-ai failed write"; return 0; }}
  /bin/chmod 700 $script
  local -a shell_args=(/bin/zsh -ilc "exec ${{(qq)script}}")
  local result
  case $terminal in
    terminal|iterm2) result=$($open -b $bundle $script 2>&1) ;;
    ghostty) result=$($open -nb $bundle --args --working-directory=$folder -e $shell_args 2>&1) ;;
    wezterm) result=$($open -nb $bundle --args start --cwd $folder -- $shell_args 2>&1) ;;
    kitty) result=$($open -nb $bundle --args --directory $folder $shell_args 2>&1) ;;
    alacritty) result=$($open -nb $bundle --args --working-directory $folder -e $shell_args 2>&1) ;;
  esac
  if (( $? )); then
    /bin/rm -rf -- $dir
    print -r -- "bbsync-ai failed ${{${{result:-open}}//$'\n'/ }}"
    return 0
  fi
  print -r -- "bbsync-ai opened"
}}

case ${{1-}} in
  check) print -r -- "bbsync-ai ready" ;;
  tools) list_tools ;;
  open) shift; open_session "$@" ;;
  *) print -r -- "bbsync-ai refused command" ;;
esac
"""


def _fallback_seconds() -> int:
    from blackboard_sync import ai_launcher

    return ai_launcher.FALLBACK_SECONDS


def script_text(open_program: str = OPEN) -> str:
    """The helper the student installs; its first lines name its version (a digest of the rest)."""
    body = _body(open_program)
    version = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
    return f"#!/bin/zsh -f\n# Blackboard Sync AI launcher helper, version {version}\n{body}"


def parse_run(output: str) -> Run:
    lines = tuple(output.splitlines())
    for line in reversed(lines):
        if line.startswith("bbsync-ai "):
            status, _, detail = line.removeprefix("bbsync-ai ").partition(" ")
            return Run(status, detail, lines)
    return Run(lines=lines, error=output.strip()[-300:] or tr("The helper did not answer."))


def parse_tools(run: Run) -> dict[str, Path]:
    """``tool <key> <path>`` lines from ``tools``."""
    from blackboard_sync import ai_launcher

    found: dict[str, Path] = {}
    for line in run.lines:
        kind, _, rest = line.partition(" ")
        key, _, path = rest.partition(" ")
        if kind == "tool" and key in ai_launcher.TOOLS and path.startswith("/"):
            found.setdefault(key, Path(path))
    return found


# -- the folder and running ------------------------------------------------------------------------

def scripts_dir() -> Path | None:
    """``~/Library/Application Scripts/<bundle id>`` (macOS creates it for a sandboxed app)."""
    try:
        from Foundation import NSApplicationScriptsDirectory, NSFileManager, NSUserDomainMask

        url, _error = NSFileManager.defaultManager().URLForDirectory_inDomain_appropriateForURL_create_error_(
            NSApplicationScriptsDirectory, NSUserDomainMask, None, True, None)
    except Exception as exc:
        log.info("No Application Scripts folder: %s", exc)
        return None
    return None if url is None else Path(str(url.path()))


class Helper:
    """The installed script: whether it is there, installing it and running it.

    ``folder`` is the Application Scripts folder (``scripts_dir`` when None).
    """

    def __init__(self, folder: Path | None = None):
        self._folder = folder

    def folder(self) -> Path | None:
        return self._folder if self._folder is not None else scripts_dir()

    def path(self) -> Path | None:
        folder = self.folder()
        return None if folder is None else folder / HELPER_NAME

    def state(self) -> State:
        path = self.path()
        try:
            ready = (path is not None and os.access(path, os.X_OK)
                     and path.read_text(encoding="utf-8") == script_text())
        except (OSError, UnicodeDecodeError):
            ready = False
        return State.READY if ready else State.MISSING

    def install(self, folder: Path) -> str:
        """Write the script into ``folder`` (the one the student picked); "" or the error."""
        expected = self.folder()
        if expected is None or os.path.realpath(folder) != os.path.realpath(expected):
            return tr("Permission works only for the folder the window opened at. Click Set up, then Allow, "
                      "without changing the folder.")
        target = folder / HELPER_NAME
        try:
            temporary = folder / f".{HELPER_NAME}.tmp"
            temporary.write_text(script_text(), encoding="utf-8")
            os.chmod(temporary, 0o755)
            os.replace(temporary, target)
        except OSError as exc:
            log.warning("Could not install the AI helper: %s", exc)
            return tr("Could not install the helper: {error}").format(error=exc.strerror or exc)
        return ""

    def run(self, *args: str, timeout: float = RUN_TIMEOUT) -> Run:
        """Run the script with ``args`` through ``NSUserUnixTask``; call from a worker thread."""
        path = self.path()
        if path is None:
            return Run(error=tr("The helper is not installed."))
        try:
            from Foundation import NSURL, NSPipe, NSUserUnixTask

            task, error = NSUserUnixTask.alloc().initWithURL_error_(NSURL.fileURLWithPath_(str(path)), None)
            if task is None:
                return Run(error=str(error.localizedDescription()) if error is not None else "NSUserUnixTask")
            out = NSPipe.pipe()
            task.setStandardOutput_(out.fileHandleForWriting())
            task.setStandardError_(None)
            done = threading.Event()
            errors: list[object] = []

            def finished(task_error) -> None:
                errors.append(task_error)
                done.set()

            task.executeWithArguments_completionHandler_(list(args), finished)
            if not done.wait(timeout):
                return Run(error=tr("The helper did not answer."))
            out.fileHandleForWriting().closeFile()
            data = bytes(out.fileHandleForReading().readDataToEndOfFile())
        except Exception as exc:
            log.warning("Could not run the AI helper: %s", exc)
            return Run(error=str(exc))
        result = parse_run(data.decode("utf-8", "replace"))
        if result.error and errors and errors[0] is not None:
            return Run(lines=result.lines, error=str(errors[0].localizedDescription()))
        return result


HELPER = Helper()


def detect_terminals() -> dict[str, Path | None]:
    """The terminals in ``TERMINAL_BUNDLES`` Launch Services knows (allowed in App Sandbox)."""
    found: dict[str, Path | None] = {key: None for key in TERMINAL_BUNDLES}
    try:
        from AppKit import NSWorkspace

        workspace = NSWorkspace.sharedWorkspace()
        for key, bundle in TERMINAL_BUNDLES.items():
            url = workspace.URLForApplicationWithBundleIdentifier_(bundle)
            if url is not None:
                found[key] = Path(str(url.path()))
    except Exception as exc:
        log.info("Could not look for terminals: %s", exc)
    if found["terminal"] is None:  # part of macOS
        found["terminal"] = Path("/System/Applications/Utilities/Terminal.app")
    return found


def _keep_in_folder(panel, url, folder: Path) -> None:
    """Bring the permission panel back to ``folder`` when it shows another one."""
    if url is None or os.path.realpath(str(url.path())) == os.path.realpath(folder):
        return
    from Foundation import NSURL

    panel.setDirectoryURL_(NSURL.fileURLWithPath_isDirectory_(str(folder), True))


@functools.cache  # an Objective-C class can be defined only once
def _panel_delegate_class():
    from Foundation import NSObject

    class BlackboardSyncHelperPanelDelegate(NSObject):
        def panel_didChangeToDirectoryURL_(self, panel, url):
            _keep_in_folder(panel, url, self.folder)

    return BlackboardSyncHelperPanelDelegate


def choose_and_install(helper: Helper = HELPER) -> str | None:
    """The one-time permission: an ``NSOpenPanel`` on the Application Scripts folder, then the install.

    Main thread only. None when the student cancelled, "" when installed, else what went wrong.
    """
    from AppKit import NSApplication, NSModalResponseOK, NSOpenPanel
    from Foundation import NSURL

    folder = helper.folder()
    if folder is None:
        return tr("Could not find the folder for the helper.")
    panel = NSOpenPanel.openPanel()
    panel.setCanChooseDirectories_(True)
    panel.setCanChooseFiles_(False)
    panel.setCanCreateDirectories_(False)
    panel.setAllowsMultipleSelection_(False)
    panel.setDirectoryURL_(NSURL.fileURLWithPath_isDirectory_(str(folder), True))
    panel.setPrompt_(T_ALLOW_PROMPT)
    panel.setMessage_(T_ALLOW_MESSAGE)
    delegate = _panel_delegate_class().alloc().init()  # the panel does not retain it
    delegate.folder = folder
    panel.setDelegate_(delegate)
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    if panel.runModal() != NSModalResponseOK or panel.URL() is None:
        return None
    url = panel.URL()
    started = bool(url.startAccessingSecurityScopedResource())
    try:
        return helper.install(Path(str(url.path())))
    finally:
        if started:
            url.stopAccessingSecurityScopedResource()
