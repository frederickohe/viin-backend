import os


def post_fork(server, worker):
    """Only the first gunicorn worker runs background schedulers (reminders, calendar sync)."""
    enabled = "true" if worker.age == 1 else "false"
    os.environ["MEMORY_SCHEDULER_ENABLED"] = enabled
    os.environ["MARKETING_SCHEDULER_ENABLED"] = enabled
