"""Regression checks for bidirectional automatic source completion."""
import sqlite3
from pathlib import Path

from fragnade import db, fetch, service

FIX = Path(__file__).parent.parent / 'fixtures'
FRA = 'https://www.fragrantica.com/perfume/Dior/Sauvage-Eau-de-Parfum-48100.html'
PMO = 'https://www.parfumo.com/Perfumes/Dior/Sauvage_Eau_de_Parfum'


def add(url, status='owned'):
    return service.add_url({}, url, status)['key']


def test_parfumo_first_automatically_enriches_from_fragrantica(offline):
    key = add(PMO)
    p = service.detail(key)
    assert key == 'pmo:Dior/Sauvage_Eau_de_Parfum'
    assert p['has_fragrantica'] and p['has_parfumo']
    assert p['fragrantica_url'] == FRA
    assert p['data']['notes']['base notes']
    assert p['wear'] and p['longevity'] == 0.8
    assert 'longevity' not in p['data']['votes']
    assert offline.count(PMO) == 1 and offline.count(FRA) == 1
    assert add(FRA, status=None) == key
    assert len(service.shelf()) == 1
    assert service.recommendations()


def test_refresh_via_linked_source_preserves_original_entry():
    key = add(PMO)
    service.log_wear(key)
    result = service.add_url({}, FRA, refresh=True)
    assert result['key'] == key
    assert len(service.detail(key)['wears']) == 1
    with db.connect() as c:
        assert not db.get(c, 'fra:48100')['data']


def test_refresh_via_linked_parfumo_preserves_original_entry():
    key = add(FRA)
    result = service.add_url({}, PMO, refresh=True)
    assert result['key'] == key
    with db.connect() as c:
        assert not db.get(c, 'pmo:Dior/Sauvage_Eau_de_Parfum')['data']


def test_saved_page_enriches_existing_parfumo_key_and_keeps_wears():
    key = add(PMO)
    with db.connect() as c:
        db.set_shelf(c, key, rating=4, fill_pct=60)
    service.log_wear(key)
    page = (FIX / 'sauvage-edp-browser.html').read_text(encoding='utf-8')
    assert service.import_html(page, 'owned')['key'] == key
    p = service.detail(key)
    assert p['rating'] == 4 and len(p['wears']) == 1 and p['shelf']['fill_pct'] == 60
    assert p['data']['votes']['longevity']['long lasting'] == '6.4k'
    service.add_url({}, PMO, refresh=True)
    assert service.detail(key)['data']['votes']['longevity']['long lasting'] == '6.4k'


def test_uncertain_reverse_match_requires_confirmation(monkeypatch):
    monkeypatch.setattr(service, 'SURE', 1.01)
    key = add(PMO)
    p = service.detail(key)
    assert not p['has_fragrantica'] and p['fragrantica_suggest']['url'] == FRA
    service.answer_fragrantica({}, key, True)
    assert service.detail(key)['has_fragrantica']


def test_rejecting_reverse_match_does_not_fetch_perfume(monkeypatch, offline):
    monkeypatch.setattr(service, 'SURE', 1.01)
    key = add(PMO)
    service.answer_fragrantica({}, key, False)
    assert FRA not in offline
    assert service.detail(key)['fragrantica_suggest'] is None


def test_failed_secondary_fetch_keeps_primary_perfume(monkeypatch):
    def unavailable(url):
        raise RuntimeError('Source temporarily unavailable')
    monkeypatch.setitem(fetch.FETCHERS, 'fragrantica', unavailable)
    job = {}
    service.add_url(job, PMO, 'owned')
    assert "Couldn't check Fragrantica" in job['warning']
    assert service.shelf()[0]['has_parfumo']


def test_failed_parfumo_detail_does_not_undo_fragrantica_add(monkeypatch):
    original = fetch.FETCHERS['parfumo']
    def unavailable(url):
        if url == PMO:
            raise RuntimeError('Source temporarily unavailable')
        return original(url)
    monkeypatch.setitem(fetch.FETCHERS, 'parfumo', unavailable)
    job = {}
    service.add_url(job, FRA, 'owned')
    assert "Couldn't read Parfumo" in job['warning']
    assert service.shelf()[0]['has_fragrantica']


