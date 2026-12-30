import pytest

from ingestion.provenance_snapshot import GcsSnapshotStore, LocalSnapshotStore, SnapshotConflict, StoredObject


def test_local_store_never_overwrites_an_immutable_object(tmp_path):
    store = LocalSnapshotStore(tmp_path)
    store.create("manifests/one.json", b"one")
    with pytest.raises(SnapshotConflict, match="already exists"):
        store.create("manifests/one.json", b"other")
    assert store.read("manifests/one.json").data == b"one"


def test_local_pointer_compare_and_swap_rejects_stale_generation(tmp_path):
    store = LocalSnapshotStore(tmp_path)
    first_generation = store.replace("latest.json", b"first", expected_generation=0)
    store.replace("latest.json", b"second", expected_generation=first_generation)

    with pytest.raises(SnapshotConflict, match="generation changed"):
        store.replace("latest.json", b"stale", expected_generation=first_generation)

    assert store.read("latest.json").data == b"second"


def test_gcs_store_uses_prefix_and_generation_preconditions():
    class FakeBlob:
        def __init__(self, name):
            self.name = name
            self.data = None
            self.generation = None
            self.upload_preconditions = []

        def upload_from_string(self, data, *, content_type, if_generation_match):
            assert content_type == "application/json"
            self.upload_preconditions.append(if_generation_match)
            self.data = data
            self.generation = int(self.generation or 0) + 1

        def download_as_bytes(self, *, if_generation_match):
            assert if_generation_match == self.generation
            return self.data

        def reload(self):
            return None

    class FakeBucket:
        def __init__(self):
            self.blobs = {}

        def blob(self, name):
            return self.blobs.setdefault(name, FakeBlob(name))

    class FakeClient:
        def __init__(self):
            self.selected_bucket = None
            self.value = FakeBucket()

        def bucket(self, name):
            self.selected_bucket = name
            return self.value

    client = FakeClient()
    store = GcsSnapshotStore(bucket="test-bucket", prefix="provenance", client=client)

    assert store.create("manifests/one.json", b"one") == 1
    assert store.replace("latest.json", b"pointer", expected_generation=0) == 1
    assert store.read("manifests/one.json") == StoredObject(data=b"one", generation=1)
    assert client.selected_bucket == "test-bucket"
    assert sorted(client.value.blobs) == [
        "provenance/latest.json",
        "provenance/manifests/one.json",
    ]
    assert client.value.blobs["provenance/manifests/one.json"].upload_preconditions == [0]
    assert client.value.blobs["provenance/latest.json"].upload_preconditions == [0]
