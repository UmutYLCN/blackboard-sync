"""Guards for site/releases.json and the script that keeps it current after a release."""
import copy
import importlib.util
import json
import re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
SCRIPT = SITE.parent / 'scripts' / 'update-releases-manifest.py'
DOWNLOAD = 'https://github.com/UmutYLCN/blackboard-sync/releases/download/'

spec = importlib.util.spec_from_file_location('update_releases_manifest', SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def manifest():
    return json.loads((SITE / 'releases.json').read_text(encoding='utf-8'))


def release(tag='v2.1.0', **extra):
    version = tag.lstrip('v')
    return {
        'tagName': tag,
        'publishedAt': '2027-01-15T10:00:00Z',
        'url': f'https://github.com/UmutYLCN/blackboard-sync/releases/tag/{tag}',
        'isPrerelease': False,
        'isDraft': False,
        'assets': [
            {'name': 'SHA256SUMS.txt', 'url': f'{DOWNLOAD}{tag}/SHA256SUMS.txt'},
            {'name': f'Blackboard-Sync-{version}.dmg', 'url': f'{DOWNLOAD}{tag}/Blackboard-Sync-{version}.dmg'},
        ],
        **extra,
    }


def test_shipped_manifest_shape():
    data = manifest()
    assert data['schema'] == 1
    platforms = data['apps']['blackboard-sync']
    assert set(platforms) == {'macos', 'windows'}
    mac = platforms['macos']
    assert mac['distribution'] == 'dmg'
    assert re.fullmatch(r'\d+\.\d+\.\d+', mac['version'])
    assert mac['url'].startswith(DOWNLOAD) and mac['url'].endswith(f"Blackboard-Sync-{mac['version']}.dmg")
    assert re.fullmatch(r'\d{4}-\d{2}-\d{2}', mac['date'])
    assert platforms['windows']['distribution'] == 'microsoft-store'
    assert platforms['windows']['url'].startswith('https://apps.microsoft.com/')


def test_releases_json_is_public_and_uncached():
    ignored = {line.strip() for line in (SITE / '.assetsignore').read_text(encoding='utf-8').splitlines()}
    assert 'releases.json' not in ignored
    assert re.search(r'^/releases\.json\n  Cache-Control: no-cache', (SITE / '_headers').read_text(encoding='utf-8'), re.M)


def test_a_newer_dmg_release_updates_the_macos_entry_only():
    data = manifest()
    windows = copy.deepcopy(data['apps']['blackboard-sync']['windows'])
    changed, message = script.update(data, release())
    assert changed and message == '2.1.0'
    mac = data['apps']['blackboard-sync']['macos']
    assert mac == {
        'distribution': 'dmg',
        'version': '2.1.0',
        'url': f'{DOWNLOAD}v2.1.0/Blackboard-Sync-2.1.0.dmg',
        'page': 'https://github.com/UmutYLCN/blackboard-sync/releases/tag/v2.1.0',
        'date': '2027-01-15',
    }
    assert data['apps']['blackboard-sync']['windows'] == windows


def test_releases_that_must_not_change_the_manifest():
    for rel, reason in [
        (release(isPrerelease=True), 'pre-release'),
        (release(isDraft=True), 'pre-release'),
        (release('v1.7.1'), 'not newer'),
        (release('v2.0.0'), 'not newer'),
        (release('release-2'), 'not vX.Y.Z'),
        ({**release(), 'assets': [{'name': 'SHA256SUMS.txt', 'url': f'{DOWNLOAD}v2.1.0/SHA256SUMS.txt'}]}, 'no .dmg'),
        ({**release(), 'assets': [{'name': 'x.dmg', 'url': 'https://evil.example/x.dmg'}]}, 'no .dmg'),
    ]:
        data = manifest()
        changed, message = script.update(data, rel)
        assert not changed and reason in message, (rel, message)
        assert data == manifest()


def test_a_store_entry_is_never_overwritten_by_a_dmg_release():
    data = manifest()
    data['apps']['blackboard-sync']['macos'] = {
        'distribution': 'app-store', 'version': '3.0.0', 'url': 'https://apps.apple.com/app/id1', 'page': 'https://apps.apple.com/app/id1', 'date': '2027-02-01',
    }
    before = copy.deepcopy(data)
    changed, message = script.update(data, release('v3.1.0'))
    assert not changed and 'app-store' in message
    assert data == before


def test_cli_writes_the_manifest(tmp_path, capsys):
    path = tmp_path / 'releases.json'
    path.write_text((SITE / 'releases.json').read_text(encoding='utf-8'), encoding='utf-8')
    rel = tmp_path / 'release.json'
    rel.write_text(json.dumps(release()), encoding='utf-8')
    assert script.main(['--manifest', str(path), '--release', str(rel)]) == 0
    assert capsys.readouterr().out.strip() == 'updated 2.1.0'
    assert json.loads(path.read_text(encoding='utf-8'))['apps']['blackboard-sync']['macos']['version'] == '2.1.0'
    assert path.read_text(encoding='utf-8').endswith('}\n')
