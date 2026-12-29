"""Two accounts against everything that reads a person's own data: every route, every state, and the chat (invented data)."""
from concurrent.futures import ThreadPoolExecutor
import json
from types import SimpleNamespace
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from api import user_data_routes
from api import user_data_satellite as satellite
from api import user_data_station_routes
from api.user_data_chat import _loader, switched_on
from assistant.own_data import OwnDataset, OwnTools
from tests.test_assistant_tools import tools as ocean  # noqa: F401  (fixture)
from tests.test_user_data import OTHER, client, draft, named, post, upload, upload_new  # noqa: F401  (fixtures)
from tests.test_user_data_chat import assistant  # noqa: F401  (fixture)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

FISH = "Engraulis japonicus"
OWNER = {}


def files(word):
    """An invented survey in which every text a person wrote holds `word`."""
    return {"samples": f"sample_id,site,collected_at,lat,lon,project\n{word}-1,{word} bay,2024-06-01 09:30,38.3,141.5,{word} project\n"
                       f"{word}-2,{word} bay,2024-07-01 09:30,38.3,141.5,{word} project\n".encode(),
            "detections": f"sample_id,taxon,reads\n{word}-1,{FISH},12\n{word}-1,{word} fish,3\n".encode()}


def make(http, word, state, **claims):
    dataset = post(http, "create", {"name": word + " survey", "kind": "edna"}, **claims).json()["dataset"]["id"]
    post(http, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo", "collected_by": word + " person", "method": word + " method", "notes": word + " notes"}}, **claims)
    for role, content in files(word).items():
        assert upload(http, dataset, role, content, **claims).status_code == 200
    if state != "draft":
        assert post(http, "update", {"id": dataset, "status": "ready"}, **claims).status_code == 200
        assert post(http, "update", {"id": dataset, "chat": True}, **claims).status_code == 200
    if state == "off":
        post(http, "update", {"id": dataset, "status": "off"}, **claims)
    if state == "waiting":
        assert upload_new(http, dataset, "samples", files(word)["samples"], **claims).json()["dataset"]["replacement"]
    if state == "deleted":
        assert post(http, "delete", {"id": dataset}, **claims).json() == {"deleted": True}
    return dataset


def requests_for(dataset, key):
    """Every route, with an id taken from somewhere else."""
    content = {"filename": "x.csv", "content": "YSxi"}
    return [("get", {}), ("update", {"name": "Mine"}), ("update", {"status": "off"}), ("update", {"status": "ready"}), ("update", {"chat": True}),
            ("update", {"details": {"time_zone": "UTC"}}), ("update", {"names": {"Secret fish": None}}),
            *[("download", {"role": role}) for role in ("samples", "detections")],
            *[("upload", {"role": role, "replace": replace, **content}) for role in ("samples", "detections") for replace in (False, True)],
            *[("replace", {"action": action}) for action in ("check", "use", "cancel")],
            ("site", {"key": key}), ("casts", {}), ("logger", {}), ("station", {"key": key}), ("station-cast", {"key": key, "cast": key}), ("satellite", {"on": True}), ("satellite", {"on": False}), ("delete", {})]


def table(engine):
    with engine.connect() as connection:
        return [connection.execute(text("SELECT * FROM " + name + " ORDER BY dataset_id")).all() for name in ("user_dataset", "user_dataset_file")]


def test_every_route_is_covered_here():
    without_id = {"list", "create", "sites", "taxon", "stations"}
    assert {"/my-data/" + name for name, _ in requests_for("", "")} | {"/my-data/" + name for name in without_id} == user_data_routes.PATHS | user_data_station_routes.PATHS


@pytest.mark.parametrize("state", ["draft", "ready", "off", "waiting", "deleted"])
def test_a_guessed_id_answers_exactly_like_one_that_never_existed(named, monkeypatch, state):  # noqa: F811
    http, engine = named
    monkeypatch.setattr(satellite, "fetch", lambda *_: pytest.fail("nothing may be looked up for someone else"))
    dataset = make(http, "Secret", state)
    key = user_data_routes._site_key(SimpleNamespace(dataset_id=dataset), "Secret bay")
    if state == "ready":
        assert post(http, "site", {"id": dataset, "key": key}).status_code == 200  # the key is right: only the person is wrong
    before = table(engine)
    for name, body in requests_for(dataset, key):
        mine = post(http, name, {"id": dataset, **body}, **OTHER)
        nobody = post(http, name, {"id": "0" * 32, **body}, **OTHER)
        assert (mine.status_code, mine.content) == (nobody.status_code, nobody.content), (name, body)
        assert name == "delete" or mine.status_code == 404
        assert b"Secret" not in mine.content
    for name, body in (("list", {}), ("sites", {}), ("stations", {}), ("taxon", {"name": FISH})):
        assert b"Secret" not in post(http, name, body, **OTHER).content and dataset.encode() not in post(http, name, body, **OTHER).content
    assert table(engine) == before


@pytest.mark.parametrize("state, used", [("draft", False), ("off", False), ("deleted", False), ("waiting", True), ("ready", True)])
def test_only_datasets_in_use_reach_the_pages_and_the_chat(named, state, used):  # noqa: F811
    http, engine = named
    dataset = make(http, "Secret", state)
    key = user_data_routes._site_key(SimpleNamespace(dataset_id=dataset), "Secret bay")
    assert bool(post(http, "sites").json()["sites"]) is used
    assert bool(post(http, "taxon", {"name": FISH}).json()["datasets"]) is used
    assert post(http, "site", {"id": dataset, "key": key}).status_code == (200 if used else 404)
    assert bool(switched_on(http.app.state.chat_session_factory, person(engine, "subject-1"))) is used


def test_waiting_files_are_never_in_a_result(named):  # noqa: F811
    http, engine = named
    dataset = make(http, "Old", "ready")
    for role, content in files("Waiting").items():
        upload_new(http, dataset, role, content)
    seen = [post(http, name, body).text for name, body in (("list", {}), ("sites", {}), ("taxon", {"name": FISH}), ("download", {"id": dataset, "role": "samples"}),
        ("site", {"id": dataset, "key": user_data_routes._site_key(SimpleNamespace(dataset_id=dataset), "Old bay")}))]
    own = OwnTools(switched_on(http.app.state.chat_session_factory, person(engine, "subject-1")), None)
    seen += [json.dumps(result, default=str) for result in (own.my_datasets(), own.my_samples(), own.my_detection_frequency())]
    assert not any("Waiting" in text for text in seen) and "Old bay" in seen[1] + seen[-1] + seen[-2]


def person(engine, subject):
    with engine.connect() as connection:
        found = connection.execute(text("SELECT id FROM app_user WHERE auth_subject = :s"), {"s": subject}).scalar_one()
    return found if isinstance(found, uuid.UUID) else uuid.UUID(str(found))


def test_two_people_reading_at_once_only_ever_get_their_own(named):  # noqa: F811
    http, engine = named
    people = {"Alpha": OWNER, "Beta": OTHER}
    ids = {word: make(http, word, "ready", **claims) for word, claims in people.items()}
    factory, subjects = http.app.state.chat_session_factory, {"Alpha": person(engine, "subject-1"), "Beta": person(engine, "subject-2")}

    def read(turn):
        word = ("Alpha", "Beta")[turn % 2]
        key = user_data_routes._site_key(SimpleNamespace(dataset_id=ids[word]), word + " bay")
        name, body = (("sites", {}), ("taxon", {"name": FISH}), ("site", {"id": ids[word], "key": key}), ("get", {"id": ids[word]}), ("list", {}))[turn // 2 % 5]
        answer = post(http, name, body, **people[word])
        own = OwnTools(switched_on(factory, subjects[word]), None)
        return word, answer.status_code, answer.text + json.dumps([own.my_datasets(), own.my_samples()], default=str)
    with ThreadPoolExecutor(8) as pool:
        for word, status, seen in pool.map(read, range(40)):
            other = "Beta" if word == "Alpha" else "Alpha"
            assert status == 200 and word in seen and other not in seen and ids[other] not in seen


def test_knowing_a_dataset_id_is_not_enough_for_the_chat(named):  # noqa: F811
    http, engine = named
    dataset = make(http, "Secret", "ready")
    load = _loader(http.app.state.chat_session_factory, person(engine, "subject-2"), dataset)
    result = OwnTools([OwnDataset(dataset, "guessed", "", load)], None).my_datasets()
    assert result["error"] and "Secret" not in json.dumps(result)


class Scripted:
    """Stands in for the model: asks for the given lookups, then answers. Keeps what it was sent."""

    def __init__(self, calls):
        self.calls, self.sent = calls, []

    def generate_content_stream(self, model, contents, config):
        self.sent.append(str(contents) + str(config.system_instruction))
        asked = any(part.function_response for content in contents for part in content.parts or [])
        parts = [SimpleNamespace(function_call=None, text="ok", thought=False)] if asked else [
            _call(name, args) for name, args in self.calls]
        yield SimpleNamespace(usage_metadata=None, candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts))])


