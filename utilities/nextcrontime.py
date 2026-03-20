from datetime import datetime, timedelta

def parse_field(field, min_val, max_val):
    """Parse a cron field into a sorted set of valid integers."""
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
    """
    Return the next datetime matching the cron expression.
    Cron format: minute hour day_of_month month day_of_week
    """
    if now is None:
        now = datetime.now()

    minute_f, hour_f, dom_f, month_f, dow_f = cron_expr.split()

    minutes = parse_field(minute_f, 0, 59)
    hours = parse_field(hour_f, 0, 23)
    dom = parse_field(dom_f, 1, 31)
    months = parse_field(month_f, 1, 12)
    dow = parse_field(dow_f, 0, 6)  # 0 = Monday (Python)

    candidate = now.replace(second=0, microsecond=0) + timedelta(minutes=1)

    # brute-force search (safe for typical cron usage)
    for _ in range(525600):  # up to 1 year
        if (candidate.minute in minutes and
            candidate.hour in hours and
            candidate.day in dom and
            candidate.month in months and
            candidate.weekday() in dow):
            return candidate

        candidate += timedelta(minutes=1)

    raise RuntimeError("No matching time found within 1 year")

def get_crontime_from_config():
    crontime_array = []
    with open("services/cron_time.conf") as f:
        for line in f:
            if line.startswith("#"):
                continue
            else:
                crontime_array.append(next_run_time(line.strip()))

    return crontime_array

if __name__ == "__main__":
    print(get_crontime_from_config())
