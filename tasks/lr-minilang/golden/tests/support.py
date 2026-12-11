from brook.driver import run_source


def run(source, **kw):
    """Output lines of a program joined with ' | '."""
    return " | ".join(run_source(source, **kw))
