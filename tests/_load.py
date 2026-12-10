"""Load a skill script as a module by path, so the skills stay plain standalone files."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def load(skill, script):
    path = os.path.join(SKILLS, skill, script)
    spec = importlib.util.spec_from_file_location(skill.replace("-", "_") + "_" + script[:-3], path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fixture(*parts):
    return os.path.join(FIXTURES, *parts)


def read_json(path):
    import json
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write_json(path, data):
    import json
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
