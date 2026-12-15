"""Discover the current term's courses and mirror their content locally."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import tempfile
import time
import unicodedata
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path, PurePosixPath
from typing import Container
from urllib.parse import urlencode

import requests

from blackboard_sync import APP_DISPLAY_NAME
from blackboard_sync.api import PARTIAL_PREFIX, PARTIAL_SUFFIX, BlackboardClient, PartialTransfer, is_media
from blackboard_sync.announcements import metadata as announcement_metadata
from blackboard_sync.config import Config
from blackboard_sync.deadlines import column_deadline
from blackboard_sync.errors import AlreadyRunning, ApiError, LoginRequired, SkippedMedia, human_size
from blackboard_sync.htmltext import body_text, find_embedded_files
from blackboard_sync.i18n import tr
from blackboard_sync.notepdf import render_pdf
from blackboard_sync.notes import (
    announcement_date,
    handler_id,
    needs_note,
    render_announcement_note,
    render_item_note,
)
from blackboard_sync.paths import (
    append_suffix,
    course_code_and_title,
    course_folder_name,
    ensure_extension,
    fit_windows_folder,
    fit_windows_path,
    fold_course_key,
    join_rel,
    legacy_course_folder_name,
    legacy_macos_name,
    markdown_twin,
    note_name,
    numbered_variant,
    sanitize_name,
)
from blackboard_sync.report import UNAVAILABLE_STATUSES, CourseReport, SyncReport
from blackboard_sync.state import State, intact, untouched
from blackboard_sync.system import is_windows, mark_of_the_web, set_hidden, try_lock

log = logging.getLogger(__name__)

FOLDER_HANDLERS = {"resource/x-bb-folder", "resource/x-bb-lesson", "resource/x-bb-module-page"}
# Items that can never carry attachments; skip the extra request.
NO_ATTACHMENT_HANDLERS = {"resource/x-bb-externallink", "resource/x-bb-courselink"}
LEAF_HANDLERS = {"resource/x-bb-file", "resource/x-bb-document", "resource/x-bb-externallink"}
# Ultra stores a document's text and files in one hidden child of that name.
ULTRA_BODY_TITLE = "ultraDocumentBody"
NO_ATTACHMENTS_MESSAGE = "does not support file attachments"
NO_TERM = "No term"
# Availability values that mean closed, on a membership, a course or a term.
CLOSED = ("No", "Disabled")
# Courses usually open a little before the term officially starts.
TERM_LEAD_TIME = timedelta(days=30)
# One failing file or request must not stop the rest of the sync: it becomes a warning.
ITEM_ERRORS = (OSError, requests.RequestException)
# The seasons of one semester in Turkish, English and Arabic: "2025-2026 Bahar" and
# "2025-2026 Spring" are the same semester when Blackboard returns them as two term records.
# Used only to recognise such a pair and to tell which of two named terms is newer; a term
# keeps the name the school gave it. Keys are written as ``_fold`` leaves them.
SEASONS = {
    "güz": "fall", "fall": "fall", "autumn": "fall",
    "bahar": "spring", "spring": "spring",
    "yaz": "summer", "summer": "summer",
}
# Semesters named by their place in the academic year ("1448 First Semester",
# "الفصل الدراسي الأول 1448", "Semester 1 2026"): the year in such a name is the academic year itself.
ORDINAL_SEASONS = {
    "first semester": "fall", "1st semester": "fall", "semester 1": "fall",
    "second semester": "spring", "2nd semester": "spring", "semester 2": "spring",
    "summer semester": "summer",
    "الفصل الدراسي الأول": "fall", "الفصل الأول": "fall", "الفصل الدراسي الاول": "fall", "الفصل الاول": "fall",
    "الفصل الدراسي الثاني": "spring", "الفصل الثاني": "spring",
    "الفصل الدراسي الصيفي": "summer", "الفصل الصيفي": "summer",
}
SEASON_ORDER = {"fall": 0, "spring": 1, "summer": 2}
_SEASON = "|".join(
    re.escape(word).replace(r"\ ", r"\s+") for word in sorted({**SEASONS, **ORDINAL_SEASONS}, key=len, reverse=True)
)
# "2026-2027", "2026/27", "1448" or "1448 هـ".
_YEARS = r"(?P<year>\d{4})(?:\s*[-–/]\s*(?P<next>\d{4}|\d{2}))?(?:\s*هـ)?"
# Words a full official name puts between the years and the season ("2026-2027 Eğitim-Öğretim Yılı Güz Dönemi").
_YEAR_WORDS = r"(?:(?:eğitim\s*[-–]?\s*öğretim|akademik|öğretim)\s+yili?|academic\s+year)"
_SUFFIX = r"(?:\s+(?:dönemi|dönem|yariyili|yariyil|okulu|term|semester|school))?"
_SEP = r"\s*[-–:,]?\s*"
# A term's name, as ``_fold`` leaves it: the years first ("2026-2027 Güz", "1448 First Semester")
# or the season first ("Fall 2026", "الفصل الدراسي الأول 1448").
ACADEMIC_TERMS = (
    re.compile(rf"{_YEARS}{_SEP}(?:{_YEAR_WORDS}{_SEP})?(?P<season>{_SEASON}){_SUFFIX}"),
    re.compile(rf"(?P<season>{_SEASON}){_SUFFIX}{_SEP}(?:{_YEAR_WORDS}{_SEP})?{_YEARS}"),
)
# The age of a term nothing dates: older than any real term.
UNDATED = datetime.min.replace(tzinfo=timezone.utc)
# Undated terms whose newest courses were created this close together are one semester's.
UNDATED_COHORT = timedelta(days=45)


@dataclass
class Course:
    id: str  # Blackboard primary key, e.g. "_13004_1"
    course_id: str  # e.g. "CSE303-1"
    name: str
    term_id: str | None
    term_name: str
    rel_dir: str  # "<term>/<code> <title>" relative to the destination
    code: str
    created: str | None = None
    # Where versions with ASCII-only course codes put this course, when that differs.
    legacy_rel_dir: str = ""
    # The course this one is the merged (cross-listed) parent of, for this student.
    child_id: str | None = None
    modified: str | None = None


@dataclass
class Term:
    id: str | None
    name: str
    start: datetime | None = None
    end: datetime | None = None
    courses: list[Course] = field(default_factory=list)
    # Every Blackboard id and name this term goes by: the records of one semester
    # under two names are merged into one term (``merge_term_aliases``).
    ids: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    folder: str = ""  # the term's folder in the destination, e.g. "2026-2027 Güz" or "Fall 2026"

    def __post_init__(self):
        self.ids = self.ids or ([self.id] if self.id else [])
        self.names = self.names or [self.name]


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _parse_http_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _apply_mtime(path: Path, when: datetime | None, *, only_if_dir: bool = False) -> None:
    """Set ``path``'s modification time to ``when``; best effort, never raises."""
    if when is None:
        return
    try:
        ts = when.timestamp()
        if ts <= 0:
            return
        if only_if_dir:
            if not path.is_dir():
                return
            if abs(path.stat().st_mtime - ts) < 1:
                return
        os.utime(path, (ts, ts))
    except (OSError, OverflowError, ValueError) as exc:
        log.debug("Could not set modification time on %s: %s", path, exc)


def term_dates(term: dict | None) -> tuple[datetime | None, datetime | None]:
    duration = ((term or {}).get("availability") or {}).get("duration") or {}
    if duration.get("type") not in (None, "DateRange"):
        return None, None
    return parse_time(duration.get("start")), parse_time(duration.get("end"))


_ONE_I = str.maketrans({"İ": "i", "I": "i", "ı": "i"})


def _fold(text: str) -> str:
    """Lower case for matching term names; Turkish and English i's (İ I ı i) are one letter."""
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", text.translate(_ONE_I).casefold()).strip()


def _match_term_name(name: str, whole: bool) -> re.Match | None:
    """The year and season in a term's name: its whole name, or else (``whole`` False) whole words in it."""
    text = _fold(name)
    for pattern in ACADEMIC_TERMS:
        match = pattern.fullmatch(text) if whole else re.search(rf"(?<!\w)(?:{pattern.pattern})(?!\w)", text)
        if match:
            nxt = match.group("next")
            if nxt and len(nxt) == 2 and int(nxt) != (int(match.group("year")) + 1) % 100:
                continue  # "2026-01" is not an academic year
            return match
    return None


def _season_of(match: re.Match) -> tuple[str, bool]:
    """(season, ordinal) of the season words in ``match``; ordinal names count the academic year."""
    words = re.sub(r"\s+", " ", match.group("season"))
    if words in ORDINAL_SEASONS:
        return ORDINAL_SEASONS[words], True
    return SEASONS[words], False


def academic_term(name: str) -> tuple[str, str, str] | None:
    """The academic year and semester a term's whole name gives; else None.

    ("2025", "2026", "spring") for "2025-2026 Spring", "2025/2026 Bahar Dönemi" and
    "2025-2026 Eğitim-Öğretim Yılı Bahar Dönemi"; ("1448", "", "fall") for "1448 First Semester"
    and "الفصل الدراسي الأول 1448"; ("2026", "", "fall") for "Fall 2026".
    Only for telling whether two term records are the same semester; it never names a folder.
    """
    match = _match_term_name(name, whole=True)
    if not match:
        return None
    nxt = match.group("next") or ""
    if len(nxt) == 2:
        nxt = match.group("year")[:2] + nxt
    return match.group("year"), nxt, _season_of(match)[0]


