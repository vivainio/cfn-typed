"""Small hand-written helpers that need no generated types."""

from collections.abc import Mapping, Sequence
from typing import Any, cast, overload

from cfn_typed._resource_entries import FOR_EACH_PREFIX
from cfn_typed.base import ForEach, ForEachCollection, HasResources, LoopResources, ResourceEntry, Resources, Tag, Template
from cfn_typed.intrinsics import Expr, Ref


def tags(**kv: Expr[str]) -> list[Expr[Tag]]:
    """A tag list from keyword arguments; a value may be a string or an intrinsic such as `cfn.ref` or `cfn.sub`."""
    return [{"Key": k, "Value": v} for k, v in kv.items()]


def merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Deep merge like Jsonnet's `+`: nested mappings merge key by key, anything else is replaced.

    `base | override` is shallow and would replace a whole `Environment`.
    """
    out = dict(base)
    for key, value in override.items():
        existing = out.get(key)
        out[key] = merge(existing, value) if isinstance(existing, Mapping) and isinstance(value, Mapping) else value
    return out


@overload
def combine(*fragments: Resources | HasResources) -> Resources: ...


@overload
def combine(*fragments: Resources | LoopResources | HasResources) -> LoopResources: ...


def combine(*fragments: Resources | LoopResources | HasResources) -> Resources | LoopResources:
    """Merge fragments like `|`, but refuse to silently overwrite a logical ID.

    Each fragment is a `Resources` dict or a handle with a `resources` attribute.
    """
    out: LoopResources = {}
    for fragment in fragments:
        resources = cast(Resources | LoopResources, fragment) if isinstance(fragment, dict) else fragment.resources
        clash = out.keys() & resources.keys()
        if clash:
            raise ValueError(f"duplicate logical IDs: {', '.join(sorted(clash))}")
        out.update(resources)
    return out


def for_each(
    name: str, identifier: str, collection: Sequence[str] | Ref, resources: Mapping[str, ResourceEntry]
) -> LoopResources:
    """Build a resource fragment for `combine`. Enable the transform with `with_language_extensions`."""
    items: ForEachCollection
    if isinstance(collection, Sequence):
        items = list(collection)
    else:
        items = collection
    loop: ForEach = [identifier, items, dict(resources)]
    return {f"{FOR_EACH_PREFIX}{name}": loop}


def with_language_extensions(template: Template) -> Template:
    """Return a template with AWS::LanguageExtensions enabled ahead of SAM, if present."""
    extension = "AWS::LanguageExtensions"
    transform = template.get("Transform")
    if transform is None:
        return {**template, "Transform": extension}
    if transform == extension:
        return template.copy()
    transforms = transform if isinstance(transform, list) else [transform]
    if transforms and transforms[0] == extension:
        return template.copy()
    return {**template, "Transform": [extension, *(item for item in transforms if item != extension)]}
