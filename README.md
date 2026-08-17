
![Under Development](https://img.shields.io/badge/status-under%20development-orange)

# spacecraft-ops-skills

Collection of specialized AI agentic skills and tools for spacecraft operations.

## Available skills

| Skill | Description | Credentials required |
| --- | --- | --- |
| [`ops-ground-stations-catalogue`](skills/ops-ground-stations-catalogue) | Look up, list, or add ground stations (lat/lon/elevation/aliases) in a shared catalogue. | None |
| [`ops-spacecraft-catalogue`](skills/ops-spacecraft-catalogue) | Look up, list, or add spacecraft (NORAD ID/aliases) in a shared catalogue. | None |
| [`ops-tle-fetcher`](skills/ops-tle-fetcher) | Fetch the latest TLE for a spacecraft from space-track.org, with fuzzy name resolution. | `SPACETRACK_USER` / `SPACETRACK_PASS` |
| [`ops-orbit-propagator`](skills/ops-orbit-propagator) | Compute satellite passes (AOS/LOS, max elevation, azimuth, duration) over a ground station. | Only via `--spacecraft` |
| [`ops-orbit-plotter`](skills/ops-orbit-plotter) | Generate polar az/el pass plots and/or ground-track maps (PNG) for a satellite pass. | Only via `--spacecraft` |

Each skill is documented in its own `SKILL.md`, and is a standalone, self-contained `uv run` script.

## Installing the skills

Skills in this repo can be installed with [skills.sh](https://www.skills.sh/docs), a CLI for managing
agentic skills:

```bash
$ npx skills add nunorc/spacecraft-ops-skills
```

This makes the skills available to your AI agent. See the [skills.sh docs](https://www.skills.sh/docs)
for other install sources (packs, private skills, etc).