def academic_order(name: str) -> tuple[int, int] | None:
    """(academic year, semester) a term's name gives anywhere in it, for telling which is newer.

    "2026-2027 Güz", "Fall 2026" and "2026FA - Fall 2026" give (2026, 0); "Spring 2027" gives
    (2026, 1), its academic year starting in the fall before; "1448 Second Semester" gives
    (1448, 1). None when the name holds no year with a season.
    """
    match = _match_term_name(name, whole=False)
    if not match:
        return None
    season, ordinal = _season_of(match)
    year = int(match.group("year"))
    if not (match.group("next") or ordinal or season == "fall"):
        year -= 1
    return year, SEASON_ORDER[season]


def _dates_overlap(a: Term, b: Term) -> bool:
    if a.start and a.end and b.start and b.end:
        return a.start <= b.end and b.start <= a.end
    return True


def merge_term_aliases(terms: list[Term]) -> list[Term]:
    """Merge the records of one semester that Blackboard returns under two names.

    Two records are one term only when their names give the same academic year
    and semester ("2025-2026 Bahar" and "2025-2026 Spring") and their dates, when
    both have them, overlap (the copies of one semester start on the same day).
    Other terms are never merged, whatever their names. Names are kept as the
    school wrote them: the merged term takes the name and id of the record holding
    most of its courses (the first listed on a tie), and a term with one record
    keeps its own name, in whatever language.
    """
    groups: list[list[Term]] = []
    for term in terms:
        key = academic_term(term.name) if term.id else None
        group = next((g for g in groups if key and g[0].id and academic_term(g[0].name) == key
                      and all(_dates_overlap(m, term) for m in g)), None)
        if group is None:
            groups.append([term])
        else:
            group.append(term)
    merged: list[Term] = []
    for group in groups:
        if len(group) == 1:
            merged.append(group[0])
            continue
        main = max(group, key=lambda t: len(t.courses))  # max keeps the first on a tie
        records = [main, *(t for t in group if t is not main)]
        log.info("Terms %s are one term: %s", ", ".join(f"{t.id} ({t.name})" for t in records), main.name)
        term = Term(
            main.id,
            main.name,
            min((t.start for t in group if t.start), default=None),
            max((t.end for t in group if t.end), default=None),
            courses=[c for t in records for c in t.courses],
            ids=[t.id for t in records],
            names=[t.name for t in records],
        )
        for course in term.courses:
            course.term_id, course.term_name = term.id, term.name
        merged.append(term)
    return merged


def in_date_range(term: Term, now: datetime) -> bool:
    """The term's dates contain today (it opens a month early)."""
    return bool(term.id and term.start and term.end and term.start - TERM_LEAD_TIME <= now <= term.end)


def has_stale_dates(term: Term) -> bool:
    """The term ended before any of its courses was created: dates left from the year it was copied from."""
    created = [stamp for stamp in (parse_time(c.created) for c in term.courses) if stamp]
    return bool(term.end and created and min(created) > term.end)


def term_start(term: Term) -> datetime | None:
    """The start date the term is dated by: None when it has none or its dates are stale."""
    return None if has_stale_dates(term) else term.start


def term_age(term: Term) -> datetime:
    """When the term started, or else when its newest course was created (``UNDATED`` if neither is known)."""
    return term_start(term) or max((parse_time(c.created) or UNDATED for c in term.courses), default=UNDATED)


def _dated_current(dated: list[Term], now: datetime) -> tuple[list[Term], list[Term]]:
    """(the most recent group, the other terms running beside it) among terms with dates.

    The group is the term(s) that started most recently, or the first upcoming one
    before any has started. Once it has ended, a term starting within a month takes
    over early. Running beside it: every other term that has started and not ended
    (a year-long term beside a semester, a full term beside an 8-week block); while
    the group itself is still to start, also those starting within a month.
    """
    if not dated:
        return [], []
    started = [t for t in dated if t.start <= now]
    if started:
        latest = max(t.start for t in started)
        group = [t for t in started if t.start == latest]
        soon = [t for t in dated if now < t.start <= now + TERM_LEAD_TIME]
        if soon and all(t.end and t.end < now for t in group):
            group = [t for t in soon if t.start == min(s.start for s in soon)]
    else:
        group = [t for t in dated if t.start == min(s.start for s in dated)]
    lead = TERM_LEAD_TIME if group[0].start > now else timedelta(0)
    in_group = {id(t) for t in group}
    running = [t for t in dated if id(t) not in in_group and t.end and t.start - lead <= now <= t.end]
    return group, running


def _undated_cohort(undated: list[Term]) -> list[Term]:
    """The undated terms of the semester holding the newest course.

    Their newest courses were created within ``UNDATED_COHORT`` of it, and when its
    name gives a year and season, theirs give the same one (or none).
    """
    if not undated:
        return []
    newest = max(undated, key=term_age)
    key = academic_order(newest.name)
    return [t for t in undated if term_age(t) >= term_age(newest) - UNDATED_COHORT
            and (key is None or academic_order(t.name) in (None, key))]


def _joins(term: Term, current: list[Term]) -> bool:
    """An undated term belongs with the running dated terms ``current``.

    Its newest course was created once they opened, and its name does not give
    another academic year or season than theirs (a next-term shell or an old
    summer term that got a new course stays out).
    """
    if term_age(term) < min(t.start for t in current) - TERM_LEAD_TIME:
        return False
    key = academic_order(term.name)
    keys = {academic_order(name) for t in current for name in t.names} - {None}
    return key is None or not keys or key in keys


def _latest_named(terms: list[Term]) -> list[Term]:
    """With nothing to date the terms by: those whose names give the latest year and season.

    Terms whose names give none come along; when no name gives one, every term.
    """
    keys = [academic_order(t.name) for t in terms]
    if not any(keys):
        return list(terms)
    latest = max(k for k in keys if k)
    return [t for t, k in zip(terms, keys) if k is None or k == latest]


def choose_current_terms(terms: list[Term], now: datetime) -> list[Term]:
    """Pick the term(s) a student means by "this term".

    1. Terms with dates: the term that started most recently, with every term
       starting at the same moment, plus every other term running now (a
       year-long term beside a semester, sections starting on different days).
       Once that group has ended, a term starting within a month takes over
       early, since courses open before the first lecture; while it runs (exam
       weeks) it stays. Before any term has started, the first upcoming one.
       A term that ended before any of its courses was created has stale dates
       (copied from an earlier year) and counts as undated.
    2. Terms without dates count from their newest course's creation date, on a
       clock of their own: they never push out a dated term that is running. One
       joins the running terms when its newest course was created once they
       opened and its name gives no other academic year or season. When no dated
       term is running, the newer of the dated group and the undated terms of
       the newest semester (``_undated_cohort``) is current.
    3. A term holding the merged (cross-listed) parent of a current course comes along.
    4. Courses without a term (``termId`` empty) are always included here, so Dersler lists
       them; ``courses.default_off`` leaves them unticked when any other course is current.
    5. When no term can be dated at all, the terms whose names give the latest
       academic year and season (``_latest_named``); if no name gives one, every course.
    """
    termless = [t for t in terms if not t.id]
    dated = [t for t in terms if t.id and term_start(t)]
    undated = [t for t in terms if t.id and not term_start(t)]
    aged = [t for t in undated if term_age(t) != UNDATED]
    if not dated and not aged:
        chosen = _latest_named(undated)
    else:
        group, running = _dated_current(dated, now)
        cohort = _undated_cohort(aged)
        if any(in_date_range(t, now) for t in group + running):
            chosen = group + running + [t for t in aged if _joins(t, group + running)]
        else:  # nothing dated runs now (so nothing runs beside the group)
            group_age = group[0].start if group and group[0].start <= now else None
            cohort_age = max((term_age(t) for t in cohort), default=None)
            if cohort_age and (group_age is None or cohort_age > group_age):
                chosen = cohort
            elif cohort_age and cohort_age == group_age:
                chosen = group + cohort
            else:
                chosen = group
    current = {c.id for t in chosen for c in t.courses}
    picked = {id(t) for t in chosen}
    picked |= {id(t) for t in terms if t.id and any(c.child_id in current for c in t.courses)}
    return [t for t in terms if t.id and id(t) in picked] + termless


def markdown_key(out_key: str) -> str:
    """The key of the hidden Markdown copy of the note recorded as ``out_key``.

    "note:<course>:<item>" -> "note-md:<course>:<item>"; the course id stays second.
    """
    kind, rest = out_key.split(":", 1)
    return f"{kind}-md:{rest}"


def is_markdown_key(key: str) -> bool:
    return key.split(":", 1)[0].endswith("-md")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sync_running_message() -> str:
    label = APP_DISPLAY_NAME if is_windows() else "blackboard-sync"
    return tr("Another {app} run is already in progress.").format(app=label)


@contextmanager
def run_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "w")
    try:
        if not try_lock(fh):
            raise AlreadyRunning(sync_running_message())
        yield
    finally:
        fh.close()


# A live download refreshes its temp file with every chunk and gives up after the
# 60 second read timeout, so one untouched for this long belongs to a run that was
# killed. Used only when the run lock is not held; under the lock every one is leftover.
STALE_PARTIAL_AGE = timedelta(minutes=10)
# Tracked resumable partial files older than this are pruned on sync start.
RESUMABLE_PARTIAL_MAX_AGE = timedelta(days=7)
# This many download interruptions in one run triggers the unstable-network attention item.
UNSTABLE_NETWORK_DROPS = 3


