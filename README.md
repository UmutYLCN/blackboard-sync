<p align="center"><img src="assets/banner.png" alt="Blackboard Sync" width="100%"></p>

Downloads your Blackboard course content to your computer automatically.

> **Maintenance mode.** Blackboard Sync is finished: the current macOS (2.0.0) and Windows (Microsoft Store) versions are the final ones. No new versions or features are planned. Development continues in **UpCampus**.


## Features

- **Automatic downloads:** Checks Blackboard every hour in the background, downloads new files by itself and sends you a notification.
- **Tidy folders:** Files are saved in a **University** folder with Blackboard's own term and course structure.
- **NotebookLM (optional, Mac and Windows):** Add your course files to one notebook per course, automatically after each sync. Uses an unofficial connection. [Details](docs/USAGE.md#notebooklm-mac-and-windows).
- **AI study session (optional, Mac and Windows):** Click an installed tool (Claude Code, Gemini CLI or Codex) on Home to open it in your current term's folder, in the terminal you choose, continuing your last session there. [Details](docs/USAGE.md#ai-study-session-mac-and-windows).
- **Calendar:** See the due dates of assignments, exams and other graded work day by day, with the course name.
- **Announcements:** Every synced announcement from your current-term courses in one place, newest first; open the saved notes from there.
- **Courses:** Untick a course you don't want and it is no longer synced. The folder is a copy of Blackboard; deleted or damaged files come back by themselves.
- **Pause:** Stop syncing whenever you like and resume with one click.
- **One-click updates:** When a new version is out you get a notification; just press **Update**.
- **Six languages:** Pick the app's language in Settings: English, Türkçe, Español, Français, Deutsch or العربية (right to left).
- **Light or dark (Windows):** Follow Windows or pick a theme in Settings → Appearance.
- **Easy uninstall:** Remove the app and its data with one button in Settings.

## Installation

- **macOS:** [Download the latest `.dmg`](https://github.com/UmutYLCN/blackboard-sync/releases/latest), open it and drag the app into the **Applications** folder. Or with a single command in the terminal:

  ```sh
  curl -fsSL https://raw.githubusercontent.com/UmutYLCN/blackboard-sync/main/install.sh | sh
  ```

- **Windows:** [Install from the Microsoft Store](https://apps.microsoft.com/detail/9nxjcq5jl1kb). Windows downloads are no longer published on GitHub.

On first launch choose your school's address and the folder to save files in, then **Sign in**. See the [user guide](docs/USAGE.md) for details and terminal commands.

## Repository layout

| Path | What it is |
| --- | --- |
| `/` (root) | macOS app, **Blackboard Sync**. Released as a `.dmg` on [GitHub Releases](https://github.com/UmutYLCN/blackboard-sync/releases). |
| [`windows/`](windows/) | Windows app, published on the Microsoft Store as **Course Sync**. Source snapshot of the final Store version; it is not released on GitHub. |

## Privacy

You type your password only into your school's own sign-in page; the app never sees it and never stores it. The saved sign-in session stays on your computer and is sent only to your school’s Blackboard server.

Optional NotebookLM (Mac and Windows) sends your course files to Google, into your own notebooks, through an unofficial connection. The Google session stays in a private local file; Disconnect in Settings deletes it. Notebooks stay in your Google account.

The app contacts Blackboard, GitHub for supported builds' updates, and Google only when NotebookLM is connected. See the [privacy policy](site/privacy.html).

🌐 **Website:** [blackboardsyncapp.com](https://blackboardsyncapp.com/)

![Visitors](https://visitor-badge.laobi.icu/badge?page_id=UmutYLCN.blackboard-sync&left_text=visitors)

---

All rights reserved; the source is public for reference only. See [LICENSE](LICENSE).

Blackboard Sync is an independent project; it is not affiliated with or endorsed by Anthology Inc.
