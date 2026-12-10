# Contributing

Thanks for helping. A few rules keep the tools trustworthy.

## Ground rules

1. **Standard library only.** Every script must run on a fresh Python 3.8+ with nothing installed.
2. **One self-contained file per skill.** Someone should be able to copy one folder and use it.
3. **No invented data.** Examples and fixtures are clearly fictional or synthetic. Never commit
   real investor contacts, real reviews or anyone's private data.
4. **Every number is explainable.** If a tool prints a number, its docstring says how it is made.
5. **Tests for every behaviour change.** `python3 -m unittest discover -s tests -t .` must pass.
6. **No emojis** in code, docs or output.

## Common contributions

- **A term sheet rule:** add a tuple to `RULES` in `skills/seed-terms/terms.py` (key, severity,
  regex, why, the question for a lawyer) and a sentence to a fixture that triggers it, plus one
  that must not.
- **A coach question:** add it to `skills/seed-coach/questions.json` with a category and a
  difficulty from 1 to 3.
- **A data room item:** add it to `CHECKLIST` in `skills/seed-dataroom/dataroom.py` with its
  region and stage.
- **A complaint theme:** add phrases to `THEMES` in `skills/seed-scout/scout.py`; check they do not
  match inside common words.

## Workflow

```bash
git checkout -b my-change
python3 -m unittest discover -s tests -t . -v
ruff check .
bash examples/tiffinly/run.sh   # if outputs changed, commit the regenerated example
```

Open a pull request describing what changed and why.
