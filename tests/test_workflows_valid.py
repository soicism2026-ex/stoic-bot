"""Every workflow file must be one GitHub accepts. On 2026-11-22 a duplicate
HIGGSFIELD_API_KEY in daily-short.yml's env made GitHub reject the whole file:
no Short was posted for about 40 hours, while yaml.safe_load (which keeps the
last of two equal keys) and every other test stayed green."""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))


class _StrictLoader(yaml.SafeLoader):
    pass


def _no_duplicates(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r} (GitHub rejects the whole workflow)", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_workflow_has_a_duplicate_key(path):
    yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictLoader)


def test_the_check_catches_the_nov_22_mistake():
    bad = "jobs:\n  a:\n    steps:\n      - run: x\n        env:\n          K: 1\n          K: 2\n"
    with pytest.raises(yaml.constructor.ConstructorError, match="duplicate key 'K'"):
        yaml.load(bad, Loader=_StrictLoader)


def test_no_workflow_restores_the_bare_stills_prefix_except_the_shorts():
    """2026-11-29: long-form and wallpapers restored `stills-`, whichever Short's cache was newest,
    so the long video never saw its own paintings (and inherited the Shorts' neuron ledger)."""
    import re
    bare = re.compile(r"^\s*(?:key:\s*)?stills-", re.M)
    for path in WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        if path.name in ("long-form.yml", "wallpapers.yml"):
            assert not bare.search(text), f"{path.name} must use its own cache namespace"


def test_a_workflow_run_paint_guard_never_paints_it_dispatches():
    for name, cmd in (("long-form.yml", "gh workflow run long-form.yml"), ("wallpapers.yml", "gh workflow run wallpapers.yml")):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "workflow_run" in text and cmd in text and "actions: write" in text


def test_daily_short_has_runs_just_after_each_post_slot_and_reads_the_latest_log():
    """2026-12-07: GitHub started the 19:00 run at 22:17; extra off-the-hour runs just
    after each slot opens, and a queued run never posts from a stale post log."""
    import re
    import yaml
    wf = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "daily-short.yml").read_text()
    crons = re.findall(r'cron:\s*"([^"]+)"', wf)
    slots = [int(h) for h in re.search(r'POST_SLOT_HOURS:\s*"([^"]+)"', wf).group(1).split(",")]
    for h in slots:
        near = [c for c in crons if int(c.split()[1]) == h and 0 < int(c.split()[0]) <= 45]
        assert len(near) >= 2, (h, crons)                      # two off-the-hour chances per slot
    doc = yaml.safe_load(wf)
    steps = next(iter(doc["jobs"].values()))["steps"]
    names = [s.get("name", s.get("uses", "")) for s in steps]
    i = names.index("Latest post log")
    assert "checkout" in names[i - 1] and "git pull --ff-only" in steps[i]["run"]
    assert re.search(r"concurrency:\s*\n\s*group: daily-short\s*\n\s*cancel-in-progress: false", wf)
