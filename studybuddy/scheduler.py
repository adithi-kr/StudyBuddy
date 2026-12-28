"""Study plan generator: decides what to study on which day.

It works in two steps:

1. choose_minutes: if there isn't enough time for everything, give up as little
   as possible, and take it from the least important exams first.
2. lay_out: give each day's free time to the exam that comes soonest
   (earliest deadline first).

With n exams and d days, this takes O(n log n + d).
No database or Flask code here, so it is easy to test.
"""
import heapq
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Exam:
    id: int
    title: str
    date: date
    minutes: int  # study time still needed
    important: bool = False


def choose_minutes(exams, free_before):
    """Minutes each exam gets. free_before(day) = free minutes before that day.

    Go through exams by date. When the total no longer fits, take minutes back
    from the least important exam so far, found with a heap.
    """
    given = {}
    total = 0
    heap = []  # least important on top; for equals, the later exam
    for exam in sorted(exams, key=lambda e: (e.date, e.id)):
        given[exam.id] = exam.minutes
        total += exam.minutes
        heapq.heappush(heap, (exam.important, -exam.date.toordinal(), exam.id))

        excess = total - free_before(exam.date)
        while excess > 0:
            exam_id = heap[0][2]
            cut = min(excess, given[exam_id])
            given[exam_id] -= cut
            total -= cut
            excess -= cut
            if given[exam_id] == 0:
                heapq.heappop(heap)
    return given


def lay_out(exams, given, start, free_on):
    """Fill the days, soonest exam first. Returns [(day, [(exam, minutes)])]."""
    queue = [[e, given[e.id]] for e in sorted(exams, key=lambda e: (e.date, e.id)) if given[e.id]]
    days = []
    day = start
    i = 0
    while i < len(queue):
        free = free_on(day)
        blocks = []
        while free > 0 and i < len(queue):
            exam, left = queue[i]
            minutes = min(free, left)
            blocks.append((exam, minutes))
            free -= minutes
            queue[i][1] -= minutes
            if queue[i][1] == 0:
                i += 1
        if blocks:
            days.append((day, blocks))
        day += timedelta(days=1)
    return days


def make_plan(exams, start, free_by_weekday, done_today=0):
    """free_by_weekday: 7 numbers of minutes, Monday first.

    Study days run from `start` to the day before each exam.
    """
    def free_on(day):
        free = free_by_weekday[day.weekday()]
        return max(0, free - done_today) if day == start else free

    exams = [e for e in exams if e.minutes > 0 and e.date > start]

    # Running total of free minutes, so each exam's limit is a quick lookup
    free_before = {start: 0}
    day = start
    last = max((e.date for e in exams), default=start)
    while day < last:
        free_before[day + timedelta(days=1)] = free_before[day] + free_on(day)
        day += timedelta(days=1)

    given = choose_minutes(exams, free_before.__getitem__)
    return {
        "days": lay_out(exams, given, start, free_on),
        "short": [
            (e, e.minutes - given[e.id])
            for e in sorted(exams, key=lambda e: e.date) if given[e.id] < e.minutes
        ],
    }
