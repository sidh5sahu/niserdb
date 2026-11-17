"""Next-cron scheduling helpers used to poll the tracker for new DCA
uploads and other scheduled jobs.

Run as ``python -m utilities.nextcrontime`` to print how many minutes (or
seconds) until the next scheduled time across all entries of
``services/cron_time.conf``.
"""

from datetime import datetime, timedelta


def parse_field(field, min_val, max_val):
    """Parse a cron field into a set of matching integer values.

    Supports the cron notations used in ``services/cron_time.conf``:
    ``*`` (all values), comma-separated lists, ranges ``a-b``, steps
    ``a/step``, ``*/step`` and ``a-b/step``.

    The return order is the set iteration order (arbitrary); callers only
    test membership, they never iterate in order.

    Args:
        field: The cron field string, e.g. ``"*"``, ``"0,30"`` or
            ``"1-5/2"``.
        min_val: Smallest legal value for the field (0 for minutes and
            day-of-week, 1 for day-of-month and month).
        max_val: Largest legal value for the field (59, 23, 31, 12, 6).

    Returns:
        Set of ints in ``[min_val, max_val]`` that the field matches.

    Raises:
        ValueError: if a bare token is not ``*``, a range, or a step and
            is not all digits. Malformed ranges or step bases also raise
            whatever ``int()`` raises (``ValueError``) for their parts.
    """
    values = set()

    if field == "*":
        return set(range(min_val, max_val + 1))

    for part in field.split(","):
        if "/" in part:
            base, step = part.split("/")
            step = int(step)
            if base == "*":
                start, end = min_val, max_val
            elif "-" in base:
                start, end = map(int, base.split("-"))
            else:
                start = int(base)
                end = max_val
            values.update(range(start, end + 1, step))

        elif "-" in part:
            start, end = map(int, part.split("-"))
            values.update(range(start, end + 1))

        else:
            if not part.isdigit():
                raise ValueError(f"Invalid cron token: {part}")
            values.add(int(part))

    return values


def next_run_time(cron_expr, now=None):
    """Return the next datetime matching the cron expression.

    Cron format: minute hour day_of_month month day_of_week. Day-of-week
    follows the standard cron convention: 0 = Sunday, 1 = Monday, ...,
    6 = Saturday (7 is also accepted for Sunday).

    Day-of-month and day-of-week are ANDed (both must match), which again
    differs from standard cron semantics where they are ORed when both
    are restricted.

    Brute-force search starting from the minute after ``now``, stepping
    one minute at a time. With ``525600`` iterations this finds any
    schedule that fires at least once per year; an entry that would fire
    less often (e.g. Feb 29) falls back to ``datetime.max`` and
    prints a warning to stdout.

    Args:
        cron_expr: Five whitespace-separated cron fields (minute hour
            day_of_month month day_of_week).
        now: Reference datetime; pass ``None`` for the current time. The
            result is always strictly after ``now`` (never equal).

    Returns:
        The first datetime at or after one minute past ``now`` matching
        all five fields.
    """
    if now is None:
        now = datetime.now()

    minute_f, hour_f, dom_f, month_f, dow_f = cron_expr.split()

    minutes = parse_field(minute_f, 0, 59)
    hours = parse_field(hour_f, 0, 23)
    dom = parse_field(dom_f, 1, 31)
    months = parse_field(month_f, 1, 12)
    dow = {(d - 1) % 7 for d in parse_field(dow_f, 0, 7)}  # cron 0=Sun, 1=Mon ... 6=Sat (7=Sun); Python weekday(): 0=Mon ... 6=Sun

    candidate = now.replace(second=0, microsecond=0) + timedelta(minutes=1)

    # brute-force search (safe for typical cron usage)
    for _ in range(525600):  # up to 1 year
        if (
            candidate.minute in minutes
            and candidate.hour in hours
            and candidate.day in dom
            and candidate.month in months
            and candidate.weekday() in dow
        ):
            return candidate

        candidate += timedelta(minutes=1)

    print("No matching time found within 1 year")
    return datetime.max


def get_crontime_from_config():
    """Compute upcoming scheduled times from ``services/cron_time.conf``.

    Reads the cron file relative to the current working directory
    (running the app must be started from the repo root for this to
    resolve). Blank lines and lines starting with ``#`` are skipped; every
    other line is treated as a five-field cron expression and resolved to
    its next fire time.

    Side effects: reads the config file; prints to stdout via
    :func:`next_run_time` warnings for entries that match nothing within
    one year.

    Returns:
        A tuple ``(delta_array, crontime_array)``. ``crontime_array`` is
        the list of next :class:`datetime` fire times, one per cron entry
        in file order. ``delta_array`` holds ``crontime - now``
        :class:`~datetime.timedelta` values computed with a single
        ``datetime.now()`` captured after processing all lines.
    """
    crontime_array = []
    with open("services/cron_time.conf") as f:
        for line in f:
            if line.startswith("#"):
                continue
            else:
                crontime_array.append(next_run_time(line.strip()))

    current_time = datetime.now()
    delta_array = [crontime - current_time for crontime in crontime_array]

    return delta_array, crontime_array


if __name__ == "__main__":
    delta_time, crontime_array = get_crontime_from_config()

    # get least of delta_time
    min_time = min(delta_time)

    # get min time in minutes
    min_time_s = min_time.total_seconds()

    if min_time_s < 100:
        print(f"Next cron after: {min_time_s} seconds")
    else:
        min_time_m = min_time_s / 60
        print(f"Next cron after: {min_time_m:.0f} minutes")
