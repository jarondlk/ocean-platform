import json
import subprocess

import pytest

from deploy.gcp.beta.b3 import prepare_experiment_read_context as package

SYNTHESIS = 'orchestration/research_synthesis.py'
RUNS = 'orchestration/research_runs.py'


def has_history():
    try:
        package.b2.git('cat-file', '-e', package.b2.BASE_REVISION + '^{commit}')
    except subprocess.CalledProcessError:
        return False
    return True


pytestmark = pytest.mark.skipif(not has_history(), reason='needs full Git history')


@pytest.fixture
def prepare(monkeypatch, tmp_path):
    """Run the packager on HEAD's committed sources, with optional edits to them."""
    revision = package.b2.git('rev-parse', 'HEAD^{commit}').decode().strip()
    committed, edits = package.b2.committed, {}

    def read(selected, name, *, current=False):
        raw = committed(selected, name)
        return raw + edits.get(name, b'') if selected == revision else raw

    monkeypatch.setattr(package.b2, 'committed', read)

    def run(edited=(), **profile):
        edits.update(dict.fromkeys(edited, b'\n# unreviewed\n'))
        return package.prepare(revision, tmp_path.resolve() / 'context', **profile)

    run.context = tmp_path / 'context'
    return run


def test_sweep_profile_packages_the_reviewed_changes_and_proves_their_imports(prepare):
    result = prepare(research_sweep_trial=True)
    assert set(result['package']['superseded_sources']) == {
        *package.TRIAL_SUPERSEDED, 'orchestration/cloud_research_dispatch.py', SYNTHESIS}
    assert set(package.SWEEP_REVIEWED) == {RUNS, SYNTHESIS}
    sources = json.loads((prepare.context / 'source-manifest.json').read_text())['sources']
    dockerfile = (prepare.context / 'Dockerfile').read_text()
    for name, reviewed in package.SWEEP_REVIEWED.items():
        raw = (prepare.context / 'application' / name).read_bytes()
        assert raw == package.b2.committed(reviewed, name)
        assert sources[name] == package.b2.digest(raw)
        assert f'application/{name} /opt/ocean/{name}\n' in dockerfile
    proof = json.loads((prepare.context / 'cloudbuild.json').read_text())['steps'][2]['args'][-1]
    assert proof == package.OFFLINE_PROOF + package.TRIAL_PROOF + package.SWEEP_PROOF
    compile(proof, 'proof', 'exec')


@pytest.mark.parametrize('name', ['orchestration/research_evidence.py', 'schema/context_catalogue.py'])
def test_an_unlisted_change_is_rejected(prepare, name):
    with pytest.raises(ValueError, match=f'Unexpected change or missing supersession: {name}'):
        prepare([name], research_sweep_trial=True)
    assert not prepare.context.exists()


@pytest.mark.parametrize('name', [RUNS, SYNTHESIS])
def test_an_edit_after_the_reviewed_commit_is_rejected(prepare, name):
    with pytest.raises(ValueError, match=f'Unreviewed change since the recorded supersession: {name}'):
        prepare([name], research_sweep_trial=True)
    assert not prepare.context.exists()


@pytest.mark.parametrize('profile', [{}, {'research_trial': True}])
def test_earlier_profiles_do_not_inherit_later_supersessions(prepare, profile):
    with pytest.raises(ValueError, match='Unexpected change or missing supersession'):
        prepare(**profile)
    assert SYNTHESIS not in package.TRIAL_SUPERSEDED
    assert not prepare.context.exists()
