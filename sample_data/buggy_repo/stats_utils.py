"""Small statistics helpers (contains seeded bugs for the demo)."""


def average(values):
    # BUG: ZeroDivisionError for an empty list
    return sum(values) / len(values)


def running_totals(values):
    totals = []
    # BUG: off-by-one, last iteration raises IndexError
    for i in range(len(values) + 1):
        totals.append(sum(values[: i + 1]))
    return totals


def is_missing(value):
    # style issue: use 'is None'
    return value == None
