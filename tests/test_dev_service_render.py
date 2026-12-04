"""The dev service is the live service with only its own identity, address, secrets and database swapped."""
import copy
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location('render_dev', Path(__file__).parents[1] / 'deploy/gcp-v1/dev-environment/render_dev_service.py')
render_dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render_dev)
REPO = 'asia-northeast1-docker.pkg.dev/ocean-v1-beta-20261101/ocean-v1-beta/'
API, FRONTEND = REPO + 'snapshot-api@sha256:' + 'a' * 64, REPO + 'frontend@sha256:' + 'b' * 64
SECRETS = ','.join(f'secret-alias-{i}:projects/1/secrets/{name}' for i, name in enumerate(
    ['ocean-v1-beta-auth', 'ocean-v1-beta-internal', 'ocean-v1-beta-oauth', 'ocean-v1-beta-serving-database'], 1))


def env(**values):
    return [{'name': k, 'value': v} for k, v in values.items()]


def live():
    return {'apiVersion': 'serving.knative.dev/v1', 'kind': 'Service',
            'metadata': {'name': 'ocean-v1-beta-serving', 'namespace': '1', 'labels': {'system': 'ocean-v1', 'cloud.googleapis.com/location': 'x'},
                         'annotations': {'run.googleapis.com/ingress': 'internal-and-cloud-load-balancing',
                                         'run.googleapis.com/default-url-disabled': 'true', 'serving.knative.dev/creator': 'someone'}},
            'spec': {'template': {'metadata': {'name': 'rev-1', 'annotations': {'run.googleapis.com/secrets': SECRETS,
                                                                                 'autoscaling.knative.dev/maxScale': '1'}},
                                  'spec': {'serviceAccountName': 'ocean-v1-beta-serving@ocean-v1-beta-20261101.iam.gserviceaccount.com',
                                           'containers': [
                {'name': 'frontend', 'image': 'old-fe', 'env': env(AUTH_URL='https://oceaninfobio.com', V1_PUBLIC_ORIGIN='https://oceaninfobio.com', DEPLOYMENT_ENV='production'),
                 'startupProbe': {'httpGet': {'httpHeaders': [{'name': 'Host', 'value': 'oceaninfobio.com'},
                                                              {'name': 'X-Forwarded-Host', 'value': 'oceaninfobio.com'},
                                                              {'name': 'X-Forwarded-Port', 'value': '443'}]}}},
                {'name': 'api', 'image': 'old-api', 'env': env(OCEAN_V1_HOST_CONFIG='/opt/ocean/beta-host-config.json',
                                                               OCEAN_V1_DATABASE_USER='ocean_v1_serving', OCEAN_ASSISTANT_DATA='/opt/ocean/assistant-data')},
                {'name': 'sql-proxy', 'image': 'proxy'}]}},
                     'traffic': [{'revisionName': 'rev-1', 'percent': 100}]}}


def values(container):
    return {e['name']: e['value'] for e in container['env']}


def test_dev_service_swaps_only_what_makes_it_its_own_site():
    dev = render_dev.render(live(), api_image=API, frontend_image=FRONTEND)
    assert dev['metadata']['name'] == 'ocean-v1-dev-serving'
    assert dev['metadata']['annotations']['run.googleapis.com/default-url-disabled'] == 'true'
    assert 'serving.knative.dev/creator' not in dev['metadata']['annotations']
    assert dev['metadata']['labels'] == {'system': 'ocean-v1', 'environment': 'dev'}
    template = dev['spec']['template']
    assert 'name' not in template['metadata'] and template['metadata']['annotations']['autoscaling.knative.dev/maxScale'] == '1'
    assert template['metadata']['annotations']['run.googleapis.com/secrets'] == SECRETS.replace(
        'ocean-v1-beta-auth', 'ocean-v1-dev-auth').replace('ocean-v1-beta-internal', 'ocean-v1-dev-internal').replace(
        'ocean-v1-beta-serving-database', 'ocean-v1-dev-serving-database')
    assert template['spec']['serviceAccountName'].startswith('ocean-v1-dev-serving@')
    frontend, api, proxy = template['spec']['containers']
    assert (frontend['image'], api['image'], proxy['image']) == (FRONTEND, API, 'proxy')
    assert values(frontend) == {'AUTH_URL': 'https://dev.oceaninfobio.com', 'V1_PUBLIC_ORIGIN': 'https://dev.oceaninfobio.com', 'DEPLOYMENT_ENV': 'production'}
    assert [h['value'] for h in frontend['startupProbe']['httpGet']['httpHeaders']] == ['dev.oceaninfobio.com', 'dev.oceaninfobio.com', '443']
    assert values(api) == {'OCEAN_V1_HOST_CONFIG': '/opt/ocean/dev-host-config.json', 'OCEAN_V1_DATABASE_USER': 'ocean_v1_dev_serving',
                           'OCEAN_ASSISTANT_DATA': '/opt/ocean/assistant-data'}
    assert dev['spec']['traffic'] == [{'latestRevision': True, 'percent': 100}]


@pytest.mark.parametrize('change', [
    lambda d: d['metadata'].update(name='other'),
    lambda d: d['spec']['template']['spec'].update(serviceAccountName='x@y'),
    lambda d: d['spec']['template']['metadata']['annotations'].update({'run.googleapis.com/secrets': SECRETS + ',secret-alias-5:projects/1/secrets/extra'}),
    lambda d: d['spec']['template']['spec']['containers'][0]['env'][0].update(value='https://beta.oceaninfobio.com'),
    lambda d: d['spec']['template']['spec']['containers'][1]['env'].pop(1),
    lambda d: d['spec']['template']['spec']['containers'].pop(2),
])
def test_unexpected_live_settings_stop_the_render(change):
    document = copy.deepcopy(live())
    change(document)
    with pytest.raises(render_dev.RenderError):
        render_dev.render(document, api_image=API, frontend_image=FRONTEND)


def test_images_must_be_digests_from_the_project_repository():
    with pytest.raises(render_dev.RenderError):
        render_dev.render(live(), api_image=REPO + 'snapshot-api:latest', frontend_image=FRONTEND)
