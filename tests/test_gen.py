from typing import Any

import pytest
from pathlib import Path

from cfn_typed import typegen as gen

WIDGET: dict[str, Any] = {
    "typeName": "AWS::Foo::Widget",
    "definitions": {
        "Part": {"type": "object", "properties": {"N": {"type": "integer"}}, "required": ["N"]},
        "Node": {"type": "object", "properties": {"Next": {"$ref": "#/definitions/Node"}}},
        "Tag": {"type": "object", "properties": {"Key": {"type": "string"}, "Value": {"type": "string"}}},
    },
    "properties": {
        "Id": {"type": "string"},
        "Name": {"type": "string"},
        "Part": {"$ref": "#/definitions/Part"},
        "Node": {"$ref": "#/definitions/Node"},
        "Names": {"type": "array", "items": {"type": "string"}},
        "Labels": {"type": "object", "patternProperties": {".*": {"type": "string"}}},
        "Tags": {"type": "array", "items": {"$ref": "#/definitions/Tag"}},
    },
    "required": ["Name"],
    "readOnlyProperties": ["/properties/Id"],
}


def load() -> dict[str, Any]:
    ns: dict[str, Any] = {}
    exec(compile(gen.render_module("AWS::Foo", [WIDGET]), "<widget>", "exec"), ns)
    return ns


def test_generated_module_builds_resources() -> None:
    ns = load()
    part = ns["WidgetPart"](N=1)
    assert ns["widget"](Name="w", Part=part, depends_on="Other") == {
        "Type": "AWS::Foo::Widget",
        "Properties": {"Name": "w", "Part": {"N": 1}},
        "DependsOn": "Other",
    }


def test_read_only_properties_are_excluded_and_recursion_terminates() -> None:
    ns = load()
    assert "Id" not in ns["WidgetProps"].__annotations__
    assert "Next" in ns["WidgetNode"].__annotations__
    assert "WidgetTag" not in ns  # shared Tag type is reused


def test_imports_are_compact_and_only_what_is_used() -> None:
    src = gen.render_module("AWS::Foo", [WIDGET], docs=False)
    header = src.split("\n\n\n")[0]
    assert "from typing import" in header and "from cfn_typed.base import" in header
    assert " as _" not in header  # plain names, no aliases
    assert "Unpack" in header and "Literal" in header
    assert "Mapping" in header  # the Labels map uses it
    plain = gen.render_module("AWS::Foo", [{"typeName": "AWS::Foo::Bar", "properties": {"N": {"type": "integer"}}}], docs=False)
    assert "Mapping" not in plain.split("\n\n\n")[0]


def test_definitions_cannot_shadow_imported_names() -> None:
    schema = {"typeName": "AWS::Foo::Build", "properties": {"X": {"type": "string"}}}
    ns: dict[str, Any] = {}
    exec(compile(gen.render_module("AWS::Foo", [schema]), "<build>", "exec"), ns)
    assert ns["build2"](X="v") == {"Type": "AWS::Foo::Build", "Properties": {"X": "v"}}  # `build` stays the helper


def test_no_docs_drops_docstrings_but_not_types() -> None:
    schema = {**WIDGET, "description": "A widget.", "properties": {
        **WIDGET["properties"], "Name": {"type": "string", "description": "The name."}}}
    with_docs = gen.render_module("AWS::Foo", [schema])
    without = gen.render_module("AWS::Foo", [schema], docs=False)
    assert "The name." in with_docs and "A widget." in with_docs
    assert "The name." not in without and "A widget." not in without
    assert len(without) < len(with_docs)
    ns: dict[str, Any] = {}
    exec(compile(without, "<widget>", "exec"), ns)
    assert ns["widget"](Name="w") == {"Type": "AWS::Foo::Widget", "Properties": {"Name": "w"}}


def test_generated_files_opt_out_of_formatters_and_linters() -> None:
    lines = gen.render_module("AWS::Foo", [WIDGET]).splitlines()
    assert lines[0].startswith(gen.MARKER)  # `cfn-typegen` recognises its own files by this line
    assert lines[1:3] == ["# fmt: off", "# ruff: noqa"]


SEARCH_SET: list[dict[str, Any]] = [
    {"typeName": "AWS::ElasticLoadBalancingV2::LoadBalancer", "description": "An application or network load balancer."},
    {"typeName": "AWS::ElasticLoadBalancingV2::Listener", "description": "Listens on a port of a load balancer."},
    {"typeName": "AWS::ElasticLoadBalancing::LoadBalancer", "description": "A classic load balancer."},
    {"typeName": "AWS::Route53::RecordSet", "description": "Can point at a load balancer."},
    {"typeName": "AWS::SQS::Queue", "description": "A queue."},
]


