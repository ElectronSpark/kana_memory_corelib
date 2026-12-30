"""Check supplied skill judgments without reading records or scheduling tasks."""

from graphlib import TopologicalSorter


_STAGES = ("current", "long_term", "transfer")


def _present(value):
    return isinstance(value, str) and bool(value.strip())


def _ids(values):
    if not isinstance(values, (set, frozenset)) or not all(map(_present, values)):
        raise ValueError("Expected a set of nonblank identifiers")
    return values


def assess_availability(tasks, required_files, present_files, available_resources):
    """Check one pack against fresh, independently verified inventories.

    required_files covers the entire pack. External resources use separate
    identifiers for distinct cues, including sound and subtitles. Each task
    declares both its required external resources and prerequisite task IDs
    (requires) as sets. A partial report lists every missing external ID
    per affected task, including those inherited through prerequisites.
    """
    missing_files = _ids(required_files) - _ids(present_files)
    if missing_files:
        return dict(status="invalid", missing_files=missing_files, available=set(), blocked={})

    _ids(available_resources)
    graph = {}
    for task_id, task in tasks.items():
        prerequisites = _ids(task.get("requires"))
        if not _present(task_id) or any(parent not in tasks for parent in prerequisites):
            raise ValueError("Invalid task or unknown prerequisite")
        graph[task_id] = prerequisites

    blocked = {}
    for task_id in TopologicalSorter(graph).static_order():
        missing = set(_ids(tasks[task_id].get("resources"))) - available_resources
        for prerequisite in graph[task_id]:
            missing.update(blocked.get(prerequisite, ()))
        if missing:
            blocked[task_id] = missing
    return dict(status="partial" if blocked else "ready", missing_files=missing_files,
                available=tasks.keys() - blocked.keys(), blocked=blocked)


def assess_skills(requirements, evidence, *, available_tasks=None):
    """Report each required (kind, meaning, mode) in one assessment scope.

    Supply one requirement per key, with the grading conditions (answer),
    effective cue, formal rule reference and explicit answerable flag.
    Use the same requirements for breadth and depth.
    If either side supplies a task_id, both must supply the same nonblank
    ID. Passing the available set from assess_availability also requires
    each row's task_id to be available in the current pack.

    Evidence is a snapshot of verified formal judgments, not an event log.
    The caller verifies the assessment round and stage, and supplies an
    attempt reference only for valid responses. Each judgment must identify
    the same task, conditions and rule. A rule covers the listed stages.
    Only stages with their own qualified judgment receive a proof.
    """
    if available_tasks is not None:
        _ids(available_tasks)
    results = {}
    for row in requirements:
        key = row.get("kind"), row.get("meaning"), row.get("mode")
        if key[0] not in ("new", "due") or not all(map(_present, key)):
            raise ValueError("Expected kind new or due and a meaning and mode")
        if key in results:
            raise ValueError("Duplicate skill requirement")

        conditions = {name: row.get(name) for name in ("rule", "answer", "cue")}
        if available_tasks is not None or "task_id" in row:
            conditions["task_id"] = row.get("task_id")
        if not _present(conditions["rule"]):
            status = "no_rule"
        elif row.get("answerable") is False or (
                available_tasks is not None and (
                    not _present(conditions["task_id"]) or conditions["task_id"] not in available_tasks)):
            status = "unanswerable"
        elif row.get("answerable") is not True or not all(map(_present, conditions.values())):
            status = "unknown"
        else:
            status = "unproven"
        results[key] = {**conditions, **dict.fromkeys(_STAGES, status), "proofs": {}}

    for judgment in evidence:
        key = judgment.get("kind"), judgment.get("meaning"), judgment.get("mode")
        if not all(map(_present, key)) or key not in results:
            continue
        result = results[key]
        stage = judgment.get("stage")
        attempt = judgment.get("attempt")
        if (stage in _STAGES and result[stage] == "unproven"
                and judgment.get("qualified") is True and _present(attempt)
                and ("task_id" in judgment) == ("task_id" in result)
                and judgment.get("task_id") == result.get("task_id")
                and all(judgment.get(k) == result[k] for k in ("rule", "answer", "cue"))):
            result[stage] = "qualified"
            result["proofs"][stage] = attempt
    return results
