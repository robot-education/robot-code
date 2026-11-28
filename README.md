# Robot Code (moved)

The FeatureScripts and their tooling now live in
[frcdesign/FRCDesignApp](https://github.com/frcdesign/FRCDesignApp), whose history includes this repo's. Work there;
this repo is kept read-only so the links in released FeatureScripts keep working.

| Here                                                                    | In FRCDesignApp                                  |
| ----------------------------------------------------------------------- | ------------------------------------------------ |
| `featurescripts/`                                                       | `featurescripts/`                                |
| `fs_cli/`, `fs_eval/`, `onshape_api/`, `onshape_icons/`, `std/`, `tests/`, `vscode-extension/` | `fs/` (the same folders)                         |
| `docs/`                                                                 | `docs/featurescripts/`                           |
| `pyproject.toml`, `uv.lock`, `fs-studios.json`, `releases/`             | the repo root                                    |
| `README.md`, `AGENTS.md`                                                | `fs/README.md`, `fs/AGENTS.md`                   |

Releases run from FRCDesignApp's `cert` branch, and its release tags (`fasteners/v1.0.0` and the rest) are there too.

The Robot Manager Onshape app lived here before the FeatureScripts; its final state is preserved at the
[`robot-manager-final`](https://github.com/robot-education/robot-code/tree/robot-manager-final) tag.