def names(found: list[dict[str, Any]]) -> list[str]:
    return [s["typeName"] for s in found]


def test_search_requires_every_word_and_ignores_case() -> None:
    assert "AWS::SQS::Queue" not in names(gen.search(SEARCH_SET, ["LOAD", "balancer"]))
    assert names(gen.search(SEARCH_SET, ["queue"])) == ["AWS::SQS::Queue"]
    assert gen.search(SEARCH_SET, ["load", "nonsense"]) == []


def test_search_ranks_resource_name_then_type_name_then_description() -> None:
    assert names(gen.search(SEARCH_SET, ["loadbalancer"])) == [
        "AWS::ElasticLoadBalancing::LoadBalancer",    # in the resource name, shorter first
        "AWS::ElasticLoadBalancingV2::LoadBalancer",
    ]
    found = names(gen.search(SEARCH_SET, ["load", "balancer"]))
    assert found[:2] == ["AWS::ElasticLoadBalancing::LoadBalancer", "AWS::ElasticLoadBalancingV2::LoadBalancer"]
    # "balancer" is not in "ElasticLoadBalancing", so these two match through their descriptions only
    assert found[2:] == ["AWS::Route53::RecordSet", "AWS::ElasticLoadBalancingV2::Listener"]


def test_search_hides_descriptions_that_only_repeat_the_name() -> None:
    assert gen._BOILERPLATE.fullmatch("Resource Type definition for AWS::Foo::Bar")
    assert gen._BOILERPLATE.fullmatch("Resource schema for AWS::Foo::Bar.")
    assert not gen._BOILERPLATE.fullmatch("Resource Type definition for AWS::Foo::Bar, which does more")


def test_search_command_prints_names(capsys: Any, tmp_path: Any) -> None:
    import json
    import zipfile

    zip_path = tmp_path / "schemas.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for i, schema in enumerate(SEARCH_SET):
            zf.writestr(f"{i}.json", json.dumps(schema))
    gen.main(["search", "queue", "--schemas", str(zip_path)])
    captured = capsys.readouterr()
    assert captured.out.startswith("AWS::SQS::Queue") and "A queue." in captured.out
    assert "1 match" in captured.err


def test_header_records_which_schema_snapshot_generated_the_file(tmp_path: Any) -> None:
    import hashlib
    import json
    import zipfile

    assert "Schema snapshot" not in gen.render_module("AWS::Foo", [WIDGET])  # only when a stamp is given
    zip_path = tmp_path / "schemas.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("w.json", json.dumps(WIDGET))
    stamp = gen.schema_stamp(zip_path)
    assert stamp == "sha256:" + hashlib.sha256(zip_path.read_bytes()).hexdigest()[:12]
    out = tmp_path / "types"
    gen.main(["--out", str(out), "--schemas", str(zip_path), "AWS::Foo::Widget"])
    header = (out / "foo.py").read_text().splitlines()
    assert header[0].startswith(gen.MARKER) and f"# Schema snapshot: {stamp}" in header[:6]


def test_refresh_redownloads_only_when_asked_and_keeps_the_cache_on_failure(tmp_path: Any, monkeypatch: Any) -> None:
    import zipfile

    source = tmp_path / "source.zip"
    cache = tmp_path / "cache" / "schemas.zip"

    def publish(content: str) -> None:
        with zipfile.ZipFile(source, "w") as zf:
            zf.writestr("a.json", content)

    monkeypatch.setattr(gen, "SCHEMA_URL", source.as_uri())
    publish("{}")
    gen.ensure_schemas(cache)                       # first use downloads
    first = cache.read_bytes()
    publish('{"typeName": "AWS::New::Thing"}')
    gen.ensure_schemas(cache)                       # cached: not downloaded again
    assert cache.read_bytes() == first
    gen.ensure_schemas(cache, refresh=True)         # --refresh picks up the new snapshot
    assert cache.read_bytes() != first
    good = cache.read_bytes()
    monkeypatch.setattr(gen, "SCHEMA_URL", (tmp_path / "missing.zip").as_uri())
    with pytest.raises(OSError):
        gen.ensure_schemas(cache, refresh=True)
    assert cache.read_bytes() == good               # a failed refresh leaves the old cache intact
    assert list(cache.parent.iterdir()) == [cache]  # and no half-downloaded file