def remove_stale_partials(
    dest: Path,
    now: float | None = None,
    max_age: timedelta = STALE_PARTIAL_AGE,
    keep: Container[Path] = (),
) -> int:
    """Delete leftover ``.bbsync-*.partial`` files under *dest*; returns how many went.

    Under the run lock no other sync is writing, so every one is leftover: pass
    ``max_age=timedelta(0)``. Without the lock the age check keeps a concurrent
    run's live temp file safe. With no age at all the clock is not consulted: on
    Windows a file written a moment ago can carry a time just after ``time.time()``.
    Files in ``keep`` are tracked resumable partial downloads kept for Range resume.
    """
    cutoff = (time.time() if now is None else now) - max_age.total_seconds()
    every = max_age <= timedelta(0)
    removed = 0
    for path in dest.rglob(f"{PARTIAL_PREFIX}*{PARTIAL_SUFFIX}"):
        if path in keep:
            continue
        try:
            if path.is_file() and not path.is_symlink() and (every or path.stat().st_mtime <= cutoff):
                path.unlink()
                removed += 1
        except OSError as exc:
            log.warning("Could not remove leftover %s: %s", path, exc)
    if removed:
        log.info("Removed %d leftover partial download(s)", removed)
    return removed


def _prune_old_tracked_partials(state: State, dest: Path, now: float | None = None) -> None:
    """Drop tracked resumable partial entries that are missing on disk or expired."""
    cutoff = (time.time() if now is None else now) - RESUMABLE_PARTIAL_MAX_AGE.total_seconds()
    for key, entry in list(state.partials.items()):
        rel = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(rel, str) or not rel:
            state.clear_partial(key)
            continue
        path = dest / rel
        try:
            st = path.stat()
            if not path.is_file() or st.st_size <= 0 or st.st_mtime <= cutoff:
                path.unlink(missing_ok=True)
                state.clear_partial(key)
        except OSError:
            state.clear_partial(key)


class _OnDisk:
    """A set-like view of the keys for which ``check`` holds."""

    def __init__(self, check):
        self.check = check

    def __contains__(self, key: str) -> bool:
        return self.check(key)


