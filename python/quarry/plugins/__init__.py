"""Dynamic plugin discovery for Quarry ingestion workers.

Any ``*.py`` module in the plugin directory (except ``__init__.py``) may expose
a ``register(ctx)`` function returning a dict with at least a ``name`` and a
``transform(event, ctx)`` callable. Plugins are loaded with importlib and are
NOT sandboxed; treat plugin directories as trusted code.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List


def load_plugins(plugin_dir: Path) -> List[Dict[str, Any]]:
    loaded: List[Dict[str, Any]] = []
    if not plugin_dir.is_dir():
        return loaded
    for module_path in sorted(plugin_dir.glob("*.py")):
        if module_path.name == "__init__.py":
            continue
        stem = module_path.stem
        spec = importlib.util.spec_from_file_location(f"quarry_plugin_{stem}", module_path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
            descriptor = module.register({"name": stem})
            if isinstance(descriptor, dict) and callable(descriptor.get("transform")):
                descriptor.setdefault("name", stem)
                loaded.append(descriptor)
        except Exception as exc:  # load errors are logged by caller
            raise RuntimeError(f"failed to load plugin {stem}: {exc}") from exc
    return sorted(loaded, key=lambda item: item.get("priority", 0))
