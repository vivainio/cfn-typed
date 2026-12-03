"""Traverse resource fragments without resolving CloudFormation's loop collections."""

import re
from collections.abc import Iterator, Mapping
from typing import Any

FOR_EACH_PREFIX = "Fn::ForEach::"
PLACEHOLDER = re.compile(r"[$&]\{([^}]+)\}")


def loop_parts(value: Any) -> tuple[str, Any, Mapping[str, Any]] | None:
    if isinstance(value, list) and len(value) == 3:
        identifier, collection, body = value
        if isinstance(identifier, str) and identifier and isinstance(body, Mapping):
            if (isinstance(collection, list) and all(isinstance(item, str) for item in collection)) or (
                isinstance(collection, Mapping) and collection.keys() == {"Ref"} and isinstance(collection["Ref"], str)
            ):
                return identifier, collection, body
    return None


def resource_entries(
    resources: Mapping[str, Any], path: str = "Resources", scope: tuple[str, ...] = ()
) -> Iterator[tuple[str, str, Any, tuple[str, ...]]]:
    """Yield loop declarations and resources with their source paths and enclosing identifiers."""
    for name, value in resources.items():
        where = f"{path}.{name}"
        yield name, where, value, scope
        if name.startswith(FOR_EACH_PREFIX) and (parts := loop_parts(value)) is not None:
            identifier, _, body = parts
            yield from resource_entries(body, where, (*scope, identifier))