def test_schemas_path_that_does_not_exist_is_the_download_target(tmp_path: Any, monkeypatch: Any) -> None:
    import json
    import zipfile

    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as zf:
        zf.writestr("q.json", json.dumps({"typeName": "AWS::SQS::Queue", "properties": {"QueueName": {"type": "string"}}, "additionalProperties": False}))
    monkeypatch.setattr(gen, "SCHEMA_URL", source.as_uri())
    (tmp_path / "cfn-typegen.toml").write_text('out = "gen"\ntypes = ["AWS::SQS::Queue"]\nschemas = ".schemas/CloudformationSchema.zip"\n')
    target = tmp_path / ".schemas" / "CloudformationSchema.zip"
    gen.main(["--config", str(tmp_path / "cfn-typegen.toml")])
    assert target.is_file() and (tmp_path / "gen" / "sqs.py").is_file()
    source.unlink()                                  # a restored cache is enough: nothing is downloaded
    gen.main(["--config", str(tmp_path / "cfn-typegen.toml")])


def test_init_repo_scaffolds_a_types_only_package(tmp_path: Any) -> None:
    root = tmp_path / "acme-cfn"
    gen.main(["init-repo", "acme-cfn", "AWS::S3::*", "AWS::SQS::Queue", "--dir", str(root)])
    assert 'name = "acme-cfn"' in (root / "pyproject.toml").read_text()
    assert 'packages = ["src/acme_cfn"]' in (root / "pyproject.toml").read_text()
    config = gen.load_config(root / "cfn-typegen.toml")
    assert config["types"] == ["AWS::S3::*", "AWS::SQS::Queue"] and config["out"] == str(root / "src/acme_cfn")
    assert "uv run cfn-typegen --refresh" in (root / ".github/workflows/refresh.yml").read_text()
    assert (root / "src/acme_cfn/py.typed").exists()
    with pytest.raises(SystemExit):  # will not write into a directory that has files
        gen.main(["init-repo", "acme-cfn", "--dir", str(root)])


def test_init_repo_without_types_generates_everything(tmp_path: Any) -> None:
    gen.main(["init-repo", "acme-cfn", "--dir", str(tmp_path / "r")])
    assert gen.load_config(tmp_path / "r" / "cfn-typegen.toml")["all"] is True


def test_config_paths_resolve_against_the_file(tmp_path: Any) -> None:
    (tmp_path / "x.toml").write_text('out = "gen"\ntypes = ["AWS::SQS::Queue"]\ntemplates = ["t.json"]\n')
    config = gen.load_config(tmp_path / "x.toml")
    assert config == {"out": str(tmp_path / "gen"), "types": ["AWS::SQS::Queue"], "templates": [str(tmp_path / "t.json")]}


def test_config_flag_points_at_a_file_and_rejects_a_missing_one(tmp_path: Any) -> None:
    with pytest.raises(SystemExit):
        gen.main(["--config", str(tmp_path / "nope.toml")])


def test_overrides_relax_and_require_top_level_properties_and_stack_is_corrected_by_default() -> None:
    stack = {"typeName": "AWS::CloudFormation::Stack", "properties": {"StackName": {"type": "string"}, "TemplateURL": {"type": "string"}}, "required": ["StackName"]}
    ns: dict[str, Any] = {}
    exec(compile(gen.render_module("AWS::CloudFormation", [stack]), "<stack>", "exec"), ns)
    assert ns["StackProps"].__required_keys__ == {"TemplateURL"}

    extra = gen.Overrides.of(optional=["AWS::Foo::Widget.Name"], required=["AWS::Foo::Widget.Part"])
    ns = {}
    exec(compile(gen.render_module("AWS::Foo", [WIDGET], overrides=extra), "<widget>", "exec"), ns)
    assert ns["WidgetProps"].__required_keys__ == {"Part"}
    with pytest.raises(SystemExit):
        gen.prop_overrides(["NoDotHere"])


def test_lists_are_covariant_sequences_except_lists_of_strings() -> None:
    src = gen.render_module("AWS::Foo", [WIDGET], docs=False)
    assert "Names: NotRequired[Expr[list[Expr[str]]]]" in src  # a str must not satisfy a list of strings
    assert "Tags: NotRequired[Expr[Sequence[Expr[Tag]]]]" in src
    assert "Sequence" in src.split("\n\n\n")[0]