def _call(name, args):
    from google.genai import types
    return types.Part(function_call=types.FunctionCall(name=name, args=args))


def answered(assistant, model, own):  # noqa: F811
    assistant.client.models = model
    return [event for event in assistant.stream([], "How is my survey?", own) if event["type"] == "done"][0]


def test_one_shared_assistant_never_carries_rows_from_one_question_to_the_next(named, assistant, ocean, monkeypatch):  # noqa: F811
    from google.genai import types
    monkeypatch.setattr(types, "Content", lambda role, parts: SimpleNamespace(role=role, parts=[
        SimpleNamespace(function_response=getattr(p, "function_response", None), text=str(p)) for p in parts]))
    http, engine = named
    for word, claims in (("Alpha", OWNER), ("Beta", OTHER)):
        make(http, word, "ready", **claims)
    factory, calls = http.app.state.chat_session_factory, [("my_datasets", {}), ("my_samples", {}), ("compare_my_site", {"site": "Beta bay"})]
    for word, subject in (("Alpha", "subject-1"), ("Beta", "subject-2"), ("Alpha", "subject-1")):
        other, model = {"Alpha": "Beta", "Beta": "Alpha"}[word], Scripted(calls)
        done = json.dumps(answered(assistant, model, OwnTools(switched_on(factory, person(engine, subject)), ocean)), default=str)
        assert word + " bay" in model.sent[-1] and word + " survey" in done
        assert other + " survey" not in model.sent[-1] + done and other + "-1" not in model.sent[-1] + done
    # Someone with nothing switched on: the same lookups don't exist, whatever the model asks for.
    model = Scripted(calls)
    done = json.dumps(answered(assistant, model, None), default=str)
    assert "Alpha" not in model.sent[-1] + done and "unknown tool" in model.sent[-1] and "Beta survey" not in model.sent[-1]


