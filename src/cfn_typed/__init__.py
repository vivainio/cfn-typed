"""cfn_typed — CloudFormation as typed Python dicts.

Resource factories live in generated modules (`cfn_typed.aws.sqs`, ...); this
package holds the intrinsics, template types and a few helpers.
"""

from cfn_typed.comments import note
from cfn_typed.base import AnyResource, ForEach, HasResources, LoopResources, Output, Parameter, Resources, Tag, Template
from cfn_typed.helpers import combine, for_each, merge, tags, with_language_extensions
from cfn_typed.params import Params, dynamic_ssm
from cfn_typed.policy import (
    AnyStatement, NotActionStatement, PolicyDocument, Statement, StatementOrIf, allow, assume_role_policy, deny,
    policy_document, statement_if,
)
from cfn_typed.render import to_json, to_yaml
from cfn_typed.intrinsics import (
    ConditionFn, Expr, Intrinsic, and_, arn, base64, cidr, condition_ref, equals, find_in_map, get_att, get_azs, if_, import_value,
    join, not_, or_, ref, select, split, sub,
)

__all__ = [
    "AnyResource", "AnyStatement", "ConditionFn", "Expr", "ForEach", "HasResources", "Intrinsic", "LoopResources", "NotActionStatement", "Output", "Parameter", "Params",
    "PolicyDocument", "Resources", "Statement", "StatementOrIf", "Tag", "Template",
    "allow", "and_", "arn", "assume_role_policy", "base64", "cidr", "combine", "condition_ref", "deny", "dynamic_ssm", "equals",
    "find_in_map", "for_each", "get_att", "get_azs", "if_", "import_value", "join", "merge", "not_", "note", "or_", "policy_document", "ref",
    "select", "split", "statement_if", "sub", "tags", "to_json", "to_yaml", "with_language_extensions",
]
