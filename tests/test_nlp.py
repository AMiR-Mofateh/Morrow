from datetime import date, timedelta

import pytest

from morrow.core import nlp

TODAY = date(2026, 12, 9)  # a Wednesday
PROJECTS = [(1, "Atlas Website"), (2, "Thesis"), (3, "Home & Life")]


def p(text, **kw):
    return nlp.parse(text, TODAY, PROJECTS, **kw)


def test_plain_title_untouched():
    r = p("Write the quarterly report")
    assert r.title == "Write the quarterly report"
    assert r.when_date is None and r.due_date is None and r.priority is None


@pytest.mark.parametrize("word,delta", [("today", 0), ("tonight", 0), ("tomorrow", 1), ("tmr", 1)])
def test_relative_words(word, delta):
    r = p(f"Call the bank {word}")
    assert r.title == "Call the bank"
    assert r.when_date == TODAY + timedelta(days=delta)


def test_weekday_names():
    assert p("Gym friday").when_date == date(2026, 12, 11)
    assert p("Gym on mon").when_date == date(2026, 12, 14)
    assert p("Review wednesday").when_date == date(2026, 12, 16)  # bare weekday = next occurrence
    assert p("Review this wednesday").when_date == TODAY


def test_bare_abbreviations_are_not_dates():
    r = p("Study for the sat exam")
    assert r.when_date is None
    assert r.title == "Study for the sat exam"


def test_names_are_not_dates():
    r = p("Call Tom about the draft")
    assert r.when_date is None and r.title == "Call Tom about the draft"


def test_month_dates_and_iso():
    assert p("Party dec 24").when_date == date(2026, 12, 24)
    assert p("Party 24 december").when_date == date(2026, 12, 24)
    assert p("Trip 2027-03-02").when_date == date(2027, 3, 2)
    # far past dates roll into next year
    assert p("Taxes jan 15").when_date == date(2027, 1, 15)


def test_in_n_days_and_next_week():
    assert p("Ping Sara in 3 days").when_date == TODAY + timedelta(days=3)
    assert p("Retro in 2 weeks").when_date == TODAY + timedelta(weeks=2)
    assert p("Plan next week").when_date == date(2026, 12, 14)
    assert p("Plan next week", first_weekday=5).when_date == date(2026, 12, 12)


def test_due_dates():
    r = p("Submit form due friday")
    assert r.due_date == date(2026, 12, 11) and r.when_date is None
    assert r.title == "Submit form"
    r = p("Essay tomorrow by dec 20")
    assert r.when_date == TODAY + timedelta(days=1)
    assert r.due_date == date(2026, 12, 20)
    assert r.title == "Essay"


def test_project_tags_priority_estimate():
    r = p("Hero copy #atlas @copy @Writing !high ~1h30m")
    assert r.title == "Hero copy"
    assert r.project_id == 1 and r.project_name == "Atlas Website"
    assert r.tags == ["copy", "Writing"]
    assert r.priority == 3
    assert r.estimate_min == 90


def test_project_matching_ignores_spaces_and_symbols():
    assert p("Fix sink #home&life").project_id == 3
    assert p("Notes #thesis").project_id == 2


def test_unknown_project_stays_in_title():
    r = p("Ship it #mars")
    assert r.project_id is None and r.unknown_project == "mars"
    assert "#mars" in r.title


def test_issue_numbers_are_not_projects():
    r = p("Fix bug #123")
    assert r.title == "Fix bug #123" and r.unknown_project is None


@pytest.mark.parametrize("token,prio", [("!!!", 3), ("!!", 2), ("!low", 1), ("p1", 3), ("p3", 1), ("!m", 2)])
def test_priority_tokens(token, prio):
    assert p(f"Task {token}").priority == prio


def test_estimates():
    assert p("Read ~45m").estimate_min == 45
    assert p("Read ~2h").estimate_min == 120
    assert p("Read ~1.5h").estimate_min == 90
    assert p("Read ~30").estimate_min == 30


def test_repeat_rules():
    r = p("Water plants every monday")
    assert r.repeat_rule == "weekly" and r.when_date == date(2026, 12, 14)
    assert r.title == "Water plants"
    r = p("Standup every weekday")
    assert r.repeat_rule == "weekdays" and r.when_date == TODAY
    r = p("Rent monthly due dec 28")
    assert r.repeat_rule == "monthly" and r.due_date == date(2026, 12, 28)
    r = p("Backup every 2 weeks")
    assert r.repeat_rule == "weekly" and r.repeat_interval == 2


def test_someday_and_chips():
    r = p("Learn piano someday")
    assert r.someday and r.when_date is None
    r = p("Draft tomorrow #thesis !!")
    kinds = [k for k, _ in r.chips(TODAY)]
    assert kinds == ["when", "project", "priority"]


def test_email_is_not_a_tag():
    r = p("Write to ali@example.com")
    assert r.tags == [] and r.title == "Write to ali@example.com"
