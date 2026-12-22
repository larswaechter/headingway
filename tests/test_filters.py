import datetime as dt

import pytest

from headingway import Chunk, Filter, Index, TextSource


def chunk(document="guides/setup.md", heading_path=("Setup",), **metadata):
    return Chunk(
        id=f"{document}#x:0",
        document=document,
        section_id=f"{document}#x",
        heading_path=heading_path,
        text="text",
        start_line=1,
        end_line=1,
        token_count=1,
        metadata=metadata,
    )


def matches(spec, c):
    return Filter(spec).matches_chunk(c)


def test_equality_and_list_contains():
    c = chunk(lang="de", tags=["billing", "cards"])
    assert matches({"lang": "de"}, c)
    assert not matches({"lang": "en"}, c)
    assert matches({"tags": "cards"}, c)
    assert matches({"lang": {"eq": "de"}}, c)


def test_tags_are_case_insensitive_other_fields_are_not():
    c = chunk(lang="de", tags=["Billing"])
    assert matches({"tags": "billing"}, c)
    assert not matches({"lang": "DE"}, c)


def test_any_all_not():
    c = chunk(tags=["cards", "api"], audience="public")
    assert matches({"tags": {"any": ["billing", "cards"]}}, c)
    assert not matches({"tags": {"any": ["billing"]}}, c)
    assert matches({"tags": {"all": ["cards", "api"]}}, c)
    assert not matches({"tags": {"all": ["cards", "billing"]}}, c)
    assert matches({"audience": {"not": "internal"}}, c)
    assert not matches({"audience": {"not": ["internal", "public"]}}, c)


def test_missing_field_matches_only_not():
    c = chunk()
    assert not matches({"lang": "de"}, c)
    assert not matches({"version": {"gte": 1}}, c)
    assert matches({"audience": {"not": "internal"}}, c)
    assert matches({"lang": {"exists": False}}, c)


def test_ranges_numbers_and_dates():
    c = chunk(version=2, updated=dt.date(2026, 3, 1))
    assert matches({"version": {"gte": 2, "lt": 3}}, c)
    assert not matches({"version": {"gt": 2}}, c)
    assert matches({"updated": {"after": "2026-01-01"}}, c)
    assert not matches({"updated": {"before": "2026-01-01"}}, c)
    assert matches({"updated": {"gte": dt.date(2026, 3, 1)}}, c)
    assert not matches({"version": {"gte": "abc"}}, c)  # not comparable


def test_bool_is_not_a_number():
    assert not matches({"published": 1}, chunk(published=True))
    assert matches({"published": True}, chunk(published=True))


def test_built_in_fields():
    c = chunk(document="guides/billing/refunds.md", heading_path=("Refunds", "Limits"))
    assert matches({"path": {"glob": "guides/**"}}, c)
    assert not matches({"path": {"glob": "guides/*.md"}}, c)
    assert matches({"folder": "guides/billing"}, c)
    assert matches({"heading_path": "Limits"}, c)


def test_built_in_fields_take_precedence_over_metadata():
    assert matches({"path": "a.md"}, chunk(document="a.md", path="other"))


def test_combining_filters_narrows():
    c = chunk(lang="de", tags=["cards"])
    app = Filter({"lang": "de"})
    assert (app & {"tags": "cards"}).matches_chunk(c)
    assert not (app & {"tags": "billing"}).matches_chunk(c)
    assert not (Filter({"lang": "en"}) & {"tags": "cards"}).matches_chunk(c)


def test_empty_filter_matches_everything():
    assert Filter().matches_chunk(chunk())
    assert not Filter()
    assert Filter.of(None).matches_chunk(chunk())


@pytest.mark.parametrize(
    "spec",
    [
        {"tags": {"anyof": ["x"]}},
        {"tags": ["x"]},
        {"tags": {"any": []}},
        {"path": {"glob": 3}},
        {"version": {"gte": [1]}},
        {"lang": {}},
        {"lang": {"exists": "yes"}},
    ],
)
def test_invalid_filters_raise(spec):
    with pytest.raises(ValueError):
        Filter(spec)


def test_filter_must_be_a_dict():
    with pytest.raises(TypeError):
        Filter("lang=de")


def test_documents_with_broken_frontmatter_never_match_by_a_missing_field():
    broken = chunk(frontmatter_error="invalid YAML", team="docs")
    assert not matches({"audience": {"not": "internal"}}, broken)
    assert not matches({"audience": {"exists": False}}, broken)
    assert not matches({"path": {"glob": "**"}, "audience": {"not": "internal"}}, broken)
    assert matches({"team": {"not": "sales"}}, broken)  # known, e.g. passed by the source
    assert matches({"path": {"glob": "guides/**"}}, broken)
    assert matches({}, broken)


@pytest.mark.filterwarnings("ignore:.*metadata ignored")
def test_broken_frontmatter_does_not_expose_an_internal_document(tmp_path):
    text = "---\naudience: internal\ntitle: a: b\n---\n# Pay\n\nsalary table\n"
    public = {"audience": {"not": "internal"}}
    for _ in range(2):  # built, then loaded from the file
        with Index(TextSource({"pay.md": text}), index_path=tmp_path / "i.sqlite") as index:
            assert index.search("salary", filters=public) == []
            assert index.session(filters=public).execute("read", {"path": "pay.md"}).is_error
            assert len(index.search("salary")) == 1
