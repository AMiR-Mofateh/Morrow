"""Inbox, Upcoming, Logbook, single project and projects overview pages."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget

from .. import icons, theme
from ...core.dates import WEEKDAY_NAMES, format_duration, humanize_date, month_day, short_date
from ..tasks_ui import Header, ListOptions, MoreRow, QuickAddLine, TaskListView
from ..widgets import Button, Chip, ColorDot, ElidedLabel, EmptyState, IconButton, Menu, ProgressBar, \
    clear_layout, label, section_label
from .base import Page, ScrollPage


class _ListPage(Page):
    TOPICS = {"tasks", "projects", "sessions", "settings"}
    empty_icon = "inbox"
    empty_title = ""
    empty_text = ""

    def __init__(self, ctx, title: str, subtitle: str, quick_placeholder: str | None, defaults=None):
        super().__init__(ctx)
        self.head, self.title_label, self.subtitle = self.make_header(title, subtitle)
        new_btn = Button("New task", "plus", "primary")
        new_btn.setToolTip("New task (Ctrl+N)")
        new_btn.clicked.connect(lambda: ctx.window.open_quick_add(self.defaults()))
        self.head.addWidget(new_btn, 0, Qt.AlignmentFlag.AlignTop)
        self._defaults = defaults or (lambda: {})
        self.quick = None
        if quick_placeholder:
            self.quick = QuickAddLine(ctx, quick_placeholder, self.defaults)
            self.root.addWidget(self.quick)
        self.list = TaskListView(ctx)
        self.list.activated_task.connect(lambda tid: ctx.window.show_task(tid))
        self.list.headerClicked.connect(self.on_header_clicked)
        self.list.moreRequested.connect(self.on_more)
        self.root.addWidget(self.list, 1)
        self.empty = EmptyState(self.empty_icon, self.empty_title, self.empty_text)
        self.empty.hide()
        self.root.addWidget(self.empty, 1)

    def defaults(self) -> dict:
        return self._defaults()

    def focus_primary(self) -> None:
        if self.quick is not None:
            self.quick.focus()
        else:
            self.list.setFocus()

    def on_header_clicked(self, key: str) -> None:
        pass

    def on_more(self) -> None:
        pass

    def show_rows(self, rows: list) -> None:
        self.list.set_rows(rows, self.ctx.today())
        has = any(not isinstance(r, Header) for r in rows)
        self.list.setVisible(has)
        self.empty.setVisible(not has)


class InboxPage(_ListPage):
    route = "inbox"
    empty_icon = "inbox"
    empty_title = "Inbox zero"
    empty_text = "Capture anything that's on your mind here, then move it into a project or schedule it."

    def __init__(self, ctx):
        super().__init__(ctx, "Inbox", "Tasks that don't belong to a project yet",
                         "Capture a task — it lands here until you sort it")
        self.list.options = ListOptions(show_project=False, date_mode="smart")

    def refresh(self) -> None:
        tasks = self.ctx.store.list_inbox(self.ctx.today())
        self.subtitle.setText(f"{len(tasks)} task{'s' if len(tasks) != 1 else ''} without a project"
                              if tasks else "Tasks that don't belong to a project yet")
        self.show_rows(list(tasks))


class UpcomingPage(_ListPage):
    route = "upcoming"
    empty_icon = "upcoming"
    empty_title = "Nothing on the horizon"
    empty_text = "Tasks you schedule for later days appear here, grouped by date."

    def __init__(self, ctx):
        super().__init__(ctx, "Upcoming", "What's coming up next",
                         "Plan ahead — e.g. “Dentist friday” or “Report due dec 20”",
                         lambda: {"when_date": ctx.today() + timedelta(days=1)})
        self.list.options = ListOptions(show_project=True, date_mode="due")

    def refresh(self) -> None:
        today = self.ctx.today()
        tasks = self.ctx.store.list_upcoming(today)
        groups: dict = {}
        later = []
        for t in tasks:
            d = t.effective_date
            if d is None:
                continue
            if (d - today).days <= 14:
                groups.setdefault(d, []).append(t)
            else:
                later.append(t)
        rows: list = []
        for d in sorted(groups):
            items = groups[d]
            days = (d - today).days
            if days == 1:
                title, sub = "Tomorrow", short_date(d, today)
            elif days < 7:
                title, sub = WEEKDAY_NAMES[d.weekday()], month_day(d)
            else:
                title, sub = short_date(d, today), ""
            rows.append(Header(f"d{d.isoformat()}", title, len(items), "accent" if days == 1 else "normal", sub))
            rows.extend(items)
        if later:
            rows.append(Header("later", "Later", len(later)))
            rows.extend(later)
        self.subtitle.setText(f"{len(tasks)} scheduled task{'s' if len(tasks) != 1 else ''}" if tasks
                              else "What's coming up next")
        self.show_rows(rows)


class LogbookPage(_ListPage):
    route = "logbook"
    empty_icon = "logbook"
    empty_title = "No completed tasks yet"
    empty_text = "Everything you finish is collected here — a record of your progress."
    PAGE = 300

    def __init__(self, ctx):
        super().__init__(ctx, "Logbook", "Everything you've completed", None)
        self.list.options = ListOptions(show_project=True, date_mode="none")
        self._limit = self.PAGE

    def on_more(self) -> None:
        self._limit += self.PAGE
        self.mark_dirty()

    def refresh(self) -> None:
        store = self.ctx.store
        today = self.ctx.today()
        total = store.count_logbook()
        tasks = store.list_logbook(self._limit)
        rows: list = []
        current = None
        for t in tasks:
            d = t.completed_at.date() if t.completed_at else None
            if d != current:
                current = d
                if d is None:
                    title = "Earlier"
                elif d == today:
                    title = "Today"
                elif d == today - timedelta(days=1):
                    title = "Yesterday"
                else:
                    title = short_date(d, today)
                rows.append(Header(f"d{d}", title))
            rows.append(t)
        if total > len(tasks):
            rows.append(MoreRow(f"Show older tasks ({total - len(tasks)} more)"))
        self.subtitle.setText(f"{total} completed task{'s' if total != 1 else ''}" if total
                              else "Everything you've completed")
        self.show_rows(rows)


class ProjectPage(_ListPage):
    route = "project"
    TOPICS = {"tasks", "projects", "sessions", "goals", "settings"}
    empty_icon = "folder"
    empty_title = "No open tasks"
    empty_text = "Break the project into small, concrete next steps. Add the first one above."

    def __init__(self, ctx):
        self.project_id: int | None = None
        super().__init__(ctx, "Project", "", "Add a task to this project",
                         lambda: {"project_id": self.project_id})
        self.list.options = ListOptions(show_project=False, date_mode="smart")
        self._done_collapsed = True
        self.dot = ColorDot(theme.TEXT_3, 12, 18)
        self.dot.setContentsMargins(0, 0, 0, 0)
        dot_box = QVBoxLayout()
        dot_box.setContentsMargins(0, 9, 0, 0)
        dot_box.addWidget(self.dot)
        dot_box.addStretch(1)
        self.head.insertLayout(0, dot_box)
        self.head.insertSpacing(1, 4)
        self.menu_btn = IconButton("more", "Project options", 32, 18)
        self.menu_btn.clicked.connect(self._menu)
        self.head.insertWidget(self.head.count() - 1, self.menu_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.meta_row = QHBoxLayout()
        self.meta_row.setSpacing(8)
        self.root.insertLayout(1, self.meta_row)
        self.notes = label("", tone="muted", wrap=True)
        self.notes.hide()
        self.root.insertWidget(2, self.notes)

    def set_project(self, project_id: int) -> None:
        if project_id != self.project_id:
            self.project_id = project_id
            self._done_collapsed = True
        self.mark_dirty()
        self._refresh_if_dirty()

    def on_header_clicked(self, key: str) -> None:
        if key == "done":
            self._done_collapsed = not self._done_collapsed
            self.mark_dirty()

    def _menu(self) -> None:
        if self.project_id is None:
            return
        p = self.ctx.store.get_project(self.project_id)
        if p is None:
            return
        w = self.ctx.window
        menu = Menu(self)
        menu.addAction(icons.icon("edit", theme.TEXT_2), "Edit project…").triggered.connect(
            lambda: w.open_project_editor(p.id))
        menu.addAction(icons.icon("chevron-up", theme.TEXT_2), "Move up in sidebar").triggered.connect(
            lambda: self.ctx.store.move_project(p.id, -1))
        menu.addAction(icons.icon("chevron-down", theme.TEXT_2), "Move down in sidebar").triggered.connect(
            lambda: self.ctx.store.move_project(p.id, 1))
        menu.addSeparator()
        if p.archived:
            menu.addAction(icons.icon("archive", theme.TEXT_2), "Restore from archive").triggered.connect(
                lambda: self.ctx.store.update_project(p.id, archived=False))
        else:
            menu.addAction(icons.icon("archive", theme.TEXT_2), "Archive project").triggered.connect(
                lambda: w.archive_project(p.id))
        menu.addAction(icons.icon("trash", theme.DANGER), "Delete project…").triggered.connect(
            lambda: w.delete_project(p.id))
        menu.exec(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))

    def refresh(self) -> None:
        store = self.ctx.store
        if self.project_id is None:
            return
        p = store.get_project(self.project_id)
        if p is None:
            self.ctx.window.navigate("today")
            return
        today = self.ctx.today()
        self.title_label.setText(p.name + ("  (archived)" if p.archived else ""))
        self.dot.set_color(p.color)
        total = p.open_count + p.done_count
        parts = [f"{p.open_count} open", f"{p.done_count} completed"]
        if p.focus_seconds:
            parts.append(f"{format_duration(p.focus_seconds)} focused")
        self.subtitle.setText("  ·  ".join(parts))
        self.subtitle.setVisible(True)
        clear_layout(self.meta_row)
        if total:
            bar = ProgressBar(p.done_count / total, p.color, 4)
            bar.setFixedWidth(160)
            self.meta_row.addWidget(bar)
            pct = label(f"{round(p.done_count / total * 100)}% done", tone="faint")
            self.meta_row.addWidget(pct)
        if p.goal_id:
            g = store.get_goal(p.goal_id)
            if g:
                chip = Chip(f"Goal · {g.title}", "accent")
                chip.setCursor(Qt.CursorShape.PointingHandCursor)
                chip.mousePressEvent = lambda e, gid=g.id: self.ctx.window.show_goal(gid)  # type: ignore
                self.meta_row.addWidget(chip)
        self.meta_row.addStretch(1)
        self.notes.setText(p.notes)
        self.notes.setVisible(bool(p.notes.strip()))
        open_tasks = store.list_project_tasks(p.id, today)
        rows: list = list(open_tasks)
        if p.done_count:
            done = [] if self._done_collapsed else store.list_project_tasks(p.id, today, done=True, limit=200)
            rows.append(Header("done", "Completed", p.done_count, collapsible=True, collapsed=self._done_collapsed))
            rows.extend(done)
        self.list.set_rows(rows, today)
        self.list.setVisible(bool(rows))
        self.empty.setVisible(not open_tasks and not p.done_count)


# ============================================================================ overview
class ProjectsPage(ScrollPage):
    route = "projects"
    TOPICS = {"projects", "tasks", "sessions", "goals"}

    def __init__(self, ctx):
        super().__init__(ctx, max_width=980)
        head, _, self.subtitle = self.make_header("Projects", "Everything you're working towards, in one place")
        b = Button("New project", "plus", "primary")
        b.clicked.connect(lambda: ctx.window.open_project_editor())
        head.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(8)
        self.body.addLayout(self.list_box)
        self.body.addStretch(1)

    def refresh(self) -> None:
        clear_layout(self.list_box)
        projects = self.ctx.store.list_projects(include_archived=True)
        active = [p for p in projects if not p.archived]
        archived = [p for p in projects if p.archived]
        goals = {g.id: g.title for g in self.ctx.store.list_goals(("active", "achieved", "archived"))}
        self.subtitle.setText(f"{len(active)} active project{'s' if len(active) != 1 else ''}"
                              + (f" · {len(archived)} archived" if archived else ""))
        if not projects:
            self.list_box.addWidget(EmptyState(
                "folder", "No projects yet", "Projects group related tasks — a thesis, a client, a home renovation. "
                "Link them to goals to see your focus time add up.", "New project",
                lambda: self.ctx.window.open_project_editor()))
            return
        for p in active:
            self.list_box.addWidget(_ProjectRow(self.ctx, p, goals.get(p.goal_id)))
        if archived:
            self.list_box.addSpacing(14)
            self.list_box.addWidget(section_label(f"Archived · {len(archived)}"))
            for p in archived:
                self.list_box.addWidget(_ProjectRow(self.ctx, p, goals.get(p.goal_id)))


class _ProjectRow(QFrame):
    def __init__(self, ctx, p, goal_title):
        super().__init__()
        self.ctx = ctx
        self.pid = p.id
        self.setObjectName("ProjectRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"#ProjectRow {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                           f" border-radius: 10px; }} #ProjectRow:hover {{ border-color: {theme.BORDER_STRONG};"
                           f" background: #131318; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 10, 12)
        lay.setSpacing(14)
        lay.addWidget(ColorDot(p.color, 11))
        col = QVBoxLayout()
        col.setSpacing(3)
        name = ElidedLabel(p.name)
        name.setFont(theme.font(14, QFont.Weight.DemiBold))
        if p.archived:
            name.setProperty("tone", "muted")
        col.addWidget(name)
        meta = [f"{p.open_count} open", f"{p.done_count} done"]
        if p.focus_seconds:
            meta.append(f"{format_duration(p.focus_seconds)} focused")
        if goal_title:
            meta.append(f"Goal: {goal_title}")
        col.addWidget(label("  ·  ".join(meta), tone="faint"))
        lay.addLayout(col, 1)
        total = p.open_count + p.done_count
        bar = ProgressBar(p.done_count / total if total else 0, p.color, 4)
        bar.setFixedWidth(140)
        lay.addWidget(bar)
        pct = label(f"{round(p.done_count / total * 100)}%" if total else "—", tone="muted")
        pct.setFixedWidth(40)
        pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(pct)
        more = IconButton("more", "Options", 30, 16)
        more.clicked.connect(lambda: self._menu(more, p))
        lay.addWidget(more)

    def _menu(self, anchor, p) -> None:
        w = self.ctx.window
        menu = Menu(self)
        menu.addAction("Open").triggered.connect(lambda: w.navigate(f"project:{p.id}"))
        menu.addAction("Edit project…").triggered.connect(lambda: w.open_project_editor(p.id))
        if p.archived:
            menu.addAction("Restore from archive").triggered.connect(
                lambda: self.ctx.store.update_project(p.id, archived=False))
        else:
            menu.addAction("Archive").triggered.connect(lambda: w.archive_project(p.id))
        menu.addSeparator()
        menu.addAction(icons.icon("trash", theme.DANGER), "Delete…").triggered.connect(lambda: w.delete_project(p.id))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.ctx.window.navigate(f"project:{self.pid}")