def test_name_search_knows_multiword_brands_on_empty_shelf():
    assert service.find('Tom Ford Oud Wood')['brand'] == 'Tom Ford'
    assert service.find('Layton Parfums de Marly')['brand'] == 'Parfums de Marly'
    assert service.find('Unknown fragrance')['brand_known'] is False
    assert service.find('Tom Ford')['lookup_ready'] is False
    assert service.find('Tom Ford Oud Wood')['lookup_ready'] is True


def test_unknown_fragrance_name_is_not_mistaken_for_a_brand():
    result = service.find('Qasida')
    assert result['brand'] == '' and not result['lookup_ready']


def test_fragrantica_can_be_enabled_for_the_running_session(monkeypatch):
    monkeypatch.setenv('FRAGNADE_NO_FRAGRANTICA_FETCH', '1')
    assert not fetch.fragrantica_enabled()
    fetch.set_fragrantica_enabled(True)
    assert fetch.fragrantica_enabled()
    fetch.set_fragrantica_enabled(False)
    assert not fetch.fragrantica_enabled()


def test_false_environment_value_does_not_disable_fragrantica(monkeypatch):
    monkeypatch.setenv('FRAGNADE_NO_FRAGRANTICA_FETCH', '0')
    assert fetch.fragrantica_enabled()


def test_importing_linked_parfumo_page_reuses_fragrantica_entry():
    key = add(FRA)
    page = (FIX / 'parfumo-sauvage-edp.html').read_text(encoding='utf-8')
    assert service.import_html(page, 'owned')['key'] == key
    assert len(service.shelf()) == 1


def test_readding_existing_parfumo_entry_completes_missing_source(monkeypatch):
    original = fetch.FETCHERS['fragrantica']
    def unavailable(url):
        raise RuntimeError('Offline')
    monkeypatch.setitem(fetch.FETCHERS, 'fragrantica', unavailable)
    key = add(PMO)
    assert not service.detail(key)['has_fragrantica']
    monkeypatch.setitem(fetch.FETCHERS, 'fragrantica', original)
    assert add(PMO) == key
    assert service.detail(key)['has_fragrantica']


def test_both_sources_searched_and_brand_cache_reused(offline):
    result = service.find_online({}, 'Dior Sauvage EDP', 'Dior')
    assert {m['source'] for m in result['matches']} == {'fragrantica', 'parfumo'}
    before = list(offline)
    service.find_online({}, 'Dior Sauvage EDP', 'Dior')
    assert offline == before


def test_fragrantica_failure_still_returns_parfumo_results(monkeypatch):
    def unavailable(url):
        raise RuntimeError('Source temporarily unavailable')
    monkeypatch.setitem(fetch.FETCHERS, 'fragrantica', unavailable)
    result = service.find_online({}, 'Dior Sauvage EDP', 'Dior')
    assert result['matches'] and result['warnings']
    assert all(m['source'] == 'parfumo' for m in result['matches'])


def test_linked_discovery_stubs_do_not_duplicate_search_results():
    key = add(PMO)
    keys = [m['key'] for m in service.find('Dior Sauvage EDP')['matches']]
    assert key in keys and 'fra:48100' not in keys


def test_old_database_migrates_without_losing_shelf(monkeypatch, tmp_path):
    folder = tmp_path / 'older'
    folder.mkdir()
    schema = db.SCHEMA.replace('  fragrantica_url TEXT, fragrantica TEXT, fragrantica_suggest TEXT,\n', '')
    with sqlite3.connect(folder / 'fragnade.db') as c:
        c.executescript(schema)
        c.execute("INSERT INTO perfumes(key, source, name) VALUES('fra:1', 'fragrantica', 'My bottle')")
        c.execute("INSERT INTO shelf(key, status, rating) VALUES('fra:1', 'owned', 5)")
    monkeypatch.setenv('FRAGNADE_DATA', str(folder))
    db.init()
    db.init()
    with db.connect() as c:
        assert db.get(c, 'fra:1')['fragrantica'] is None
        assert c.execute("SELECT rating FROM shelf WHERE key='fra:1'").fetchone()[0] == 5
