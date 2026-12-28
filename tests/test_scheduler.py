import itertools
import random
from datetime import date, timedelta

from studybuddy.scheduler import Exam, make_plan

MONDAY = date(2027, 1, 4)


def exam(id, days, minutes, important=False):
    return Exam(id, f"E{id}", MONDAY + timedelta(days=days), minutes, important)


def planned(plan):
    totals = {}
    for _, blocks in plan["days"]:
        for e, minutes in blocks:
            totals[e.id] = totals.get(e.id, 0) + minutes
    return totals


def test_soonest_exam_comes_first():
    plan = make_plan([exam(1, 5, 60), exam(2, 2, 60)], MONDAY, [60] * 7)
    assert [(d, [e.id for e, _ in b]) for d, b in plan["days"]] == [
        (MONDAY, [2]), (MONDAY + timedelta(days=1), [1])]
    assert plan["short"] == []


def test_says_how_much_time_is_missing():
    plan = make_plan([exam(1, 2, 300)], MONDAY, [60] * 7)
    assert [(e.id, m) for e, m in plan["short"]] == [(1, 180)]


def test_important_exam_keeps_its_time():
    plan = make_plan([exam(1, 2, 120), exam(2, 2, 120, important=True)], MONDAY, [60] * 7)
    assert planned(plan) == {2: 120}
    assert [(e.id, m) for e, m in plan["short"]] == [(1, 120)]


def test_days_without_free_time_are_skipped():
    plan = make_plan([exam(1, 7, 60)], MONDAY, [0, 0, 0, 0, 0, 60, 0])
    assert [d.weekday() for d, _ in plan["days"]] == [5]


def test_time_already_studied_today_is_taken_off():
    plan = make_plan([exam(1, 2, 90)], MONDAY, [60] * 7, done_today=40)
    assert [b[0][1] for _, b in plan["days"]] == [20, 60]
    assert plan["short"][0][1] == 10


def test_exam_today_or_no_exams_gives_an_empty_plan():
    assert make_plan([exam(1, 0, 60)], MONDAY, [60] * 7) == {"days": [], "short": []}
    assert make_plan([], MONDAY, [60] * 7) == {"days": [], "short": []}


def best_possible(exams, free):
    """Try every split of study time. Slow, but certainly right."""
    best = (0, 0)
    for given in itertools.product(*[range(e.minutes + 1) for e in exams]):
        fits = all(
            sum(g for g, e in zip(given, exams) if e.date <= limit.date)
            <= sum(free[(MONDAY + timedelta(days=i)).weekday()]
                   for i in range((limit.date - MONDAY).days))
            for limit in exams
        )
        if fits:
            important = sum(g for g, e in zip(given, exams) if e.important)
            best = max(best, (important, sum(given)))
    return best


def test_never_worse_than_trying_everything():
    rng = random.Random(7)
    for _ in range(400):
        exams = [
            exam(i, rng.randint(1, 6), rng.randint(1, 5), rng.random() < 0.4)
            for i in range(rng.randint(1, 4))
        ]
        free = [rng.randint(0, 3) for _ in range(7)]
        plan = make_plan(exams, MONDAY, free)
        got = planned(plan)

        for day, blocks in plan["days"]:
            assert sum(m for _, m in blocks) <= free[day.weekday()]
            assert all(day < e.date for e, _ in blocks)
        for e in exams:
            missing = dict((s.id, m) for s, m in plan["short"]).get(e.id, 0)
            assert got.get(e.id, 0) + missing == e.minutes
        important = sum(got.get(e.id, 0) for e in exams if e.important)
        assert (important, sum(got.values())) == best_possible(exams, free)
