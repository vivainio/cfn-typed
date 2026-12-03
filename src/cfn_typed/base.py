"""Template-level types and the runtime helper behind every generated factory."""

from collections.abc import Mapping
from typing import Any, Literal, NotRequired, Protocol, ReadOnly, TypedDict

from cfn_typed.intrinsics import ConditionFn, Expr, Ref

type DependsOn = str | list[str]
type DeletionPolicy = Literal["Delete", "Retain", "RetainExceptOnCreate", "Snapshot"]
type UpdateReplacePolicy = Literal["Delete", "Retain", "Snapshot"]


class Tag(TypedDict):
    Key: Expr[str]
    Value: Expr[str]


class ResourceAttrs(TypedDict):
    DependsOn: NotRequired[DependsOn]
    DeletionPolicy: NotRequired[DeletionPolicy]
    UpdateReplacePolicy: NotRequired[UpdateReplacePolicy]
    Condition: NotRequired[str]
    Metadata: NotRequired[dict[str, Any]]


class AnyResource(ResourceAttrs):
    """What `Template.Resources` accepts: any generated resource dict."""

    Type: ReadOnly[str]
    Properties: NotRequired[ReadOnly[Mapping[str, Any]]]


class Parameter(TypedDict):
    Type: str
    Default: NotRequired[str | int | float]
    Description: NotRequired[str]
    AllowedValues: NotRequired[list[str]]
    AllowedPattern: NotRequired[str]
    ConstraintDescription: NotRequired[str]
    MinLength: NotRequired[int | str]  # CloudFormation takes "255" as well as 255, and templates in the wild use both
    MaxLength: NotRequired[int | str]
    MinValue: NotRequired[int | float | str]
    MaxValue: NotRequired[int | float | str]
    NoEcho: NotRequired[bool]


class Output(TypedDict):
    Value: Expr[str]
    Description: NotRequired[str]
    Export: NotRequired[dict[str, Expr[str]]]
    Condition: NotRequired[str]


type ForEachCollection = list[str] | Ref
# The JSON/YAML array holds an identifier, a collection and a resource fragment in that order.
type ForEach = list[str | ForEachCollection | LoopResources | Resources]
type ResourceEntry = AnyResource | ForEach
type Resources[Entry = AnyResource] = dict[str, Entry]
type LoopResources = Resources[ResourceEntry]


class HasResources(Protocol):
    """A pattern handle: anything with a `resources` dict to put in a template."""

    @property
    def resources(self) -> Resources: ...


class Template(TypedDict):
    AWSTemplateFormatVersion: NotRequired[str]
    Description: NotRequired[str]
    Metadata: NotRequired[dict[str, Any]]
    Parameters: NotRequired[dict[str, Parameter]]
    Rules: NotRequired[dict[str, Any]]
    Mappings: NotRequired[dict[str, dict[str, Any]]]
    Conditions: NotRequired[dict[str, ConditionFn]]
    Transform: NotRequired[str | list[str | dict[str, Any]] | list[str] | dict[str, Any]]
    Globals: NotRequired[dict[str, Any]]  # AWS SAM: defaults for every function, API and table
    Resources: Resources | LoopResources
    Outputs: NotRequired[dict[str, Output]]


def build(
    type_name: str,
    props: Mapping[str, Any],
    depends_on: DependsOn | None = None,
    deletion_policy: DeletionPolicy | None = None,
    update_replace_policy: UpdateReplacePolicy | None = None,
    condition: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Any:
    """Assemble a resource dict. Returns `Any`; each factory declares its precise type."""
    out: dict[str, Any] = {"Type": type_name}
    if props:
        out["Properties"] = dict(props)
    for key, value in (
        ("DependsOn", depends_on),
        ("DeletionPolicy", deletion_policy),
        ("UpdateReplacePolicy", update_replace_policy),
        ("Condition", condition),
        ("Metadata", metadata),
    ):
        if value is not None:
            out[key] = value
    return out