class Syncer:
    def __init__(
        self,
        client: BlackboardClient,
        config: Config,
        state: State,
        dry_run: bool = False,
        windows: bool | None = None,
    ):
        self.client = client
        self.config = config
        self.state = state
        self._attachment_owners: dict[str, str] | None = None
        self.dest = config.root  # every path below is relative to the University folder
        self.dry_run = dry_run
        self.windows = is_windows() if windows is None else windows
        self.deadline_content_ids: dict[str, str] = {}
        self._placed = False  # a file was put on disk since the last save (``save_placed``)
        self.network_drops = 0
        state.use_school(config.base_url)

    def checkpoint(self) -> None:
        """Save progress so far (throttled) so a run that is killed keeps what it finished."""
        if not self.dry_run:
            self.state.checkpoint()

    def checkpoint_now(self) -> None:
        """Save progress now: at the end of a course and of the run."""
        if not self.dry_run:
            self.state.checkpoint(force=True)

    def save_placed(self) -> None:
        """Save at once when a file was put on disk since the last save, else ``checkpoint``.

        A run stopped right after that (Pause ends the process; on Windows nothing
        runs then) must not leave a file in the folder that state.json does not
        know: moving the files to another folder (``relocate``) follows the state.
        """
        if self._placed:
            self._placed = False
            self.checkpoint_now()
        else:
            self.checkpoint()

    def present(self, out_key: str) -> bool:
        """The file recorded as ``out_key`` is on disk and not broken (``state.intact``).

        The folder mirrors Blackboard: whatever is not present is downloaded again.
        A video or audio file an older version downloaded is the exception; those
        are links in the note now (``fetch_or_link``) and are not brought back.
        """
        out = self.state.output(out_key)
        if out is None:
            return False
        return intact(self.dest / out["path"], out) or is_media(None, out["path"])

    # -- course discovery ----------------------------------------------
    def discover(
        self,
        user_id: str,
        all_terms: bool = False,
        course_filters: list[str] | None = None,
        now: datetime | None = None,
        warnings: list[str] | None = None,
    ) -> tuple[list[Term], list[Course]]:
        """Return (selected terms, their courses) for this student.

        A course listed in
        more than one membership (in the other language, or on two pages) is
        synced once, and the records of one semester under two names (Turkish
        and English) are one term (``merge_term_aliases``). The selected terms
        are the current group (``choose_current_terms``) unless ``all_terms``.
        Closed memberships and courses, Blackboard Organizations (clubs and
        communities listed among the courses) and courses that open with a
        term that is closed are left out.
        """
        warnings = warnings if warnings is not None else []
        now = now or datetime.now(timezone.utc)
        terms: dict[str | None, Term] = {}
        looked_up: dict[str | None, tuple[Term, bool]] = {}  # term id -> (term, closed)
        seen: set[str] = set()
        for membership in self.client.memberships(user_id):
            if (membership.get("availability") or {}).get("available") in CLOSED:
                continue
            course = membership.get("course")
            if not course:
                try:
                    course = self.client.course(membership["courseId"])
                except ApiError as exc:
                    warnings.append(tr("Skipped course {course}: {error}").format(course=membership.get("courseId"), error=exc))
                    continue
            available = (course.get("availability") or {}).get("available")
            if available in CLOSED or course.get("organization") is True:
                continue  # private / not yet opened by the instructor, or a club, not a course
            if course["id"] in seen:
                log.info("Course %s is listed more than once; using its first listing", course["id"])
                continue
            course_term = course.get("termId")
            if course_term not in looked_up:
                raw = self.client.term(course_term) if course_term else None
                if course_term and raw is None:
                    warnings.append(tr("Could not read term {term}; using its id as folder name.").format(term=course_term))
                name = (raw or {}).get("name") or (f"Term {course_term}" if course_term else NO_TERM)
                start, end = term_dates(raw)
                closed = ((raw or {}).get("availability") or {}).get("available") in CLOSED
                looked_up[course_term] = (Term(course_term, name, start, end), closed)
            term, closed = looked_up[course_term]
            if closed and available == "Term":
                continue  # it opens with its term, which is not open
            seen.add(course["id"])
            terms.setdefault(course_term, term)
            code, _ = course_code_and_title(course.get("courseId", ""), course.get("name", ""))
            term.courses.append(
                Course(
                    id=course["id"],
                    course_id=course.get("courseId", ""),
                    name=course.get("name", ""),
                    term_id=course_term,
                    term_name=term.name,
                    rel_dir="",
                    code=code,
                    created=course.get("created"),
                    child_id=membership.get("childCourseId"),
                    modified=course.get("modified") or course.get("created"),
                )
            )

        all_found = merge_term_aliases(list(terms.values()))
        # A term an older version downloaded as an archive (``state.past_terms``, no longer
        # written) stays frozen: it is left out before the current terms are chosen, so it
        # can never be chosen and then dropped, leaving no course at all. A term whose dates
        # contain today is never frozen: one an older version archived under its English
        # name is the current term itself.
        candidates = [t for t in all_found
                      if not (set(t.ids) & set(self.state.past_terms) and not in_date_range(t, now))]
        current = choose_current_terms(candidates, now)
        self.current_courses = [c for t in current for c in t.courses]
        selected = all_found if all_terms else current

        recorded = self.recorded_course_dirs()
        self.assign_term_folders(all_found, recorded)
        # Course folders already holding files are never given to another course.
        used: dict[str, set[str]] = {}
        for rel in recorded.values():
            term_dir, folder = PurePosixPath(rel).parts
            used.setdefault(term_dir.casefold(), set()).add(folder.casefold())
        courses: list[Course] = []
        filters = {fold_course_key(f) for f in course_filters or []}
        for term in selected:
            term_used = used.setdefault(term.folder.casefold(), set())
            legacy_used: set[str] = set()
            for course in sorted(term.courses, key=lambda c: (c.code, c.course_id)):
                if filters and not filters & {
                    fold_course_key(course.code),
                    fold_course_key(course.course_id),
                    fold_course_key(course.id),
                }:
                    continue
                legacy = self.unique_folder(course, legacy_course_folder_name, legacy_used)
                known = recorded.get(course.id)
                legacy_rel = join_rel(term.folder, legacy)
                if known and (known.casefold() != legacy_rel.casefold()
                              or legacy == course_folder_name(course.course_id, course.name, windows=self.windows)):
                    # Its files stay where they are, even when Blackboard now gives the
                    # term or course another name (another language): the folder the
                    # report shows is the one holding the files.
                    course.rel_dir = known
                else:
                    folder = self.unique_folder(course, course_folder_name, term_used)
                    course.rel_dir = join_rel(term.folder, folder)
                    if legacy != folder:
                        course.legacy_rel_dir = legacy_rel
                courses.append(course)
        return selected, courses

    def recorded_course_dirs(self) -> dict[str, str]:
        """Course id -> the "<term>/<course>" folder that holds most of its recorded files.

        Only files of this school count: Blackboard ids are numbered per school, so
        another school's course with the same id is another course (``State.use_school``).
        """
        counts: dict[str, Counter] = {}
        for key, out in self.state.outputs.items():
            if not self.state.from_this_school(out):
                continue
            parts = key.split(":")
            path = PurePosixPath(out["path"]).parts
            if len(parts) >= 3 and len(path) >= 3:
                counts.setdefault(parts[1], Counter())[join_rel(*path[:2])] += 1
        return {course_id: count.most_common(1)[0][0] for course_id, count in counts.items()}

    def assign_term_folders(self, terms: list[Term], recorded: dict[str, str]) -> None:
        """Give every term a folder of its own, side by side in the destination.

        A term whose courses already have files keeps the folder they are in.
        Every other term is named after the term; when that folder (ignoring case
        and characters a file name cannot hold) is another term's, its id is
        added, so two terms never share a folder.
        """
        taken: set[str] = set()
        for term in terms:
            dirs = Counter(PurePosixPath(recorded[c.id]).parts[0] for c in term.courses if c.id in recorded)
            term.folder = dirs.most_common(1)[0][0] if dirs else ""
            taken.add(term.folder.casefold())
        for term in sorted((t for t in terms if not t.folder), key=lambda t: (term_age(t), t.id or ""), reverse=True):
            folder = sanitize_name(term.name, windows=self.windows)
            if folder.casefold() in taken:
                folder = append_suffix(term.name, term.id or NO_TERM, windows=self.windows)
            taken.add(folder.casefold())
            term.folder = folder

    def unique_folder(self, course: Course, folder_name, used: set[str]) -> str:
        folder = folder_name(course.course_id, course.name, windows=self.windows)
        if folder.casefold() in used:
            folder = append_suffix(folder, course.course_id or course.id, windows=self.windows)
        used.add(folder.casefold())
        return folder

    def migrate_course_folder(self, course: Course, warnings: list[str]) -> None:
        """Rename a folder an older version named differently ("İNG101-1 İNG101 ...")."""
        course.rel_dir = self.move_folder(course.legacy_rel_dir, course.rel_dir, warnings)

    def move_folder(self, old_rel: str, new_rel: str, warnings: list[str]) -> str:
        """Rename folder ``old_rel`` to ``new_rel``; return the folder to use from now on.

        The folder is moved in one step and the recorded paths follow it, so
        nothing is downloaded again. When the new name is already taken or the
        move fails (a file open on Windows), the old folder is kept and used as
        before; the next run tries again. A run interrupted right after the move
        only has to update the recorded paths, which happens when the old folder
        is gone.
        """
        if self.dry_run or not old_rel or old_rel == new_rel:
            return new_rel
        old, new = self.dest / old_rel, self.dest / new_rel
        if not old.is_dir():
            if self.state.move_tree(old_rel, new_rel):
                log.info("Recorded files of %s now live in %s", old_rel, new_rel)
            return new_rel
        if new.exists() and not self._same_entry(old, new):
            warnings.append(
                tr("Kept folder {old}: could not rename it to {new} because that "
                   "folder already exists. Move your files into one of them to finish.").format(
                    old=repr(old_rel), new=repr(new_rel))
            )
            return old_rel
        try:
            os.rename(old, new)
        except OSError as exc:
            warnings.append(tr("Kept folder {old}: could not rename it to {new} ({error}).").format(
                old=repr(old_rel), new=repr(new_rel), error=exc))
            return old_rel
        self.state.move_tree(old_rel, new_rel)
        log.info("Renamed %s to %s", old_rel, new_rel)
        return new_rel

    def folder_path(self, rel_dir: str, title: str, warnings: list[str]) -> str:
        """Where the Blackboard folder ``title`` inside ``rel_dir`` is mirrored.

        On Windows a long name is shortened so deep trees stay within the path
        limit (``fit_windows_folder``) and the full name is recorded in the state;
        a folder an older version created with the full name is renamed to the
        shortened one.
        """
        name = sanitize_name(title, windows=self.windows)
        if not self.windows:
            desired = join_rel(rel_dir, name)
            legacy = legacy_macos_name(title)
            if legacy != name:
                legacy_rel = join_rel(rel_dir, legacy)
                if not (self.dest / desired).exists() and (self.dest / legacy_rel).is_dir():
                    return legacy_rel
            return desired
        fitted = join_rel(rel_dir, fit_windows_folder(self.dest, rel_dir, name))
        used = self.move_folder(join_rel(rel_dir, name), fitted, warnings)
        if not self.dry_run:
            # Moving to another destination folder fits the full name again (``relocate``).
            self.state.remember_folder(used, name)
        return used

    def migrate_item_outputs(self, previous_item: dict, old_dir: str, new_dir: str) -> None:
        """Move this item's recorded flat files into its instruction folder.

        Keep the recorded hashes and validators, including for locally edited or
        deleted files. Conflicting destination files use the usual numbered names;
        successful moves update state immediately so retries need no downloads.
        """
        if self.dry_run:
            return
        # Imported here because relocation also uses the sync lock and file hash.
        from blackboard_sync.relocate import _move_file

        for out_key in previous_item.get("outputs", []):
            previous = self.state.output(out_key)
            if not previous or str(PurePosixPath(previous["path"]).parent) != old_dir:
                continue
            old_rel = previous["path"]
            desired = join_rel(new_dir, PurePosixPath(old_rel).name)
            if self.windows:
                desired = fit_windows_path(self.dest, desired)
            source = self.dest / old_rel
            if source.is_file():
                desired, adopt = self.free_path(out_key, desired, sha256_file(source))
                if adopt:
                    source.unlink()  # an identical copy is already at the destination
                else:
                    _move_file(source, self.dest / desired)
            elif source.exists():
                raise OSError(f"Could not move recorded file {old_rel!r}: it is no longer a file.")
            else:
                # A missing source stays missing; an interrupted move can adopt its
                # identical destination without touching any unrelated file there.
                desired, _ = self.free_path(out_key, desired, previous["sha256"])
            self.state.move_file(old_rel, desired)

    @staticmethod
    def _same_entry(a: Path, b: Path) -> bool:
        # A name that differs only in case is the same folder on macOS and Windows.
        try:
            return a.samefile(b)
        except OSError:
            return False

    # -- per course ----------------------------------------------------
    def course_url(self, course: Course, page: str = "outline") -> str:
        return f"{self.config.base_url}/ultra/courses/{course.id}/{page}"

    def item_url(self, course: Course, content_id: str | None = None) -> str:
        if content_id:
            return f"{self.config.base_url.rstrip('/')}/ultra/redirect?" + urlencode({
                "redirectType": "nautilus", "courseId": course.id, "contentId": content_id,
            })
        return self.course_url(course)

    def course_label(self, course: Course) -> str:
        return PurePosixPath(course.rel_dir).name

    def sync_course(self, course: Course) -> CourseReport:
        code, title = course_code_and_title(course.course_id, course.name)
        report = CourseReport(code=code, name=title, folder=course.rel_dir)
        self.deadline_content_ids = {}
        try:
            # No folder yet: it is created with the course's first file (``_move_into``).
            roots = self.client.contents(course.id)
        except (ApiError, *ITEM_ERRORS) as exc:
            report.content_error = str(exc)
            report.warnings.append(tr("Could not read course content: {error}").format(error=exc))
        else:
            self.walk(course, roots, course.rel_dir, report)
        if not self.dry_run:
            self.sync_deadlines(course, report)
        try:
            self.sync_announcements(course, report)
        except ITEM_ERRORS as exc:
            report.warnings.append(tr("Could not sync announcements: {error}").format(error=exc))
        if not self.dry_run:
            _apply_mtime(self.dest / course.rel_dir, parse_time(course.modified), only_if_dir=True)
        return report

    def sync_deadlines(self, course: Course, report: CourseReport) -> None:
        previous = self.state.deadline_courses.get(course.id, {})
        try:
            # Materialize all pages before replacing the cache: a failed second
            # page must not remove deadlines saved by an earlier sync.
            columns = self.client.grade_columns(course.id)
        except (ApiError, *ITEM_ERRORS) as exc:
            report.warnings.append(tr("Could not read due dates: {error}").format(error=exc))
            entry = {**previous, "name": self.course_label(course), "unavailable": True}
        else:
            items = [parsed for column in columns if (parsed := column_deadline(
                column, course.id, self.config.base_url, self.deadline_content_ids)) is not None]
            entry = {"name": self.course_label(course), "items": items, "unavailable": False}
            old_data = {key: value for key, value in previous.items() if key != "updated_at"}
            entry["updated_at"] = (previous["updated_at"] if entry == old_data and previous.get("updated_at")
                                   else _now_iso())
        if entry != previous:
            self.state.deadline_courses[course.id] = entry
            self.state.dirty = True

    def walk(
        self,
        course: Course,
        items: list[dict],
        rel_dir: str,
        report: CourseReport,
        parent_title: str = "",
        parent_id: str = "",
    ) -> None:
        for item in sorted(items, key=lambda i: i.get("position", 0)):
            column_id = (item.get("contentHandler") or {}).get("gradeColumnId")
            if column_id:
                self.deadline_content_ids[column_id] = item["id"]
            if self.is_folder(item):
                try:
                    sub_dir = self.folder_path(rel_dir, item.get("title") or "Folder", report.warnings)
                    children = self.client.children(course.id, item["id"])
                except (ApiError, *ITEM_ERRORS) as exc:
                    report.warnings.append(tr("Could not open folder {name}: {error}").format(
                        name=repr(item.get("title")), error=exc))
                    continue
                self.walk(course, children, sub_dir, report, item.get("title") or "", item["id"])
                if not self.dry_run:
                    _apply_mtime(
                        self.dest / sub_dir,
                        parse_time(item.get("modified") or item.get("created")),
                        only_if_dir=True,
                    )
            else:
                try:
                    self.process_item(course, item, rel_dir, report, parent_title, parent_id)
                except (ApiError, *ITEM_ERRORS) as exc:
                    report.warnings.append(tr("Skipped {name}: {error}").format(name=repr(item.get("title")), error=exc))
                self.checkpoint()

    @staticmethod
    def is_folder(item: dict) -> bool:
        hid = handler_id(item)
        if hid in FOLDER_HANDLERS:
            return True
        return bool(item.get("hasChildren")) and hid not in LEAF_HANDLERS

    @staticmethod
    def is_ultra_body(item: dict) -> bool:
        return item.get("title") == ULTRA_BODY_TITLE and handler_id(item) == "resource/x-bb-document"

    def process_item(
        self,
        course: Course,
        item: dict,
        rel_dir: str,
        report: CourseReport,
        parent_title: str = "",
        parent_id: str = "",
    ) -> None:
        key = f"content:{course.id}:{item['id']}"
        modified = item.get("modified")
        item_mtime = modified or item.get("created")
        # Bodies come fresh with every listing, so the signed file URLs in them are
        # still valid for the downloads below.
        # Ultra assignments and tests expose instructor instructions in the public
        # content listing, not in body or the attachment collection. Read only that
        # explicit field; assessment attempts, feedback and submissions are unrelated.
        instructions = body_text((item.get("contentHandler") or {}).get("instructions"))
        instruction_files = find_embedded_files(instructions)
        # The description is rendered in the note too, so files linked from it are saved.
        embedded_files = find_embedded_files(
            "\n".join((body_text(item.get("description")), body_text(item.get("body")), instructions))
        )
        embedded_keys = [self.embedded_key(course, item, e) for e in embedded_files]
        previous_item = self.state.items.get(key) or {}
        ultra_body = self.is_ultra_body(item)
        # The hidden Ultra child stands for its parent document.
        title = (parent_title if ultra_body and parent_title else item.get("title")) or "Untitled"
        content_id = parent_id if ultra_body and parent_id else item.get("id")
        item_link = self.item_url(course, content_id)
        if instruction_files:
            # Keep all of the item's files and its note together. Empty assessments
            # keep their note in the containing folder and create no extra folder.
            item_dir = self.folder_path(rel_dir, title, report.warnings)
            self.migrate_item_outputs(previous_item, rel_dir, item_dir)
            rel_dir = item_dir
        # A replaced file shows up as a new id even when "modified" stays put. Videos,
        # audio and permanently unavailable files left as links have no output but count as handled.
        handled = (
            set(previous_item.get("outputs", []))
            | set(previous_item.get("media", []))
            | set(previous_item.get("unavailable", []))
        )
        if set(embedded_keys) <= handled and self.state.item_unchanged(key, modified, self.present):
            return
        hid = handler_id(item)
        outputs: list[str] = []
        saved: list[str] = []
        media: list[tuple[str, str, str, int | None]] = []  # key, display, link, size when skipped for size
        unavailable: list[tuple[str, str, str]] = []  # key, file name, Blackboard link
        # After a partial failure the files that did arrive are not downloaded again
        # while the item is unchanged.
        kept = self.kept_attachments(previous_item, modified)
        failure: Exception | None = None

        if hid not in NO_ATTACHMENT_HANDLERS and not ultra_body:
            try:
                attachments = self.client.attachments(course.id, item["id"])
            except ApiError as exc:
                # Assignments, tests and tool links often have no attachment collection.
                no_attachments = exc.status in (400, 403, 404) and NO_ATTACHMENTS_MESSAGE in str(exc).lower()
                if hid == "resource/x-bb-file":
                    raise
                if not no_attachments:
                    # Independent instruction links can still be fetched, but a
                    # failed collection must warn and remain eligible for retry.
                    failure = exc
                attachments = []
            for att in attachments:
                out_key = self.attachment_key(course, item, att, previous_item)
                if out_key in kept:
                    outputs.append(out_key)
                    saved.append(PurePosixPath(self.state.outputs[out_key]["path"]).name)
                    continue
                att_name = att.get("fileName") or att.get("name") or title
                name = sanitize_name(att_name, windows=self.windows)
                url = self.client.attachment_url(course.id, item["id"], att["id"])
                prior_size = (previous_item.get("large_files") or {}).get(out_key)
                already_skipped = (
                    modified is not None
                    and previous_item.get("modified") == modified
                    and out_key in previous_item.get("media", [])
                )
                if already_skipped:
                    media.append(
                        (out_key, self.media_label(name, prior_size), self.client.url(url), prior_size)
                    )
                    if prior_size is not None:
                        report.skipped_large_files += 1
                    continue
                already_unavailable = (
                    modified is not None
                    and previous_item.get("modified") == modified
                    and out_key in previous_item.get("unavailable", [])
                )
                if already_unavailable:
                    unavailable.append((out_key, att_name, item_link))
                    continue
                try:
                    rel = self.fetch_or_link(
                        media, out_key, att_name, att.get("mimeType"),
                        self.client.url(url), join_rel(rel_dir, name), url, report,
                        modified=item_mtime,
                    )
                except (ApiError, *ITEM_ERRORS) as exc:
                    status = exc.status if isinstance(exc, ApiError) else None
                    report.failed_files.append({"name": att_name, "status": status, "link": item_link})
                    if status in UNAVAILABLE_STATUSES:
                        unavailable.append((out_key, att_name, item_link))
                        report.warnings.append(tr("Skipped {name}: {error}").format(name=repr(att_name), error=exc))
                    else:
                        # Keep going so the files that did arrive are recorded and not fetched
                        # again next run; only this attachment is retried.
                        failure = failure or exc
                    continue
                if rel is None:
                    continue
                outputs.append(out_key)
                saved.append(PurePosixPath(rel).name)

        stale = [k for k in previous_item.get("outputs", []) if k.startswith("xid:") and k not in embedded_keys]
        for embedded, out_key in zip(embedded_files, embedded_keys):
            if out_key in kept:
                outputs.append(out_key)
                saved.append(PurePosixPath(self.state.outputs[out_key]["path"]).name)
                continue
            emb_name = embedded.name or title
            name = sanitize_name(embedded.name, windows=self.windows) if embedded.name else ""
            desired = join_rel(rel_dir, name) if name else ""
            prior_size = (previous_item.get("large_files") or {}).get(out_key)
            already_skipped = (
                modified is not None
                and previous_item.get("modified") == modified
                and out_key in previous_item.get("media", [])
            )
            if already_skipped:
                media.append(
                    (out_key, self.media_label(emb_name, prior_size),
                     self.embedded_link(embedded), prior_size)
                )
                if prior_size is not None:
                    report.skipped_large_files += 1
                continue
            already_unavailable = (
                modified is not None
                and previous_item.get("modified") == modified
                and out_key in previous_item.get("unavailable", [])
            )
            if already_unavailable:
                unavailable.append((out_key, emb_name, item_link))
                continue
            replaces = next(
                (k for k in stale if desired and (self.state.output(k) or {}).get("path") == desired),
                None,
            )
            try:
                rel = self.fetch_or_link(
                    media, out_key, emb_name, embedded.mime, self.embedded_link(embedded),
                    desired, self.embedded_url(embedded), report, rel_dir, replaces=replaces,
                    modified=item_mtime,
                )
            except (ApiError, *ITEM_ERRORS) as exc:
                status = exc.status if isinstance(exc, ApiError) else None
                report.failed_files.append({"name": emb_name, "status": status, "link": item_link})
                if status in UNAVAILABLE_STATUSES:
                    unavailable.append((out_key, emb_name, item_link))
                    report.warnings.append(tr("Skipped {name}: {error}").format(name=repr(emb_name), error=exc))
                else:
                    failure = failure or exc
                continue
            if rel is None:
                continue
            outputs.append(out_key)
            saved.append(PurePosixPath(rel).name)

        media_keys = [m[0] for m in media]
        large_files = {m[0]: m[3] for m in media if m[3] is not None}
        unavailable_keys = [u[0] for u in unavailable]
        if failure is not None:
            if not self.dry_run:
                self.state.record_item(
                    key, modified, outputs, title, partial=True, media=media_keys,
                    large_files=large_files, unavailable=unavailable_keys,
                )
            raise failure

        note_links = [(name, link) for _, name, link, _size in media] + [
            (self.unavailable_label(name), link) for _, name, link in unavailable
        ]
        if needs_note(item, bool(note_links)):
            note_item = {**item, "title": title} if title != item.get("title") else item
            note = render_item_note(
                note_item, self.course_label(course),
                item_link if unavailable else self.course_url(course),
                saved, note_links,
            )
            out_key = f"note:{course.id}:{item['id']}"
            self.write_note(
                out_key, join_rel(rel_dir, note_name(title, windows=self.windows)), note, report, "notes",
                modified=item_mtime,
            )
            outputs += [out_key, markdown_key(out_key)]

        if instruction_files and not self.dry_run:
            _apply_mtime(self.dest / rel_dir, parse_time(item_mtime), only_if_dir=True)

        if not self.dry_run:
            self.state.record_item(
                key, modified, outputs, title, media=media_keys, large_files=large_files,
                unavailable=unavailable_keys,
            )

    def attachment_key(self, course: Course, item: dict, att: dict, previous_item: dict) -> str:
        """The state key of one attachment: ``attachment:<course>:<file id>``.

        A file id shared by two items (a copied item) must still give each its own file,
        so an item that finds the key recorded for another item uses a key with its own
        id too. An item keeps whichever key it recorded before.
        """
        plain = f"attachment:{course.id}:{att['id']}"
        own = f"attachment:{course.id}:{item['id']}:{att['id']}"
        recorded = (
            *previous_item.get("outputs", ()),
            *previous_item.get("media", ()),
            *previous_item.get("unavailable", ()),
        )
        if plain in recorded or own in recorded:
            return plain if plain in recorded else own
        owner = self.attachment_owners().setdefault(plain, f"content:{course.id}:{item['id']}")
        return plain if owner == f"content:{course.id}:{item['id']}" else own

    def attachment_owners(self) -> dict[str, str]:
        """Which item recorded each ``attachment:<course>:<file id>`` key (read once per run)."""
        if self._attachment_owners is None:
            self._attachment_owners = {
                out_key: item_key
                for item_key, entry in self.state.items.items()
                for out_key in entry.get("outputs", [])
                if out_key.startswith("attachment:") and out_key.count(":") == 2
            }
        return self._attachment_owners

    def kept_attachments(self, previous_item: dict, modified: str | None) -> Container[str]:
        """The files of this item that are on disk from an earlier run and need no download.

        That is the files of an item that partly failed and has not changed since,
        and, for an item with no record at all, every recorded file: a run that was
        killed mid-item saved those files but never the item. A replaced file gets
        a new id, so a recorded id with its file on disk is the same file.
        """
        if self.dry_run or modified is None:
            return set()
        if previous_item:
            if not previous_item.get("partial") or previous_item.get("modified") != modified:
                return set()
            return {k for k in previous_item.get("outputs", []) if self.on_disk(k)}
        return _OnDisk(self.on_disk)

    def on_disk(self, out_key: str) -> bool:
        out = self.state.output(out_key)
        return bool(out_key.startswith(("attachment:", "xid:")) and out and intact(self.dest / out["path"], out))

    @staticmethod
    def embedded_key(course: Course, item: dict, embedded) -> str:
        return f"xid:{course.id}:{item['id']}:{embedded.xid}"

    @staticmethod
    def embedded_url(embedded) -> str:
        # Older bodies hold placeholders instead of a real host; rebuild the plain URL
        # unless the link carries Ultra's own path and signed query, or refers
        # to a session upload that has no content-collection URL.
        if embedded.xid.startswith("upload-") or ("?" in embedded.url and "/pid-" in embedded.url):
            return embedded.url
        return f"/bbcswebdav/xid-{embedded.xid}"

    def embedded_link(self, embedded) -> str:
        """Where a student opens an embedded file in Blackboard (not the short-lived signed URL)."""
        return self.client.url(embedded.url if embedded.xid.startswith("upload-") else f"/bbcswebdav/xid-{embedded.xid}")

    def sync_announcements(self, course: Course, report: CourseReport) -> None:
        try:
            announcements = self.client.announcements(course.id)
        except ApiError as exc:
            report.warnings.append(f"Could not read announcements: {exc}")
            return
        folder = join_rel(course.rel_dir, sanitize_name(self.config.announcements_folder, windows=self.windows))
        newest_ann: datetime | None = None
        for ann in announcements:
            if ann.get("draft"):
                continue
            ann_mtime = ann.get("modified") or ann.get("created")
            parsed_ann_mtime = parse_time(ann_mtime)
            if parsed_ann_mtime and (newest_ann is None or parsed_ann_mtime > newest_ann):
                newest_ann = parsed_ann_mtime
            key = f"announcement:{course.id}:{ann['id']}"
            out_key = f"announcement-note:{course.id}:{ann['id']}"
            # Backfill older states even when the note itself is unchanged.
            if not self.dry_run:
                code, title = course_code_and_title(course.course_id, course.name)
                self.state.record_announcement(key, announcement_metadata(
                    ann, course.id, f"{code} {title}".strip(),
                    f"/ultra/courses/{course.id}/announcements", out_key,
                ))
            previous_item = self.state.items.get(key) or {}
            modified = ann.get("modified")
            # Announcement ids live apart from content ids, so keep their file keys apart too.
            embedded_files = find_embedded_files(body_text(ann.get("body")))
            embedded_keys = [self.embedded_key(course, {"id": f"announcement:{ann['id']}"}, e) for e in embedded_files]
            handled = (
                set(previous_item.get("outputs", []))
                | set(previous_item.get("media", []))
                | set(previous_item.get("unavailable", []))
            )
            if set(embedded_keys) <= handled and self.state.item_unchanged(key, modified, self.present):
                continue
            title = ann.get("title") or "Announcement"
            date = announcement_date(ann)
            name = note_name(f"{date} {title}" if date else title, windows=self.windows)
            outputs: list[str] = []
            saved: list[str] = []
            media: list[tuple[str, str, str, int | None]] = []
            unavailable: list[tuple[str, str, str]] = []
            ann_link = self.course_url(course, "announcements")
            kept = self.kept_attachments(previous_item, modified)
            failure: Exception | None = None
            for embedded, file_key in zip(embedded_files, embedded_keys):
                if file_key in kept:
                    outputs.append(file_key)
                    saved.append(PurePosixPath(self.state.outputs[file_key]["path"]).name)
                    continue
                emb_name = embedded.name or title
                file_name = sanitize_name(embedded.name, windows=self.windows) if embedded.name else ""
                prior_size = (previous_item.get("large_files") or {}).get(file_key)
                already_skipped = (
                    modified is not None
                    and previous_item.get("modified") == modified
                    and file_key in previous_item.get("media", [])
                )
                if already_skipped:
                    media.append(
                        (file_key, self.media_label(emb_name, prior_size),
                         self.embedded_link(embedded), prior_size)
                    )
                    if prior_size is not None:
                        report.skipped_large_files += 1
                    continue
                already_unavailable = (
                    modified is not None
                    and previous_item.get("modified") == modified
                    and file_key in previous_item.get("unavailable", [])
                )
                if already_unavailable:
                    unavailable.append((file_key, emb_name, ann_link))
                    continue
                try:
                    rel = self.fetch_or_link(
                        media, file_key, emb_name, embedded.mime, self.embedded_link(embedded),
                        join_rel(folder, file_name) if file_name else "", self.embedded_url(embedded),
                        report, folder, modified=ann_mtime,
                    )
                except (ApiError, *ITEM_ERRORS) as exc:
                    status = exc.status if isinstance(exc, ApiError) else None
                    report.failed_files.append({"name": emb_name, "status": status, "link": ann_link})
                    if status in UNAVAILABLE_STATUSES:
                        unavailable.append((file_key, emb_name, ann_link))
                        report.warnings.append(f"Could not download a file in announcement {title!r}: {exc}")
                    else:
                        # The announcement text matters more than one missing file: write the
                        # note anyway and retry only the failed file next run.
                        failure = failure or exc
                    continue
                if rel is None:
                    continue
                outputs.append(file_key)
                saved.append(PurePosixPath(rel).name)
            if failure is not None:
                report.warnings.append(f"Could not download a file in announcement {title!r}: {failure}")
            note_links = [(name, link) for _, name, link, _size in media] + [
                (self.unavailable_label(name), link) for _, name, link in unavailable
            ]
            note = render_announcement_note(
                ann, self.course_label(course), ann_link, saved, note_links,
            )
            try:
                self.write_note(out_key, join_rel(folder, name), note, report, "announcements", modified=ann_mtime)
            except OSError as exc:
                report.warnings.append(f"Skipped announcement {title!r}: {exc}")
                continue
            outputs += [out_key, markdown_key(out_key)]
            if not self.dry_run:
                self.state.record_item(
                    key, modified, outputs, title, partial=failure is not None, media=[m[0] for m in media],
                    large_files={m[0]: m[3] for m in media if m[3] is not None},
                    unavailable=[u[0] for u in unavailable],
                )
                self.checkpoint()
        if not self.dry_run and newest_ann is not None:
            _apply_mtime(self.dest / folder, newest_ann, only_if_dir=True)

    # -- writing files -------------------------------------------------
    def fetch_or_link(
        self,
        media: list[tuple[str, str, str, int | None]],
        out_key: str,
        name: str,
        mime: str | None,
        link: str,
        desired_rel: str,
        url: str,
        report: CourseReport,
        fallback_dir: str = "",
        replaces: str | None = None,
        modified: str | None = None,
    ) -> str | None:
        """``fetch_file``, except that a video or audio file is never downloaded.

        The type is judged from what the listing says (*mime*, *name*) before any request,
        and again from the response headers inside ``BlackboardClient.download``. Such a
        file is added to *media* as (key, name, link) and None is returned. A copy saved by
        an older version stays where it is and is returned as before.
        """
        try:
            if self.state.output(out_key) is None and is_media(mime, name, PurePosixPath(desired_rel).name):
                raise SkippedMedia(url, name, mime or "")
            return self.fetch_file(
                out_key, desired_rel, url, report, fallback_dir,
                replaces=replaces, mime=mime, modified=modified,
            )
        except SkippedMedia as skipped:
            previous = self.state.output(out_key)
            if previous:
                return previous["path"]
            label = skipped.name or name
            size = None
            if skipped.reason == "size":
                report.skipped_large_files += 1
                size = skipped.size or 0
                label = self.media_label(label, size)
            media.append((out_key, label, link, size))
            return None

    @staticmethod
    def media_label(name: str, size: int | None) -> str:
        if size is None:
            return name
        return f"{name} (this file is too large ({human_size(size)}); open it in Blackboard)"

    @staticmethod
    def unavailable_label(name: str) -> str:
        return f"{name} (missing on Blackboard; open it in Blackboard)"

    def fetch_file(
        self,
        out_key: str,
        desired_rel: str,
        url: str,
        report: CourseReport,
        fallback_dir: str = "",
        replaces: str | None = None,
        mime: str | None = None,
        modified: str | None = None,
    ) -> str:
        """Download one file unless it is already mirrored; return its local path."""
        if replaces and not self.dry_run and self.state.output(out_key) is None:
            self.state.move_output(replaces, out_key)
        previous = self.state.output(out_key)
        if self.dry_run:
            if previous:
                if not self.present(out_key):
                    report.new_files.append(previous["path"])
                return previous["path"]
            if desired_rel:
                p = PurePosixPath(desired_rel)
                rel = str(p.with_name(ensure_extension(p.name, mime, windows=self.windows)))
            else:
                rel = join_rel(fallback_dir, out_key.rsplit(":", 1)[-1])
            report.new_files.append(rel)
            return rel
        target_dir = self.staging_dir(self.dest / (PurePosixPath(desired_rel).parent if desired_rel else fallback_dir))
        expected = PurePosixPath(desired_rel).name if desired_rel else ""
        known = None
        if previous and (previous.get("etag") or previous.get("last_modified")) and self.present(out_key):
            # A copy that is gone or broken is fetched in full; the server must not just confirm it.
            known = previous

        resume: PartialTransfer | None = None
        recorded_partial = self.state.partial(out_key)
        if recorded_partial is not None:
            partial_rel = recorded_partial.get("path")
            partial_path = (self.dest / partial_rel) if isinstance(partial_rel, str) and partial_rel else None
            same_modified = (
                (modified is not None and recorded_partial.get("modified") == modified)
                or (modified is None and recorded_partial.get("modified") is None
                    and bool(recorded_partial.get("etag") or recorded_partial.get("last_modified")))
            )
            if partial_path is not None and same_modified and partial_path.is_file():
                resume = PartialTransfer(
                    path=partial_path,
                    size=recorded_partial.get("size"),
                    etag=recorded_partial.get("etag"),
                    last_modified=recorded_partial.get("last_modified"),
                    filename=recorded_partial.get("filename"),
                    content_type=str(recorded_partial.get("content_type") or ""),
                )
            else:
                if partial_path is not None:
                    partial_path.unlink(missing_ok=True)
                self.state.clear_partial(out_key)

        dropped_in_call = False

        def on_drop() -> None:
            nonlocal dropped_in_call
            dropped_in_call = True
            self.network_drops += 1

        def on_partial(partial: PartialTransfer) -> None:
            try:
                rel_partial = partial.path.relative_to(self.dest).as_posix()
            except ValueError:
                partial.path.unlink(missing_ok=True)
                return
            self.state.record_partial(
                out_key,
                rel_partial,
                modified,
                size=partial.size,
                etag=partial.etag,
                last_modified=partial.last_modified,
                filename=partial.filename,
                content_type=partial.content_type,
            )
            self.checkpoint_now()

        try:
            download = self.client.download(
                url,
                target_dir,
                expected_name=expected,
                known=known,
                resume=resume,
                on_drop=on_drop,
                on_partial=on_partial,
            )
        except requests.RequestException:
            if not dropped_in_call:
                self.network_drops += 1
            raise
        except ApiError as exc:
            if exc.status in UNAVAILABLE_STATUSES:
                self.state.clear_partial(out_key)
            raise
        except SkippedMedia:
            self.state.clear_partial(out_key)
            raise

        self.state.clear_partial(out_key)
        if download.unchanged:
            return previous["path"]
        try:
            if not desired_rel:
                base = sanitize_name(download.filename or out_key.rsplit(":", 1)[-1], windows=self.windows)
                base = ensure_extension(
                    base, download.content_type, mime, fallback_name=download.filename, windows=self.windows
                )
                desired_rel = join_rel(fallback_dir, base)
            else:
                p = PurePosixPath(desired_rel)
                with_ext = ensure_extension(
                    p.name, download.content_type, mime, fallback_name=download.filename, windows=self.windows
                )
                desired_rel = str(p.with_name(with_ext))
            file_mtime = parse_time(modified) or _parse_http_time(download.last_modified)
            full_url = self.client.url(url) if "://" not in url else url
            outcome, rel = self.place(
                out_key, desired_rel, download.path, download.sha256, download.size,
                mtime=file_mtime, source_url=full_url,
            )
            self.state.set_validators(out_key, download.etag, download.last_modified)
        finally:
            if download.path.exists():
                download.path.unlink()
        self.save_placed()
        if outcome == "new":
            report.new_files.append(rel)
        elif outcome == "updated":
            report.updated_files.append(rel)
        return rel

    def write_note(
        self,
        out_key: str,
        desired_rel: str,
        text: str,
        report: CourseReport,
        kind: str,
        modified: str | None = None,
    ) -> str:
        """Save a note as a PDF and a hidden Markdown copy beside it; return the PDF's path.

        The Markdown text is the note's source: the PDF is drawn from it, and it is
        kept (hidden, see ``markdown_twin``) for features that read notes. Only the
        PDF counts in the report. A note an older version saved as a visible ``.md``
        is hidden the first time it is written again, never deleted.
        """
        md_key = markdown_key(out_key)
        if not self.dry_run:
            self.hide_legacy_note(out_key, md_key)
        note_mtime = parse_time(modified)
        rel = self.write_output(out_key, desired_rel, lambda: render_pdf(text), report, kind, mtime=note_mtime)
        self.write_output(
            md_key, markdown_twin(rel), lambda: text.encode("utf-8"), None, kind, hidden=True, mtime=note_mtime
        )
        self.save_placed()
        return rel

    def hide_legacy_note(self, out_key: str, md_key: str) -> None:
        """Turn the visible "Name.md" an older version recorded as ``out_key`` into the hidden copy.

        The file is renamed to ".Name.md" and its record moves to ``md_key``, so the
        PDF is written as a new file and the in-place update applies to the copy.
        """
        previous = self.state.output(out_key)
        if not previous or not previous["path"].endswith(".md") or self.state.output(md_key):
            return
        old_rel = previous["path"]
        hidden = markdown_twin(old_rel)
        source = self.dest / old_rel
        if source.is_file():
            hidden, adopt = self.free_path(md_key, hidden, sha256_file(source))
            if adopt:
                source.unlink()  # an identical hidden copy is already there
            else:
                os.rename(source, self.dest / hidden)
                set_hidden(self.dest / hidden, True)
        self.state.move_output(out_key, md_key)
        self.state.move_file(old_rel, hidden)

    def write_output(
        self,
        out_key: str,
        desired_rel: str,
        render,
        report: CourseReport | None,
        kind: str,
        hidden: bool = False,
        mtime: datetime | None = None,
    ) -> str:
        """Write generated content (``render()`` gives its bytes) as ``out_key``; return its path.

        Unlike downloads, a changed note replaces the recorded file in place. With
        ``report`` None nothing is reported; ``hidden`` hides the file on Windows.
        """
        data = render()
        sha = hashlib.sha256(data).hexdigest()
        previous = self.state.output(out_key)
        if self.dry_run:
            if previous and PurePosixPath(previous["path"]).suffix != PurePosixPath(desired_rel).suffix:
                previous = None  # an older version's Markdown note, not this PDF
            if report is not None:
                if previous is None or not self.present(out_key):
                    getattr(report, f"new_{kind}").append(previous["path"] if previous else desired_rel)
                elif previous["sha256"] != sha:
                    getattr(report, f"updated_{kind}").append(previous["path"])
            return previous["path"] if previous else desired_rel
        target_dir = self.staging_dir(self.dest / PurePosixPath(desired_rel).parent)
        fd, tmp = tempfile.mkstemp(prefix=PARTIAL_PREFIX, suffix=PARTIAL_SUFFIX, dir=target_dir)
        set_hidden(Path(tmp), True)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        tmp_path = Path(tmp)
        try:
            outcome, rel = self.place(
                out_key, desired_rel, tmp_path, sha, len(data),
                replace_in_place=True, hidden=hidden, mtime=mtime,
            )
        finally:
            if tmp_path.exists():
                tmp_path.unlink()
        if report is not None:
            if outcome == "new":
                getattr(report, f"new_{kind}").append(rel)
            elif outcome == "updated":
                getattr(report, f"updated_{kind}").append(rel)
        return rel

    def place(
        self,
        out_key: str,
        desired_rel: str,
        tmp: Path,
        sha: str,
        size: int,
        replace_in_place: bool = False,
        hidden: bool = False,
        mtime: datetime | None = None,
        source_url: str | None = None,
    ) -> tuple[str, str]:
        """Move a freshly fetched file into place without ever clobbering local work.

        Returns (outcome, relative path) with outcome "new", "updated" or "unchanged".
        * Same content as last time: nothing is written, unless our copy is gone
          or broken (``state.intact``); then it is put back ("new").
        * Changed on Blackboard and our copy is untouched (or broken): it is replaced.
        * Changed on Blackboard but the student edited our copy: the new version
          is saved beside it as "name (2).ext"; nothing is deleted. With
          replace_in_place (notes) the new version instead replaces the recorded
          path. A copy that is gone is recreated at its recorded path when the
          name is still free.
        * An identical file already sitting at the target is adopted as-is.
        ``hidden`` keeps the placed file hidden on Windows (the Markdown copy of a note).
        """
        if self.windows:
            desired_rel = fit_windows_path(self.dest, desired_rel)
        previous = self.state.output(out_key)
        if previous:
            prev_abs = self.dest / previous["path"]
            if previous["sha256"] == sha:
                if not intact(prev_abs, previous):
                    self._finish_place(tmp, prev_abs, hidden, mtime, source_url)
                    self.record_placed(out_key, previous["path"], sha, size)
                    return "new", previous["path"]
                return "unchanged", previous["path"]
            # The modification time is still ours: whatever changed the bytes, it was not the student.
            if prev_abs.is_file() and (not intact(prev_abs, previous) or untouched(prev_abs, previous)
                                       or sha256_file(prev_abs) == previous["sha256"]):
                self._finish_place(tmp, prev_abs, hidden, mtime, source_url)
                self.record_placed(out_key, previous["path"], sha, size)
                return "updated", previous["path"]
            if replace_in_place and not prev_abs.is_dir():
                self._finish_place(tmp, prev_abs, hidden, mtime, source_url)
                self.record_placed(out_key, previous["path"], sha, size)
                return "updated", previous["path"]
            rel, adopt = self.free_path(out_key, desired_rel, sha)
            if not adopt:
                self._finish_place(tmp, self.dest / rel, hidden, mtime, source_url)
            self.record_placed(out_key, rel, sha, size)
            if rel != previous["path"] and prev_abs.is_file():
                self.state.keep_edited_original(previous["path"])
            return "updated", rel

        rel, adopt = self.free_path(out_key, desired_rel, sha)
        if not adopt:
            self._finish_place(tmp, self.dest / rel, hidden, mtime, source_url)
        self.record_placed(out_key, rel, sha, size)
        return ("unchanged" if adopt else "new"), rel

    def _finish_place(
        self,
        tmp: Path,
        target: Path,
        hidden: bool,
        mtime: datetime | None,
        source_url: str | None,
    ) -> None:
        """Move ``tmp`` to ``target``, tag Mark of the Web on Windows, then stamp ``mtime``."""
        self._move_into(tmp, target, hidden)
        if source_url:
            mark_of_the_web(target, source_url)
        if mtime is not None:
            _apply_mtime(target, mtime)

    def record_placed(self, out_key: str, rel: str, sha: str, size: int) -> None:
        """Record the file now at ``rel`` with the modification time it has as we wrote it."""
        try:
            mtime_ns = (self.dest / rel).stat().st_mtime_ns
        except OSError:
            mtime_ns = None
        self.state.record_output(out_key, rel, sha, size, mtime_ns)
        self._placed = True

    def free_path(self, out_key: str, desired_rel: str, sha: str) -> tuple[str, bool]:
        """First "name", "name (2)", ... that is free; (path, adopt-existing-identical)."""
        n = 1
        candidate = desired_rel
        while True:
            owner = self.state.owner_of(candidate)
            target = self.dest / candidate
            if owner is None or owner == out_key:
                if not target.exists():
                    return candidate, False
                if owner is None and target.is_file() and sha256_file(target) == sha:
                    return candidate, True
            n += 1
            candidate = numbered_variant(desired_rel, n, windows=self.windows)

    def staging_dir(self, target_dir: Path) -> Path:
        """Where a file for ``target_dir`` is written before it is put in place.

        That is ``target_dir`` itself or its nearest existing parent folder (the
        same drive, so placing it is a rename). Folders are only created when a
        file is put into them (``_move_into``): a course or a Blackboard folder
        without files leaves no empty folder behind.
        """
        folder = target_dir
        while not folder.is_dir():
            if folder == self.dest or self.dest not in folder.parents:
                self.dest.mkdir(parents=True, exist_ok=True)
                return self.dest
            folder = folder.parent
        return folder

    @staticmethod
    def _move_into(tmp: Path, target: Path, hidden: bool = False) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        set_hidden(tmp, hidden)  # the attribute follows the file to its final name
        os.replace(tmp, target)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_sync(
    config: Config,
    client: BlackboardClient,
    all_terms: bool = False,
    course_filters: list[str] | None = None,
    dry_run: bool = False,
    user_id: str | None = None,
    now: datetime | None = None,
    lock_held: bool = False,
    confirm_first: bool = False,
) -> SyncReport:
    """Mirror the current courses.

    A course the student unticked in Dersler (``courses.py``) is skipped
    entirely; the file is read again before each course, so unticking one while
    a sync runs takes effect for the courses still to come.

    ``lock_held`` says the caller holds ``run_lock``, so no other
    sync is running and every ``.bbsync-*.partial`` file in the destination is
    left over from a run that was killed. Without it only the old ones are removed.

    ``confirm_first`` (the desktop apps): on the first sync at a school, when the
    term choice is not clear (``term_confirm``), nothing is downloaded or saved; the
    report has status ``confirm`` and the terms and courses found, for the app to ask.
    """
    from blackboard_sync import term_confirm  # it builds on this module
    from blackboard_sync.courses import effective_disabled  # it builds on this module's State

    now = now or datetime.now(timezone.utc)
    report = SyncReport(started_at=_now_iso(), dry_run=dry_run, dest=str(config.root))
    state = State.load(config.state_file, backup=not dry_run)
    if state.recovery:
        report.warnings.append(state.recovery)
    if not dry_run:
        _prune_old_tracked_partials(state, config.root)
        remove_stale_partials(
            config.root,
            max_age=timedelta(0) if lock_held else STALE_PARTIAL_AGE,
            keep=state.partial_paths(config.root),
        )
    # Before ``Syncer`` claims the state for the school in use (``State.use_school``).
    ask = (confirm_first and not dry_run and not all_terms and not course_filters
           and not term_confirm.has_school_state(state, config.base_url)
           and term_confirm.school_of(config.base_url) not in term_confirm.load_confirmed(config))
    syncer = Syncer(client, config, state, dry_run=dry_run)
    me = client.me()  # also the cheapest way to prove the session still works
    user_id = me.get("id") or user_id
    if not user_id:
        raise LoginRequired(tr("Blackboard did not identify the signed-in user."))
    terms, courses = syncer.discover(
        user_id,
        all_terms=all_terms,
        course_filters=course_filters,
        now=now,
        warnings=report.warnings,
    )
    card = term_confirm.proposal(config.base_url, terms, courses) if ask else None
    if card is not None:
        # Nothing is written: no file, no state.json, so the next sync asks again until confirmed.
        log.info("First sync at %s: the term is not clear (%s); asking first", card["school"],
                 ", ".join(card["reasons"]))
        report.status, report.confirm, report.message = "confirm", card, term_confirm.T_WAITING
        report.terms = [t.name for t in terms]
        report.finished_at = _now_iso()
        return report
    everything = not all_terms and not course_filters
    # Dersler lists every current course, the unticked ones too. "termless" is stored, so nothing
    # compares the English folder name "No term" (courses.default_off).
    found = {c.id: {"code": c.code, "title": course_code_and_title(c.course_id, c.name)[1],
                    "term": c.term_name, "folder": c.rel_dir, "termless": not c.term_id} for c in syncer.current_courses}
    if everything and not dry_run and found != state.courses:
        state.courses = found
        state.dirty = True
    disabled = effective_disabled(config, found)
    discovered = bool(courses)
    courses = [c for c in courses if c.id not in disabled]
    if everything and not dry_run:
        selected_ids = {c.id for c in courses}
        active = {key: value for key, value in state.deadline_courses.items() if key in selected_ids}
        if active != state.deadline_courses:
            state.deadline_courses = active
            state.dirty = True
    if not dry_run:
        state.record_current_courses(list(found))
    for course in courses:
        syncer.migrate_course_folder(course, report.warnings)
    if not dry_run:
        state.checkpoint(force=True)  # a renamed folder must never be left with stale recorded paths
    if not discovered and course_filters:
        report.warnings.append("No courses found for the selected term.")
    elif not discovered:
        # Not silent: the sync result says so, and the app shows it (``menubar.model``).
        report.message = tr("No courses found on Blackboard, so the current term could not be determined. "
                            "Your courses will be synced as soon as Blackboard lists them.")
        report.warnings.append(report.message)
    synced_ids = set()
    try:
        for course in courses:
            if course.id in effective_disabled(config, found):
                log.info("Skipping %s: unticked in Dersler", course.rel_dir)
                continue
            log.info("Syncing %s", course.rel_dir)
            report.courses.append(syncer.sync_course(course))
            synced_ids.add(course.id)
            syncer.checkpoint_now()  # keep progress even if a later course fails
    finally:
        syncer.checkpoint_now()
        report.network_drops = syncer.network_drops
        report.unstable_network = syncer.network_drops >= UNSTABLE_NETWORK_DROPS
        if state.save_error:
            report.warnings.append(
                f"Could not save progress to {state.path.name} ({state.save_error}); "
                "files downloaded in this run may be fetched again next time."
            )
        report.finished_at = _now_iso()
    report.terms = [t.name for t in terms if any(c.id in synced_ids for c in t.courses)]
    return report
