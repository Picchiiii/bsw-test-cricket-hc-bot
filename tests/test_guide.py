"""The website's Guide (website/.../assets/guide.json) must match the real commands: every public command is
listed, nothing owner-only is, and every example starts with a command that exists."""
import json
import os

from harness import World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE = os.path.join(ROOT, "website", "BSW Test Cricket Bot Website", "assets", "guide.json")


def _load():
    with open(GUIDE, encoding="utf-8") as f:
        return json.load(f)


def test_guide_matches_registered_commands():
    if not os.path.exists(GUIDE):
        import pytest
        pytest.skip("website folder not present")
    g = _load()
    bot = World().bot
    cmds = bot.all_commands
    listed = set()
    for cat in g["categories"]:
        for c in cat["commands"]:
            for key in ("name", "usage", "what", "who", "use"):
                assert c[key], (c["name"], key)
            assert c["how"] and c["examples"], c["name"]
            first = c["name"].split()[0]
            assert first in cmds, f"guide lists unknown command {first}"
            assert not cmds[first].hidden, f"owner command {first} is in the public guide"
            listed.add(cmds[first].name)
            for a in c["aliases"]:
                if " " not in a and first != "tour":
                    assert cmds.get(a) is cmds[first], f"{a} is not an alias of {first}"
            for ex in c["examples"]:
                word = ex.lstrip(g["prefix"]).split()[0]
                assert word in cmds and not cmds[word].hidden, f"example {ex!r}"
    public = {c.name for c in set(cmds.values()) if not c.hidden}
    assert public - listed == set(), f"public commands missing from the guide: {sorted(public - listed)}"
    assert len(g["features"]) >= 6 and all(f["title"] and f["points"] for f in g["features"])
