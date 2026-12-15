"""The Settings page as data: which sections and rows it has, and what changes while the app runs."""

from dataclasses import fields

from blackboard_sync import APP_DISPLAY_NAME, uninstall
from blackboard_sync.menubar import settings_form as f
from blackboard_sync.menubar.settings_form import (
    SECTION_AI,
    CONTROL_BUTTON,
    CONTROL_FIELD,
    CONTROL_POPUP,
    CONTROL_SWITCH,
    SECTION_ACCOUNT,
    SECTION_APPEARANCE,
    SECTION_DANGER,
    SECTION_FOLDER,
    SECTION_ORDER,
    SECTION_SYNC,
    SECTION_UPDATES,
    SECTIONS,
    FormValues,
    WindowStatus,
    row_states,
    settings_sections,
)
from blackboard_sync.menubar.settings_form import SECTION_NOTEBOOKLM


def test_the_notebooklm_section_has_connection_controls_and_footer():
    assert SECTION_NOTEBOOKLM not in [section.key for section in settings_sections(appearance=True)]
    section = next(s for s in settings_sections(notebooklm=True) if s.key == SECTION_NOTEBOOKLM)
    assert [row.key for row in section.rows] == ["notebooklm_auto", "notebooklm_disconnect"]
    assert section.rows[0].title == "Add new files to Gemini Notebook after each sync"
    assert section.footer == "Unofficial connection: it may stop working if Google changes Gemini Notebook."
    assert [row.detail for row in section.rows] == ["", "Files in Gemini Notebook stay there."]


def all_rows():
    return [row for section in settings_sections(notebooklm=True, auto_relogin=True) for row in section.rows]


def test_the_sections_come_in_the_planned_order_and_there_is_no_google_calendar_section():
    assert SECTION_ORDER == (SECTION_ACCOUNT, SECTION_SYNC, SECTION_APPEARANCE, SECTION_NOTEBOOKLM,
                             SECTION_AI, SECTION_FOLDER, SECTION_UPDATES, SECTION_DANGER)
    assert "calendar" not in SECTIONS
    assert [section.key for section in settings_sections()] == [
        SECTION_ACCOUNT, SECTION_SYNC, SECTION_AI, SECTION_FOLDER, SECTION_UPDATES, SECTION_DANGER]
    assert [section.title for section in settings_sections()] == [
        "Account", "Sync", "AI assistant", "Folder", "Updates", "Danger zone"]
    # Appearance (the theme) only where the window can change it: the Windows WebView2 window.
    assert [section.key for section in settings_sections(appearance=True)][:3] == [
        SECTION_ACCOUNT, SECTION_SYNC, SECTION_APPEARANCE]
    assert [row.key for row in SECTIONS[SECTION_APPEARANCE].rows] == ["theme"]


def test_the_rows_of_each_section():
    rows = {section.key: [row.key for row in section.rows] for section in settings_sections()}
    assert rows == {
        SECTION_ACCOUNT: ["base_url", "account"],
        SECTION_SYNC: ["interval", "autostart", "language"],
        SECTION_AI: ["ai_terminal", "ai_resume"],
        SECTION_FOLDER: ["dest"],
        SECTION_UPDATES: ["check_updates", "update"],
        SECTION_DANGER: ["uninstall"],
    }
    assert len({row.key for row in all_rows()}) == len(all_rows())  # keys name the controls


def test_every_form_value_has_exactly_one_row_and_no_setting_is_invented():
    edited = [row.field for row in all_rows() if row.field]
    # The form's own values: the school, folder, login item, update checks, interval, language, re-sign-in.
    assert sorted(edited) == sorted(field.name for field in fields(FormValues))
    assert len(edited) == len(set(edited))


def test_controls_match_what_they_edit():
    by_field = {row.field: row for row in all_rows() if row.field}
    assert by_field["base_url"].control == CONTROL_FIELD and by_field["dest"].control == CONTROL_FIELD
    assert by_field["dest"].button == "Choose…"  # the folder picker beside the path
    assert by_field["autostart"].control == by_field["check_updates"].control == CONTROL_SWITCH
    assert by_field["sync_interval_minutes"].control == by_field["language"].control == by_field["ai_terminal"].control == CONTROL_POPUP
    assert by_field["ai_resume"].control == CONTROL_SWITCH
    # What acts at once (or only chooses) has no field, so Save and Cancel never touch it.
    immediate = {row.key: row.control for row in all_rows() if not row.field}
    assert immediate == {"account": CONTROL_BUTTON, "update": CONTROL_BUTTON, "uninstall": CONTROL_BUTTON,
                         "notebooklm_disconnect": CONTROL_BUTTON}


