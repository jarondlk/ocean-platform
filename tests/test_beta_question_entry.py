"""Pure entry/configuration checks; never acquire credentials or connect SQL."""
import json

import pytest

from api.v1_beta_question_entry import validate_environment
from api.v1_beta_question_services import load_question_configuration, load_research_daily_limit, load_research_trial
from api.v1_host import RESEARCH_DAILY_LIMIT_ENV, RESEARCH_TRIAL_ENV
from tests.test_cloud_research_dispatch import cloud_settings


def environment(role="api"):
    user = "ocean_v1_serving" if role == "api" else "ocean_v1_research_controller"
    return {"DEPLOYMENT_ENV": "production", "OCEAN_V1_PROJECT_ID": "ocean-v1-beta-20261101",
        "OCEAN_V1_CATALOGUE_MODE": "sealed-gcs-research-v1", "OCEAN_V1_DATABASE_USER": user,
        "OCEAN_V1_DATABASE_URL": "postgresql+psycopg2://" + user + ":synthetic-test-only@127.0.0.1:5432/ocean_v1_beta",
        "OCEAN_V1_SQL_CONNECTION_NAME": "ocean-v1-beta-20261101:asia-northeast1:ocean-v1-beta-sql",
        "OCEAN_V1_RESEARCH_CONFIG_JSON": json.dumps({"cloud": cloud_settings().model_dump(),
            "model": {"model": "gemini-3.8-flash", "location": "global", "max_output_tokens": 4096}})}


@pytest.mark.parametrize("role", ["api", "controller"])
def test_explicit_roles_validate_without_external_effects(role):
    assert validate_environment(environment(role), role) is None


@pytest.mark.parametrize("field,value", [
    ("DEPLOYMENT_ENV", "development"), ("OCEAN_V1_PROJECT_ID", "legacy-project"),
    ("DATABASE_URL", "ambient-target"), ("OCEAN_V1_CATALOGUE_MODE", "sealed-gcs-context-v1"),
    ("ENABLE_V1_EXPERIMENT_DISPATCH", "true"), ("ENABLE_V1_RESEARCH_CONTROLLER", "invalid"),
    ("OCEAN_V1_DATABASE_USER", "postgres"),
    ("OCEAN_V1_DATABASE_URL", "postgresql+psycopg2://ocean_v1_serving:synthetic@legacy.invalid:5432/ocean_v1_beta"),
    ("OCEAN_V1_SQL_CONNECTION_NAME", "legacy:asia-northeast1:sql"),
])
def test_wrong_targets_ambient_config_and_experiments_cannot_start_research(field, value):
    with pytest.raises(ValueError):
        validate_environment({**environment(), field: value}, "api")


def test_controller_cannot_reuse_serving_sql_identity():
    with pytest.raises(ValueError):
        validate_environment(environment("api"), "controller")


def test_configuration_has_exactly_one_bounded_explicit_source(tmp_path):
    raw = environment()["OCEAN_V1_RESEARCH_CONFIG_JSON"]
    path = tmp_path / "research.json"
    path.write_text(raw)
    assert load_question_configuration(str(path)) == load_question_configuration(document_json=raw)
    for kwargs in [{}, {"filename": str(path), "document_json": raw},
                   {"document_json": raw[:-1] + ',"api_key":"never-accepted"}'},
                   {"document_json": '{"cloud":{},"cloud":{},"model":{}}'}, {"document_json": "x" * 16385}]:
        with pytest.raises(ValueError):
            load_question_configuration(**kwargs)


def trial_configuration(**overrides):
    return {"version": "ocean-v1-beta-research-trial-v1", "opens_at": "2026-11-24T00:00:00Z",
            "closes_at": "2026-11-24T10:00:00Z", "run_limit": 2, "answer_limit": 1, **overrides}


def test_trial_is_optional_and_serving_only():
    assert load_research_trial(environment()) is None
    for trial, sweep_only in ((trial_configuration(), False), (trial_configuration(sweep_only=True), True)):
        raw = json.dumps(trial)
        assert validate_environment({**environment(), RESEARCH_TRIAL_ENV: raw}, "api") is None
        assert load_research_trial({**environment(), RESEARCH_TRIAL_ENV: raw}).sweep_only is sweep_only
    with pytest.raises(ValueError):
        validate_environment({**environment("controller"), RESEARCH_TRIAL_ENV: raw}, "controller")


@pytest.mark.parametrize("overrides", [
    {"closes_at": "2026-11-25T00:00:01Z"}, {"closes_at": "2026-11-23T00:00:00Z"},
    {"opens_at": "2026-11-24T00:00:00+09:00"}, {"run_limit": True}, {"answer_limit": 4},
    {"sweep_only": "true"}, {"extra_key": "refused"},
])
def test_trial_rejects_unbounded_or_ambiguous_configuration(overrides):
    with pytest.raises(ValueError):
        load_research_trial({**environment(), RESEARCH_TRIAL_ENV: json.dumps(trial_configuration(**overrides))})


def daily_limit_configuration(**overrides):
    return {"version": "ocean-v1-beta-research-daily-limit-v1", "questions": 2, "answers": 1, **overrides}


def test_daily_limit_is_optional_serving_only_and_excludes_a_trial():
    assert load_research_daily_limit(environment()) is None
    raw = json.dumps(daily_limit_configuration())
    selected = {**environment(), RESEARCH_DAILY_LIMIT_ENV: raw}
    assert validate_environment(selected, "api") is None
    assert load_research_daily_limit(selected).questions == 2
    with pytest.raises(ValueError):
        validate_environment({**environment("controller"), RESEARCH_DAILY_LIMIT_ENV: raw}, "controller")
    with pytest.raises(ValueError):
        validate_environment({**selected, RESEARCH_TRIAL_ENV: json.dumps(trial_configuration())}, "api")


@pytest.mark.parametrize("overrides", [
    {"questions": 0}, {"questions": 101}, {"questions": True}, {"questions": "2"}, {"answers": 0},
    {"answers": None}, {"version": "ocean-v1-beta-research-trial-v1"}, {"extra_key": "refused"},
])
def test_daily_limit_rejects_unbounded_or_ambiguous_configuration(overrides):
    with pytest.raises(ValueError):
        load_research_daily_limit({**environment(),
            RESEARCH_DAILY_LIMIT_ENV: json.dumps(daily_limit_configuration(**overrides))})
