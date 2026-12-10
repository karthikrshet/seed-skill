"""Repository-wide checks: every skill is well-formed and documented."""
import os
import py_compile
import re
import unittest

from tests._load import ROOT, SKILLS, read_json, read_text

NAMES = sorted(d for d in os.listdir(SKILLS) if os.path.isdir(os.path.join(SKILLS, d)))


def frontmatter(path):
    text = read_text(path)
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "no frontmatter in " + path
    fm = m.group(1)
    name = re.search(r"^name:\s*(\S+)", fm, re.M).group(1)
    desc = " ".join(fm.split("description:", 1)[1].split("argument-hint:")[0].replace(">-", "").split())
    return name, desc, text[m.end():]


class Repo(unittest.TestCase):
    def test_twelve_skills(self):
        self.assertEqual(len(NAMES), 12, NAMES)

    def test_skill_md(self):
        for n in NAMES:
            path = os.path.join(SKILLS, n, "SKILL.md")
            self.assertTrue(os.path.exists(path), n)
            name, desc, body = frontmatter(path)
            self.assertEqual(name, n)
            self.assertLessEqual(len(desc), 1024, n)
            self.assertIn("Use when", desc, n)
            self.assertIn("${CLAUDE_SKILL_DIR}", body, n)

    def test_scripts_compile_and_are_documented(self):
        for n in NAMES:
            scripts = [f for f in os.listdir(os.path.join(SKILLS, n)) if f.endswith(".py")]
            self.assertTrue(scripts, n)
            body = read_text(os.path.join(SKILLS, n, "SKILL.md"))
            for s in scripts:
                py_compile.compile(os.path.join(SKILLS, n, s), doraise=True)
                self.assertIn(s, body, "%s/SKILL.md does not mention %s" % (n, s))

    def test_stdlib_only(self):
        allowed_third_party = set()
        for n in NAMES:
            for f in os.listdir(os.path.join(SKILLS, n)):
                if f.endswith(".py"):
                    src = read_text(os.path.join(SKILLS, n, f))
                    for mod in re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_]+)", src, re.M):
                        self.assertNotIn(mod, {"requests", "numpy", "pandas", "bs4"} - allowed_third_party, f)

    def test_example_json_parses(self):
        for n in NAMES:
            for f in os.listdir(os.path.join(SKILLS, n)):
                if f.endswith(".json"):
                    read_json(os.path.join(SKILLS, n, f))

    def test_manifests(self):
        p = read_json(os.path.join(ROOT, ".claude-plugin", "plugin.json"))
        mk = read_json(os.path.join(ROOT, ".claude-plugin", "marketplace.json"))
        self.assertEqual(p["name"], mk["plugins"][0]["name"])
        self.assertTrue(os.path.isdir(os.path.join(ROOT, p["skills"])))
        self.assertRegex(p["version"], r"^\d+\.\d+\.\d+$")

    def test_readme_lists_every_skill(self):
        readme = read_text(os.path.join(ROOT, "README.md"))
        for n in NAMES:
            self.assertIn("/" + n, readme, n)

    def test_no_emoji_in_docs(self):
        emoji = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
        for path in [os.path.join(ROOT, "README.md")] + [os.path.join(SKILLS, n, "SKILL.md") for n in NAMES]:
            self.assertIsNone(emoji.search(read_text(path)), path)


if __name__ == "__main__":
    unittest.main()
