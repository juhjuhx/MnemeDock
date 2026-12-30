def source_options(worker):
    """Return candidate (source_name, revision, protocol) tuples for a worker.

    These are catalog candidates, not proof of origin.
    """
    if worker == "mira":
        return (
            ("openmir-io/mira", "c0c5b5e8f2342fb80eb23bb65383ea8f24e97f59", "stdio"),
            ("runmira/mira", "703056b7469631beebde3018ff0dba9593bc0e95", "acp"),
        )
    if worker == "devin":
        return (("devin", None, "acp"),)
    if worker == "orca":
        return (("orca", None, "host"),)
    if worker == "omo":
        return (
            ("code-yeongyu/oh-my-openagent", "da0b18de056463823b6dc6b7de5802b7324a4a06", "opencode-plugin"),
        )
    return ()


def selected_source(options, name):
    if not isinstance(options, tuple) or not isinstance(name, str) or not name:
        return None
    matches=[]
    for option in options:
        if not isinstance(option, tuple) or len(option)!=3:
            return None
        if option[0]==name:
            matches.append(option)
    return matches[0] if len(matches)==1 else None
