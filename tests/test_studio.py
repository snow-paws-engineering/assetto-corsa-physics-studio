import hashlib
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from physics import Ini, catalog, inspect_car, lut_points, read_bytes, MAX_FILE
from app import StudioServer, BASE


def digest_tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}


class PhysicsTests(unittest.TestCase):
    def test_duplicate_key_is_unknown_with_line_evidence(self):
        ini = Ini('[HEADER]\nVERSION=1 ; comment\nVERSION=extended-2\n')
        self.assertIsNone(ini.get('HEADER', 'VERSION'))
        self.assertEqual(ini.sections['HEADER']['VERSION'][1]['line'], 3)
        self.assertTrue(ini.issues)

    def test_lut_preserves_order_rejects_nonfinite(self):
        points, issues = lut_points('2|.9\n1|1\n1|.8\nNaN|1\n3|inf\n4|.7 ; x\n')
        self.assertEqual(points, [[2., .9], [1., 1.], [1., .8], [4., .7]])
        self.assertEqual(len(issues), 3)

    def test_boundary_prevents_external_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'car'; root.mkdir()
            outside = Path(folder) / 'private.lut'; outside.write_text('1|2')
            with self.assertRaises(ValueError):
                read_bytes(root / '..' / 'private.lut', root)

    def test_oversize_file_is_not_read(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'large.ini'
            with p.open('wb') as f:
                f.seek(MAX_FILE); f.write(b'x')
            with self.assertRaises(ValueError):
                read_bytes(p, Path(folder))

    def test_demo_read_only_and_version_conditions(self):
        root = BASE / 'demo'
        before = digest_tree(root)
        _, cars = catalog(str(root))
        r = inspect_car(cars[0], 2000)
        self.assertEqual(r['declaration'], '明示あり')
        self.assertEqual(r['environment'], '必要ID未満')
        self.assertEqual(r['runtime'], '未実施')
        self.assertEqual(len(r['compounds']), 2)
        self.assertEqual(len(r['curves']), 5)
        self.assertTrue(all(len(f['sha256']) == 64 for f in r['files']))
        self.assertEqual(before, digest_tree(root))

    def test_packed_car_is_not_reported_as_supported(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder); (p / 'data.acd').write_bytes(b'not executed')
            _, cars = catalog(folder)
            r = inspect_car(cars[0])
            self.assertEqual(r['declaration'], '不明')
            self.assertFalse(r['compounds'])
            self.assertIn('ACD-001', [d['code'] for d in r['diagnostics']])

    def test_missing_unsafe_lut_and_sparse_compounds(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder); (p / 'data').mkdir()
            (p / 'data/car.ini').write_text('[HEADER]\nVERSION=extendedV2-2\n')
            (p / 'data/tyres.ini').write_text('[FRONT_2]\nWEAR_CURVE=../../private.lut\n[THERMAL_FRONT_2]\nPERFORMANCE_CURVE=missing.lut\n')
            _, cars = catalog(folder)
            r = inspect_car(cars[0])
            codes = [d['code'] for d in r['diagnostics']]
            self.assertEqual(r['declaration'], '明示あり')
            self.assertEqual([c['id'] for c in r['compounds']], [2])
            self.assertIn('REF-001', codes)
            self.assertIn('TYRE-001', codes)
            self.assertIn('TYRE-003', codes)

    def test_ambiguous_version_is_not_used(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder); (p / 'data').mkdir()
            (p / 'data/car.ini').write_text('[HEADER]\nVERSION=extended-2\nVERSION=2\n')
            _, cars = catalog(folder)
            self.assertEqual(inspect_car(cars[0])['declaration'], '不明')

    def test_suspension_kinematics_dwb_and_strut(self):
        from suspension import SuspensionGeometry, analyze_car_suspension
        # DWB test
        dwb_data = {
            'TYPE': 'DWB', 'TRACK': '1.54', 'BASEY': '-0.135',
            'WBCAR_BOTTOM_FRONT': '0.34, -0.09, 0.22',
            'WBCAR_BOTTOM_REAR': '0.34, -0.09, -0.16',
            'WBTYRE_BOTTOM': '0.72, -0.13, 0.02',
            'WBCAR_TOP_FRONT': '0.44, 0.16, 0.18',
            'WBCAR_TOP_REAR': '0.44, 0.16, -0.14',
            'WBTYRE_TOP': '0.66, 0.18, 0.01',
            'WBCAR_STEER': '0.38, -0.04, -0.18',
            'WBTYRE_STEER': '0.70, -0.05, -0.15',
            'STATIC_CAMBER': '-2.4', 'TOE_OUT': '0.08'
        }
        geo_dwb = SuspensionGeometry('FRONT', dwb_data)
        res_dwb = geo_dwb.analyze_stroke_range(-40.0, 40.0, steps=21)
        self.assertTrue(res_dwb['valid'])
        self.assertEqual(res_dwb['static']['camber_deg'], -2.4)
        self.assertEqual(res_dwb['static']['toe_deg'], 0.08)
        self.assertEqual(len(res_dwb['curves']['camber']), 21)

        # STRUT test
        strut_data = {
            'TYPE': 'STRUT', 'TRACK': '1.50', 'BASEY': '-0.12',
            'WBCAR_BOTTOM_FRONT': '0.35, -0.10, 0.20',
            'WBCAR_BOTTOM_REAR': '0.35, -0.10, -0.15',
            'WBTYRE_BOTTOM': '0.70, -0.12, 0.02',
            'STRUT_CAR': '0.55, 0.45, 0.0',
            'STATIC_CAMBER': '-1.5', 'TOE_OUT': '0.05'
        }
        geo_strut = SuspensionGeometry('FRONT', strut_data)
        res_strut = geo_strut.analyze_stroke_range(-30.0, 30.0, steps=15)
        self.assertTrue(res_strut['valid'])
        self.assertEqual(res_strut['static']['camber_deg'], -1.5)
        self.assertEqual(len(res_strut['curves']['camber']), 15)

    def test_suspension_fast_threshold_aliases_and_outputs(self):
        from suspension import SuspensionGeometry
        geo = SuspensionGeometry('FRONT', {
            'TYPE': 'DWB',
            'TRACK': '1.54',
            'WBCAR_BOTTOM_FRONT': '0.34, -0.09, 0.22',
            'WBCAR_BOTTOM_REAR': '0.34, -0.09, -0.16',
            'WBTYRE_BOTTOM': '0.72, -0.13, 0.02',
            'WBCAR_TOP_FRONT': '0.44, 0.16, 0.18',
            'WBCAR_TOP_REAR': '0.44, 0.16, -0.14',
            'WBTYRE_TOP': '0.66, 0.18, 0.01',
            'DAMP_BUMP': '4000',
            'DAMP_FAST_BUMP': '2200',
            'DAMP_FAST_BUMPTHRESHOLD': '0.080',
            'DAMP_REBOUND': '6500',
            'DAMP_FAST_REBOUND': '3900',
            'DAMP_FAST_REBOUNDTHRESHOLD': '0.100',
        })
        self.assertEqual(geo.damp_fast_bump_thresh, 0.080)
        self.assertEqual(geo.damp_fast_rebound_thresh, 0.100)

        res = geo.analyze_stroke_range(-10.0, 10.0, steps=5)
        self.assertTrue(res['valid'])
        self.assertEqual(res['damp_fast_bump'], 2200)
        self.assertEqual(res['damp_fast_rebound'], 3900)

    def test_suspension_rebound_stop_adds_restoring_force(self):
        from suspension import SuspensionGeometry
        geo = SuspensionGeometry('FRONT', {
            'SPRING_RATE': '1000',
            'BUMP_STOP_RATE': '10000',
            'BUMPSTOP_UP': '0.04',
            'BUMPSTOP_DN': '0.04',
        })
        curves = geo._calc_spring_curve(-50.0, 50.0, steps=101)
        rebound = next(point[1] for point in curves['rebound_stop'] if point[0] == -50.0)
        main = next(point[1] for point in curves['main'] if point[0] == -50.0)
        total = next(point[1] for point in curves['total'] if point[0] == -50.0)
        self.assertEqual(rebound, 100.0)
        self.assertEqual(main, -50.0)
        self.assertEqual(total, 50.0)
        self.assertEqual(len(curves['bump_stop']), 101)

    def test_standard_suspension_threshold_names_take_priority(self):
        from suspension import SuspensionGeometry
        geo = SuspensionGeometry('FRONT', {
            'DAMP_FAST_BUMP_THRESHOLD': '0.12',
            'DAMP_FAST_BUMPTHRESHOLD': '0.08',
            'DAMP_FAST_REBOUND_THRESHOLD': '0.14',
            'DAMP_FAST_REBOUNDTHRESHOLD': '0.10',
        })
        self.assertEqual(geo.damp_fast_bump_thresh, 0.12)
        self.assertEqual(geo.damp_fast_rebound_thresh, 0.14)

    def test_powertrain_analysis(self):
        from powertrain import analyze_powertrain
        root, cars = catalog(str(BASE / 'demo'))
        report = inspect_car(cars[0])
        res = analyze_powertrain(report)
        self.assertTrue(res['available'])
        self.assertGreater(res['peak_torque']['value'], 0)
        self.assertGreater(res['peak_power']['ps'], 0)
        self.assertTrue(res['has_turbo'])
        self.assertEqual(res['gears']['count'], 6)

    def test_powertrain_sums_twin_turbo_boost(self):
        from powertrain import analyze_powertrain
        report = {
            'sources': [
                {
                    'file': 'engine.ini',
                    'sections': {
                        'ENGINE_DATA': {'LIMITER': [{'value': '7000'}]},
                        'TURBO_0': {
                            'MAX_BOOST': [{'value': '0.9'}],
                            'WASTEGATE': [{'value': '0.525'}],
                            'REFERENCE_RPM': [{'value': '2500'}],
                            'GAMMA': [{'value': '2.0'}],
                        },
                        'TURBO_1': {
                            'MAX_BOOST': [{'value': '0.9'}],
                            'WASTEGATE': [{'value': '0.525'}],
                            'REFERENCE_RPM': [{'value': '2500'}],
                            'GAMMA': [{'value': '2.0'}],
                        },
                    },
                },
                {
                    'file': 'drivetrain.ini',
                    'sections': {
                        'GEARS': {'COUNT': [{'value': '6'}], 'FINAL': [{'value': '3.5'}]},
                        'TRACTION': {'TYPE': [{'value': 'RWD'}]},
                    },
                },
                {'file': 'tyres.ini', 'sections': {}},
                {
                    'file': 'ctrl_awd2.ini',
                    'sections': {
                        'CONTROLLER_0': {
                            'INPUT': [{'value': 'GEAR'}],
                            'GEAR_LUT': [{'value': '|0=0|1=0.2|2=0.5|'}],
                            'COMBINE': [{'value': 'ADD'}],
                        },
                        'CONTROLLER_1': {
                            'INPUT': [{'value': 'SPEED_KMH'}],
                            'RATIO_LUT': [{'value': 'rear_ratio_vs_lock.lut'}],
                        },
                    },
                },
            ],
            'curves': [
                {'name': 'power.lut', 'key': 'POWER_CURVE', 'points': [[1000, 100], [2500, 200], [5000, 300]]},
            ],
        }
        res = analyze_powertrain(report)
        self.assertEqual(len(res['turbos']), 2)
        boost_at_2500 = next(p[1] for p in res['curves']['turbo_boost'] if p[0] == 2500)
        self.assertEqual(boost_at_2500, 1.05)
        self.assertIn('TURBO_0', res['curves']['turbo_individual_boost'])
        self.assertIn('TURBO_1', res['curves']['turbo_individual_boost'])
        self.assertTrue(res['awd']['available'])
        self.assertEqual(len(res['awd']['controllers']), 2)
        self.assertEqual(res['awd']['controllers'][0]['combination'], 'ADD')
        self.assertEqual(res['awd']['controllers'][0]['inline_luts'][0]['points'][1], [1.0, 0.2])

    def test_vehicle_cloner_and_editor(self):
        from cloner import clone_vehicle
        from editor import get_editable_parameters, preview_parameter_changes, commit_parameter_changes
        with tempfile.TemporaryDirectory() as temp_dir:
            # Clone demo car to temp_dir
            root, cars = catalog(str(BASE / 'demo'))
            demo_car = cars[0]
            clone_res = clone_vehicle(demo_car, 'test_clone_01', 'Test Cloned Car', temp_dir)
            self.assertTrue(clone_res['success'])
            cloned_path = Path(clone_res['cloned_path'])
            self.assertTrue((cloned_path / 'data/car.ini').is_file())
            self.assertTrue((cloned_path / 'ui/ui_car.json').is_file())

            # Verify inspect on cloned car
            _, cloned_cars = catalog(temp_dir)
            report = inspect_car(cloned_cars[0])
            params = get_editable_parameters(report)
            self.assertIn('total_mass', params)

            # Preview parameter changes
            changes = {'total_mass': 1350, 'front_spring_rate': 75000}
            prev = preview_parameter_changes(cloned_cars[0], report, changes)
            self.assertEqual(len(prev['patches']), 2)

            # Commit changes
            commit_res = commit_parameter_changes(prev)
            self.assertTrue(commit_res['success'])

            # Verify changes are committed
            report_updated = inspect_car(cloned_cars[0])
            params_updated = get_editable_parameters(report_updated)
            self.assertEqual(params_updated['total_mass']['current_value'], '1350')

    def test_editor_includes_and_previews_unlisted_ini_keys(self):
        from editor import get_editable_parameters, preview_parameter_changes
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'data').mkdir()
            (root / 'data/custom.ini').write_text('[CUSTOM]\nMODE=old\n')
            report = {
                'files': [{'file': 'data/custom.ini'}],
                'sources': [{
                    'file': 'custom.ini',
                    'sections': {'CUSTOM': {'MODE': [{'value': 'old', 'line': 2}]}},
                }],
            }
            params = get_editable_parameters(report)
            param_id = next(key for key, value in params.items() if value['key'] == 'MODE')
            self.assertEqual(params[param_id]['current_value'], 'old')
            preview = preview_parameter_changes({'path': temp_dir}, report, {param_id: 'new'})
            self.assertIn('MODE=new', preview['patches'][0]['diff'])
            with self.assertRaises(ValueError):
                preview_parameter_changes({'path': temp_dir}, report, {param_id: 'invalid\nINJECTED=1'})


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = StudioServer(('127.0.0.1', 0))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def request(self, method, route, body=None, token=True, headers=None):
        h = {'Content-Type': 'application/json'}
        if token: h['X-Studio-Token'] = self.server.token
        h.update(headers or {})
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        conn.request(method, route, json.dumps(body) if body is not None else None, h)
        response = conn.getresponse(); data = response.read(); status = response.status
        response_headers = dict(response.getheaders()); conn.close()
        return status, data, response_headers

    def test_api_rejects_missing_token_and_external_origin(self):
        self.assertEqual(self.request('POST', '/api/demo', {}, token=False)[0], 403)
        self.assertEqual(self.request('POST', '/api/demo', {}, headers={'Origin': 'https://example.com'})[0], 403)
        self.assertEqual(self.request('GET', '/api/session', headers={'Host': 'example.com'})[0], 403)

    def test_only_allowlisted_static_files_are_served(self):
        self.assertEqual(self.request('GET', '/app.py')[0], 404)
        self.assertEqual(self.request('GET', '/../physics.py')[0], 404)
        status, data, headers = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn(b'<!doctype html>', data)
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])

    def test_demo_api_and_input_validation(self):
        status, data, _ = self.request('POST', '/api/demo', {})
        self.assertEqual(status, 200)
        car = json.loads(data)['cars'][0]
        status, data, _ = self.request('POST', '/api/inspect', {'id': car['id'], 'csp_id': '2142'})
        r = json.loads(data)
        self.assertEqual(status, 200)
        self.assertEqual(r['environment'], '必要ID以上（機能別未確認）')
        # Test suspension-kinematics endpoint
        status, data, _ = self.request('POST', '/api/suspension-kinematics', {'id': car['id']})
        self.assertEqual(status, 200)
        sus = json.loads(data)
        self.assertTrue(sus['available'])
        self.assertTrue(sus['axles']['FRONT']['valid'])
        # Test powertrain endpoint
        status, data, _ = self.request('POST', '/api/powertrain', {'id': car['id']})
        self.assertEqual(status, 200)
        pwr = json.loads(data)
        self.assertTrue(pwr['available'])
        # Test editable-parameters endpoint
        status, data, _ = self.request('POST', '/api/editable-parameters', {'id': car['id']})
        self.assertEqual(status, 200)
        params = json.loads(data)
        self.assertIn('total_mass', params)
        self.assertEqual(self.request('POST', '/api/inspect', {'id': '../private'})[0], 404)
        self.assertEqual(self.request('POST', '/api/inspect', {'id': car['id'], 'csp_id': 'NaN'})[0], 400)
        self.assertEqual(self.request('POST', '/api/open', {'path': ''})[0], 400)

    def test_parameter_edit_preview_and_commit_are_server_side(self):
        from cloner import clone_vehicle
        with tempfile.TemporaryDirectory() as temp_dir:
            _, demo_cars = catalog(str(BASE / 'demo'))
            clone = clone_vehicle(demo_cars[0], 'editor_http_test', 'Editor HTTP Test', temp_dir)
            self.assertTrue(clone['success'])
            status, data, _ = self.request('POST', '/api/open', {'path': temp_dir})
            self.assertEqual(status, 200)
            car_id = json.loads(data)['cars'][0]['id']

            status, data, _ = self.request('POST', '/api/editable-parameters', {'id': car_id})
            self.assertEqual(status, 200)
            current = json.loads(data)['total_mass']['current_value']
            changed = str(int(float(current)) + 1)

            status, data, _ = self.request(
                'POST', '/api/preview-parameters',
                {'id': car_id, 'parameters': {'total_mass': changed}},
            )
            self.assertEqual(status, 200)
            preview = json.loads(data)
            self.assertIn('preview_id', preview)
            self.assertNotIn('buffers', preview)
            self.assertIn('TOTALMASS', preview['patches'][0]['diff'])

            status, data, _ = self.request(
                'POST', '/api/commit-parameters',
                {'id': car_id, 'preview_id': preview['preview_id']},
            )
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(data)['success'])
            self.assertEqual(
                self.request('POST', '/api/commit-parameters',
                             {'id': car_id, 'preview_id': preview['preview_id']})[0],
                400,
            )


if __name__ == '__main__':
    unittest.main()