def test_literal_enums_are_off_by_default_and_a_flag_turns_them_on() -> None:
    schema = {
        "typeName": "AWS::Foo::Dial",
        "definitions": {"Level": {"type": "integer", "enum": [1, 2, 3]}},
        "properties": {
            "Mode": {"type": "string", "enum": ["fast", "slow"]},
            "Level": {"$ref": "#/definitions/Level"},
            "Name": {"type": "string"},
            "Mixed": {"type": "string", "enum": ["a", None]},  # not all scalars: left as a plain str
        },
    }
    plain = gen.render_module("AWS::Foo", [schema], constraints=False)
    assert "Mode: NotRequired[Expr[str]]" in plain and "Literal[" not in plain.split("class DialProps")[1].split("class Dial(")[0]

    literal = gen.render_module("AWS::Foo", [schema], constraints=False, literal_enums=True)
    assert "Mode: NotRequired[Expr[Literal['fast', 'slow']]]" in literal
    assert "Level: NotRequired[Expr[Literal[1, 2, 3]]]" in literal
    assert "Name: NotRequired[Expr[str]]" in literal and "Mixed: NotRequired[Expr[str]]" in literal
    ns: dict[str, Any] = {}
    exec(compile(literal, "<dial>", "exec"), ns)
    assert ns["dial"](Mode="fast")["Properties"] == {"Mode": "fast"}


def test_property_types_avoid_resource_names_of_the_service(tmp_path: Any) -> None:
    """`Role.Policy` and the resource `RolePolicy` both want the name RolePolicy; the resource keeps it,
    whether or not it is among the generated types, so the property type's name does not depend on the selection."""
    role = {
        "typeName": "AWS::Foo::Role",
        "definitions": {"Policy": {"type": "object", "properties": {"N": {"type": "integer"}}}},
        "properties": {"Policies": {"type": "array", "items": {"$ref": "#/definitions/Policy"}}},
    }
    role_policy = {"typeName": "AWS::Foo::RolePolicy", "properties": {"X": {"type": "string"}}}
    alone = gen.render_module("AWS::Foo", [role])
    assert "class RolePolicy(" in alone  # no sibling known: the property type keeps the name
    gen.write(tmp_path / "a", [role], universe=[role, role_policy])
    gen.write(tmp_path / "b", [role, role_policy], universe=[role, role_policy])
    for out in ("a", "b"):
        src = (tmp_path / out / "foo.py").read_text()
        assert "class RolePolicyProperty(" in src  # the property type
    assert "class RolePolicy(ResourceAttrs)" in (tmp_path / "b" / "foo.py").read_text()


# -- AWS SAM: its template-wide schema, cut into registry-style schemas --

SAM_DOC: dict[str, Any] = {
    "definitions": {
        "samtranslator__internal__schema_source__aws_serverless_function__Resource": {
            "properties": {
                "Type": {"enum": ["AWS::Serverless::Function"]},
                "Properties": {"$ref": "#/definitions/samtranslator__internal__schema_source__aws_serverless_function__Properties"},
            },
        },
        "samtranslator__internal__schema_source__aws_serverless_function__Properties": {
            "additionalProperties": False,
            "required": ["Handler"],
            "properties": {
                "Handler": {"type": "string", "markdownDescription": "The entry point."},
                "Events": {"type": "object", "additionalProperties": {"$ref": "#/definitions/QueueEvent"}},
            },
        },
        "QueueEvent": {
            "additionalProperties": False,
            "required": ["Type"],
            "properties": {
                "Type": {"enum": ["SQS"], "type": "string"},
                "Properties": {"allOf": [{"$ref": "#/definitions/samtranslator__internal__schema_source__aws_serverless_function__QueueProps"}]},
            },
        },
        "samtranslator__internal__schema_source__aws_serverless_function__QueueProps": {
            "type": "object", "properties": {"Queue": {"type": "string"}}, "required": ["Queue"],
        },
        "Unrelated": {"type": "string"},
    },
}


def test_sam_schema_is_cut_into_one_registry_style_schema_per_resource() -> None:
    from cfn_typed.samschema import sam_schemas

    (schema,) = sam_schemas(SAM_DOC)
    assert schema["typeName"] == "AWS::Serverless::Function"
    assert schema["required"] == ["Handler"]
    assert schema["properties"]["Handler"]["description"] == "The entry point."
    assert set(schema["definitions"]) == {"QueueEvent", "QueueProps"}  # SAM's long generated prefixes are dropped
    assert schema["definitions"]["QueueEvent"]["properties"]["Properties"] == {"$ref": "#/definitions/QueueProps"}


