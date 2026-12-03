"""Real synthetic workflow and restart; requires installed Pheno-Ranker.

Run explicitly in the native integration environment. Results are not mocked;
the disposable runtime never uses the user's datasets or saved conversations.
"""
import json
import csv
import io
from pathlib import Path
import time
import zipfile
from urllib.parse import urlsplit

from playwright.sync_api import expect
from test_release_journey_browser import desktop_page


def test_import_filter_save_and_analyse(desktop_page, tmp_path):
    page = desktop_page
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    root = Path(__file__).resolve().parents[1]
    archive = tmp_path / 'journey.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
        source = root / 'datasets/synthetic-longitudinal-demo'
        for path in source.rglob('*'):
            if path.is_file():
                bundle.write(path, 'journey/' + str(path.relative_to(source)))
        bundle.writestr('journey/resource.json', json.dumps(dict(
            manifest_version=1, schema_version=1, dataset_id='journey-demo', version='1',
            name='Journey synthetic demo', description='Bundled fictional data for an isolated workflow test.')))
    response = page.request.post('/resources/upload', data=archive.read_bytes(),
                                 headers={'Content-Type': 'application/zip'})
    assert response.ok, response.text()
    job_id = response.json()['id']
    deadline = time.monotonic() + 60
    while True:
        job = next(item for item in page.request.get('/resources/jobs').json()['jobs'] if item['id'] == job_id)
        assert job['stage'] not in ('failed', 'cancelled'), job
        if job['stage'] == 'ready':
            break
        assert time.monotonic() < deadline, job
        page.wait_for_timeout(200)
    page.reload(wait_until='networkidle')
    page.locator('#datasetsTabBtn').click()
    page.locator('#datasetPicker [data-dataset-checkbox="journey-demo"]').check()
    page.locator('#loadBtn').click()
    expect(page.locator('#loadStatus')).to_contain_text('Loaded 38 patients', timeout=30000)
    page.locator('#dashboardTabBtn').click()
    page.locator('#dashboardPatientsBtn').click()
    patients = page.locator('#dashboardPatientsPanel')
    patients.locator('[data-disease="Crohn Disease"]').click()
    expect(patients.locator('.cohort-scope-preview')).to_have_text('Preview: 5 matching patients')
    patients.get_by_role('button', name='Add clinical filter', exact=True).click()
    patients.locator('[data-field-id]').filter(has_text='CRP').click()
    patients.get_by_label('Operator', exact=True).select_option('gt')
    patients.get_by_label('Value', exact=True).fill('5')
    expect(patients.locator('.cohort-scope-preview')).to_have_text('Preview: 5 matching patients')
    page.locator('#dashboardMultimodalBtn').click()
    multi = page.locator('.multimodal-coverage')
    multi.locator('input[value="proteomics"]').check()
    expect(multi.locator('.coverage-save')).to_be_disabled()
    multi.locator('[data-scope-apply]').click()
    expect(multi.locator('.cohort-scope-state')).to_have_text('5 patients in scope', timeout=30000)
    multi.locator('.coverage-save').click()
    page.get_by_label('Cohort name', exact=True).fill('Crohn CRP proteomics')
    page.get_by_role('dialog', name='Save cohort', exact=True).get_by_role('button', name='Save cohort', exact=True).click()
    expect(multi.locator('.coverage-save-status')).to_contain_text('Cohort saved')
    cohorts = page.request.get('/saved-cohorts/library').json()['cohorts']
    saved = next(c for c in cohorts if c['name'] == 'Crohn CRP proteomics')
    expected = {('journey-demo', f'SYN{i:03}') for i in range(1, 6)}
    assert {(m['dataset_id'], m['patient_id']) for m in saved['members']} == expected
    page.locator('#cohortsTabBtn').click()
    page.locator('#cohortLibraryList [data-saved-cohort-action="load-analysis"]').click()
    page.locator('#analysisMethodSelect').select_option('summary')
    with page.expect_response(lambda r: r.url.endswith('/analysis') and r.request.method == 'POST') as result:
        page.locator('#analysisRunBtn').click()
    payload = result.value.json()
    assert result.value.ok, payload
    assert 'error' not in payload.get('intent', ''), payload
    assert payload.get('reply'), payload
    assert payload['intent'] == 'analysis_deterministic'
    assert payload['data']['context']['overview']['patient_count'] == 5
    assert set(payload['data']['context']['scope_ids']) == {p for _, p in expected}
    page.locator('#cohortsTabBtn').click()
    page.locator('#cohortLibraryList [data-saved-cohort-action="load-pheno"]').click()
    expect(page.locator('#phenoSavedCohortsSelection')).to_contain_text('Crohn CRP proteomics')
    with page.expect_response(lambda r: '/pheno-ranker/run' in r.url and r.request.method == 'POST', timeout=120000) as pheno_result:
        page.locator('#phenoRunBtn').click()
    pheno = pheno_result.value.json()
    assert pheno_result.value.ok, pheno
    assert pheno['returncode'] == 0, pheno.get('stderr')
    expect(page.locator('#phenoMdsPlot .scatterlayer .point').first).to_be_visible(timeout=30000)
    mds = next(f for f in pheno['files'] if f['name'] == 'mds_points.tsv')
    mds_text = page.request.get(mds['url']).text()
    assert {row['patient_id'] for row in csv.DictReader(io.StringIO(mds_text), delimiter='\t')} == {p for _, p in expected}
    origin = urlsplit(page.restart_desktop())
    base = f'{origin.scheme}://{origin.netloc}'
    page.locator('#cohortsTabBtn').click()
    expect(page.locator('#cohortLibraryList')).to_contain_text('Crohn CRP proteomics')
    assert {(m['dataset_id'], m['patient_id']) for m in
            next(c for c in page.request.get(base + '/saved-cohorts/library').json()['cohorts']
                 if c['id'] == saved['id'])['members']} == expected
    restored_mds = page.request.get(base + mds['url'])
    assert restored_mds.ok and restored_mds.text() == mds_text
    page.locator('#cohortLibraryList [data-saved-cohort-action="clinical-summary"]').click()
    page.locator('#dashboardPatientsBtn').click()
    expect(page.locator('#patientOverviewMatches .patient-open')).to_have_count(5)
    assert set(page.locator('#patientOverviewMatches .patient-open').evaluate_all(
        "rows => rows.map(row => row.getAttribute('aria-label'))")) == {f'Open patient {p}' for _, p in expected}
    assert not errors