def test_a_database_failure_during_a_lookup_tells_the_model_nothing(named, assistant, ocean, monkeypatch):  # noqa: F811
    from google.genai import types
    monkeypatch.setattr(types, "Content", lambda role, parts: SimpleNamespace(role=role, parts=[
        SimpleNamespace(function_response=getattr(p, "function_response", None), text=str(p)) for p in parts]))
    http, engine = named
    make(http, "Secret", "ready")
    me, factory = person(engine, "subject-1"), http.app.state.chat_session_factory
    own = OwnTools(switched_on(factory, me), ocean)

    def lost(*_):
        raise OperationalError("SELECT user_dataset.name WHERE user_dataset.user_id = %(id)s", {"id": str(me)}, Exception("connection lost"))
    monkeypatch.setattr(user_data_routes, "_one", lost)
    model = Scripted([("my_datasets", {})])
    done = json.dumps(answered(assistant, model, own), default=str)
    assert "my_datasets" in done
    assert str(me) not in model.sent[-1] + done and "SELECT" not in model.sent[-1] + done


def test_nothing_a_person_wrote_is_printed_or_logged(named, capfd, caplog):  # noqa: F811
    http, _ = named
    make(http, "Secret", "waiting")
    for name, body in (("sites", {}), ("taxon", {"name": FISH}), ("list", {})):
        post(http, name, body)
    shown = capfd.readouterr()
    assert "Secret" not in shown.out + shown.err + caplog.text


def test_suspended_and_viewer_accounts_reach_nothing(named):  # noqa: F811
    http, engine = named
    dataset = make(http, "Secret", "ready")
    with engine.begin() as connection:
        connection.execute(text("UPDATE app_user SET status = 'suspended' WHERE auth_subject = 'subject-1'"))
    for name, body in (("list", {}), ("get", {"id": dataset}), ("sites", {}), ("download", {"id": dataset, "role": "samples"})):
        answer = post(http, name, body)
        assert answer.status_code in (401, 403) and "Secret" not in answer.text


def test_the_same_file_and_names_in_two_accounts_stay_apart(named):  # noqa: F811
    http, _ = named
    first, second = make(http, "Same", "ready"), make(http, "Same", "ready", **OTHER)
    assert first != second
    assert post(http, "delete", {"id": second}, **OTHER).json() == {"deleted": True}
    assert post(http, "get", {"id": first}).status_code == 200 and draft(http, **OTHER) != first
