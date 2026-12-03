from pathlib import Path
from types import ModuleType

import cfn_typed as cfn
from cfn_typed.checks import find_all_problems
from cfn_typed.cli import main
from cfn_typed.testing import assert_template_ok


def test_resource_loop_passes_all_checks(tmp_path: Path) -> None:
    template: cfn.Template = {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Transform": "AWS::LanguageExtensions",
        "Parameters": {"Names": {"Type": "CommaDelimitedList"}},
        "Resources": {
            "Fn::ForEach::Topics": [
                "Name", cfn.ref("Names"),
                {"Topic${Name}": {"Type": "AWS::SNS::Topic", "Properties": {"TopicName": cfn.ref("Name")}}},
            ],
        },
    }
    schemas = ModuleType("test_types")
    assert find_all_problems(template, schemas) == {}
    assert_template_ok(template, schemas)
    path = tmp_path / "topics.yaml"
    path.write_text(cfn.to_yaml(template))
    assert main(argv=["check", str(path)], schemas=schemas) == 0


def test_nested_loop_names_and_scope() -> None:
    template = cfn.with_language_extensions({
        "Transform": ["AWS::Serverless-2016-10-31"],
        "Parameters": {"Names": {"Type": "CommaDelimitedList"}},
        "Resources": cfn.combine(
            {"Queue": {"Type": "AWS::SQS::Queue"}},
            cfn.for_each("Groups", "Group", ["A"], cfn.for_each(
                "Topics", "Name", cfn.ref("Names"),
                {"Topic&{Group}${Name}": {"Type": "AWS::SNS::Topic", "Properties": {"TopicName": cfn.sub("${Group}-${Name}")}}},
            )),
        ),
        "Outputs": {"Outside": {"Value": cfn.ref("Name")}},
    })
    assert template["Transform"] == ["AWS::LanguageExtensions", "AWS::Serverless-2016-10-31"]
    assert cfn.with_language_extensions(template) == template
    problems = find_all_problems(template)
    assert list(problems) == ["references"]
    assert len(problems["references"]) == 1
    assert "Outputs.Outside" in problems["references"][0]


def test_malformed_loop_and_invalid_body_id_have_source_paths() -> None:
    problems = find_all_problems({
        "Resources": {
            "Fn::ForEach::Broken": ["Item"],
            "Fn::ForEach::Valid": ["Item", ["One"], {"Bad-${Item}": {"Type": "AWS::SNS::Topic"}}],
        },
    })
    assert len(problems["references"]) == len(problems["limits"]) == 1
    assert problems["references"][0].startswith("Resources.Fn::ForEach::Broken:")
    assert problems["limits"][0].startswith("Resources.Fn::ForEach::Valid.Bad-${Item}:")