def test_sam_types_generate_with_literal_event_types_and_build_resources() -> None:
    from cfn_typed.samschema import sam_schemas

    ns: dict[str, Any] = {}
    source = gen.render_module("AWS::Serverless", sam_schemas(SAM_DOC))
    exec(compile(source, "<sam>", "exec"), ns)
    assert "Type: Expr[Literal['SQS']]" in source
    fn = ns["function"](Handler="app.handler", Events={"q": {"Type": "SQS", "Properties": {"Queue": "arn"}}})
    assert fn["Type"] == "AWS::Serverless::Function"
    assert fn["Properties"]["Events"]["q"]["Properties"] == {"Queue": "arn"}


def test_sam_option_adds_the_serverless_module_and_records_the_release(tmp_path: Any, monkeypatch: Any) -> None:
    import json

    from cfn_typed import samschema

    monkeypatch.setattr(samschema, "SAM_CACHE", tmp_path / "cache")
    ensure = samschema.ensure_sam
    (tmp_path / "cache").mkdir()
    samschema.cache_path("v9.9.9").write_text(json.dumps(SAM_DOC))
    assert ensure("v9.9.9") == samschema.cache_path("v9.9.9")  # cached: no download

    import zipfile

    zip_path = tmp_path / "schemas.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("q.json", json.dumps({**WIDGET, "typeName": "AWS::Foo::Widget"}))
    out = tmp_path / "out"
    gen.main(["--out", str(out), "--schemas", str(zip_path), "--sam", "v9.9.9", "AWS::Serverless::*", "AWS::Foo::*"])
    text = (out / "serverless.py").read_text()
    assert "sam:v9.9.9" in text and "def function(" in text
    assert (out / "foo.py").exists()


def test_sam_resources_take_connectors_and_ignore_globals_and_leave_getatt_unchecked() -> None:
    from cfn_typed.samschema import sam_schemas

    ns: dict[str, Any] = {}
    source = gen.render_module("AWS::Serverless", sam_schemas(SAM_DOC))
    exec(compile(source, "<sam>", "exec"), ns)
    fn = ns["function"](Handler="h", connectors={"ToQueue": {"Properties": {}}}, ignore_globals=["Timeout"])
    assert fn["Connectors"] == {"ToQueue": {"Properties": {}}} and fn["IgnoreGlobals"] == ["Timeout"]
    assert "Connectors" not in ns["function"](Handler="h")
    assert ns["ATTRIBUTES"] == {}  # no entry: GetAtt on a SAM resource is not checked


def test_s3_schemas_are_copied_with_the_aws_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "CACHE", tmp_path / "cache" / "CloudformationSchema.zip")
    calls = []

    def fake_run(cmd, check):
        calls.append(cmd)
        Path(cmd[4]).write_bytes(b"zip")

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    got = gen.ensure_schemas("s3://bkt/schemas/x.zip")
    assert got == tmp_path / "cache" / "s3" / "bkt" / "schemas" / "x.zip" and got.read_bytes() == b"zip"
    assert calls[0][:4] == ["aws", "s3", "cp", "s3://bkt/schemas/x.zip"]
    gen.ensure_schemas("s3://bkt/schemas/x.zip")        # cached: no second copy
    assert len(calls) == 1
    gen.ensure_schemas("s3://bkt/schemas/x.zip", refresh=True)
    assert len(calls) == 2


def test_install_schema_replaces_the_default(tmp_path, monkeypatch):
    import zipfile
    monkeypatch.setattr(gen, "CACHE", tmp_path / "cache" / "CloudformationSchema.zip")
    src = tmp_path / "new.zip"
    with zipfile.ZipFile(src, "w") as zf:
        zf.writestr("a.json", "{}")

    calls = []

    def fake_run(cmd, check):
        calls.append(cmd)
        Path(cmd[4]).write_bytes(src.read_bytes())

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    assert gen.install_schema("s3://bkt/x.zip", profile="prod") == gen.CACHE
    assert calls[-1][-2:] == ["--profile", "prod"]
    assert gen.CACHE.read_bytes() == src.read_bytes()
    assert gen.ensure_schemas() == gen.CACHE            # now the default
