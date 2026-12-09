#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import pathlib

SOURCE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-24_session/upstream-merge-prep/fallback_resource_probe_2026-11-24.py")


def main() -> int:
    spec = importlib.util.spec_from_file_location("fallback_resource_probe_2026_11_24", SOURCE)
    if spec is None or spec.loader is None:
        raise RuntimeError("resource probe не загружается")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.BASE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/gpu-acceptance/resources-32k")
    module.EXE = pathlib.Path(r"F:/tmp/upstream-2af30cca-build/strata-q36.exe")
    module.SERVER_ROOT = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate/terminal")
    return module.main()


if __name__ == "__main__":
    raise SystemExit(main())