def test_every_row_has_a_description_or_a_live_one():
    live = {"account", "update"}  # the status supplies their text
    for row in all_rows():
        assert row.title or row.key in live, row.key
        if row.key not in live | {"notebooklm_auto"}:  # its title says it all
            assert row.detail or row.control in (CONTROL_BUTTON,), row.key


def test_the_uninstall_row_is_the_only_destructive_one_and_it_is_last():
    assert [row.key for row in all_rows() if row.destructive] == ["uninstall"]
    assert [section.key for section in settings_sections() if section.danger] == [SECTION_DANGER]
    assert settings_sections()[-1].key == SECTION_DANGER
    row = SECTIONS[SECTION_DANGER].rows[0]
    assert (row.title, row.detail, row.button) == (f"Uninstall {APP_DISPLAY_NAME}", uninstall.MESSAGE, "Uninstall app…")


def test_ai_assistant_terminal_row_sits_above_resume_and_follows_detected_terminals(monkeypatch):
    from blackboard_sync import i18n

    rows = SECTIONS[SECTION_AI].rows
    assert [row.key for row in rows] == ["ai_terminal", "ai_resume"]
    assert rows[0].control == CONTROL_POPUP and rows[0].field == "ai_terminal"
    assert (rows[0].title, rows[0].detail) == ("Terminal", "The terminal app that opens for AI tools.")

    assert f.ai_terminal_choices(None) == ()
    assert f.ai_terminal_state(None, "") == f.RowState(enabled=False)
    assert f.ai_terminal_choices(frozenset({"terminal", "kitty"})) == (("terminal", "Terminal"), ("kitty", "kitty"))
    assert f.ai_terminal_state(frozenset({"terminal", "kitty"}), "ghostty") == f.RowState(
        detail="Ghostty wasn't found. Using Terminal instead.", enabled=True,
    )

    monkeypatch.setattr(i18n, "_language", "tr")
    assert i18n.tr(rows[0].title) == "Terminal"
    assert i18n.tr(rows[0].detail) == "Yapay zekâ araçlarının açılacağı terminal uygulaması."
    assert f.ai_terminal_state(frozenset({"terminal", "kitty"}), "ghostty").detail == (
        "Ghostty bulunamadı. Onun yerine Terminal kullanılıyor."
    )


def test_the_folder_note_and_the_hint_say_what_they_said_before():
    assert SECTIONS[SECTION_FOLDER].rows[0].detail == f.T_DEST_ROOT_NOTE
    assert SECTIONS[SECTION_FOLDER].footer == f.T_DEST_CHANGE_NOTE
    assert f.T_DEST_HINT == f"{f.T_DEST_ROOT_NOTE} {f.T_DEST_CHANGE_NOTE}"  # the Windows page still shows both in one


def status(**kwargs):
    values = dict(account="Signed in as Ada", account_warning=False, account_title="Sign out", account_action="logout",
                  account_enabled=True, version="Version 1.5.5", update_title="Check now", update_action="check_updates",
                  update_enabled=True)
    values.update(kwargs)
    return WindowStatus(**values)


def test_account_row_follows_who_is_signed_in():
    state = row_states(status())["account"]
    assert (state.title, state.button, state.enabled, state.warning) == ("Signed in as Ada", "Sign out", True, False)
    expired = row_states(status(account="Your session expired; sign in again.", account_warning=True,
                                account_title="Sign in", account_enabled=False))["account"]
    assert (expired.title, expired.button, expired.enabled, expired.warning) == (
        "Your session expired; sign in again.", "Sign in", False, True)


def test_the_account_row_is_only_where_there_is_no_account_popover():
    for mas in (False, True):
        sections = settings_sections(notebooklm=True, auto_relogin=True, mas=mas, account_row=False)
        assert [row.key for row in sections[0].rows] == ["base_url"]
        assert not any(row.key == "account" for section in sections for row in section.rows)
    assert "account" in [row.key for row in settings_sections()[0].rows]


def test_update_and_uninstall_rows():
    states = row_states(status(update_title="Update to 1.6.0", update_enabled=False, uninstall_enabled=True))
    assert (states["update"].title, states["update"].button, states["update"].enabled) == (
        "Version 1.5.5", "Update to 1.6.0", False)
    assert states["uninstall"].enabled
    assert not row_states(status())["uninstall"].enabled  # a sync or sign-in holds the job slot
