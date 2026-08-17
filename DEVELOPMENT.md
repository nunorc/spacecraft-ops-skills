
# Development Guide

## Running tests

Each skill has a colocated pytest suite under `skills/<skill-name>/tests/`. Run them with `uv run`,
declaring the same third-party dependencies the skill's own script uses:

```bash
$ uv run --with pytest --with skyfield --with tabulate \
    pytest skills/ops-orbit-propagator/tests/test_propagate.py -v

$ uv run --with pytest \
    pytest skills/ops-ground-stations-catalogue/tests/test_manage_ground_stations.py -v

$ uv run --with pytest \
    pytest skills/ops-spacecraft-catalogue/tests/test_manage_spacecraft.py -v

$ uv run --with pytest --with requests --with python-dotenv \
    pytest skills/ops-tle-fetcher/tests/test_fetch_tle.py -v

$ uv run --with pytest --with skyfield --with numpy --with matplotlib --with python-dotenv \
    pytest skills/ops-orbit-plotter/tests/test_plot_orbits.py -v
```

All of the above run fully offline, with no space-track.org credentials required, and are run on
every push by [`.github/workflows/lint-and-test.yml`](.github/workflows/lint-and-test.yml).

## Linting

Each skill's script is linted with `pylint`, using the same `uv run --with` pattern and the shared
[`.pylintrc`](.pylintrc) at the repo root:

```bash
$ uv run --with pylint --with skyfield --with tabulate \
    pylint skills/ops-orbit-propagator/scripts/propagate_orbits.py

$ uv run --with pylint \
    pylint skills/ops-ground-stations-catalogue/scripts/manage_ground_stations.py

$ uv run --with pylint \
    pylint skills/ops-spacecraft-catalogue/scripts/manage_spacecraft.py

$ uv run --with pylint --with requests --with python-dotenv \
    pylint skills/ops-tle-fetcher/scripts/fetch_tle.py

$ uv run --with pylint --with skyfield --with numpy --with matplotlib --with python-dotenv --with cartopy \
    pylint skills/ops-orbit-plotter/scripts/plot_orbits.py
```

These also run on every push via the `pylint` job in
[`.github/workflows/lint-and-test.yml`](.github/workflows/lint-and-test.yml).

Each `SKILL.md`'s YAML frontmatter (the `---`-delimited block at the top) is validated with
`yamllint`, using the shared [`.yamllint`](.yamllint) config at the repo root. `yamllint` has no
concept of Markdown, so the frontmatter is extracted with `awk` before being piped in on stdin —
this avoids running yamllint over the prose/code-block body of the file, which isn't YAML:

```bash
find skills -name '*.md' -print0 | while IFS= read -r -d '' f; do
    echo "== $f =="
    awk 'BEGIN{c=0} /^---[[:space:]]*$/{c++; next} c==1{print} c==2{exit}' "$f" \
        | uv run --with yamllint yamllint -c .yamllint -
done
```

This also runs on every push via the `yamllint` job in
[`.github/workflows/lint-and-test.yml`](.github/workflows/lint-and-test.yml).

Agent skill-selection evals live in `agent_tests/` and run via [promptfoo](https://www.promptfoo.dev/)
(requires `promptfoo` installed and an `OPENCODE_API_KEY` set):

```bash
$ npx promptfoo eval -c agent_tests/promptfooconfig.yaml
```
