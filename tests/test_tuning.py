import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from physics import catalog, inspect_car
from editor import preview_parameter_changes, commit_parameter_changes, get_editable_luts
import editor


class TuningTests(unittest.TestCase):
    def setup_car(self, root):
        (root / 'data').mkdir()
        (root / 'data/car.ini').write_bytes(b'[BASIC]\r\nTOTALMASS=1200 ; keep\r\n')
        (root / 'data/engine.ini').write_text('[HEADER]\nPOWER_CURVE=power.lut\n')
        (root / 'data/power.lut').write_text('1000|150 ; comment\n7000|200\n')
        _, cars = catalog(str(root))
        return cars[0], inspect_car(cars[0])

    def test_ini_lut_apply_backup_and_readback(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);car,report=self.setup_car(root)
            previous=(root/'data/car.ini').read_bytes()
            p=preview_parameter_changes(car,report,{'total_mass':1300},{'data/power.lut':'1000|165 ; comment\n7000|220\n'})
            self.assertEqual(previous,(root/'data/car.ini').read_bytes())
            result=commit_parameter_changes(p)
            backup=Path(result['backup_path'])
            self.assertEqual(previous,(backup/'data/car.ini').read_bytes())
            self.assertIn(b'TOTALMASS=1300 ; keep\r\n',(root/'data/car.ini').read_bytes())
            self.assertEqual((root/'data/power.lut').read_text(),'1000|165 ; comment\n7000|220\n')
            self.assertEqual(json.loads((backup/'manifest.json').read_text(encoding='utf-8'))['status'],'applied')

    def test_failure_rolls_back_prior_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);car,report=self.setup_car(root)
            p=preview_parameter_changes(car,report,{'total_mass':1300},{'data/power.lut':'1000|165\n7000|220\n'})
            before={name:(root/name).read_bytes() for name in p['buffers']}
            original_replace=editor.os.replace
            counter=0
            def replace(a,b):
                nonlocal counter
                counter+=1
                if counter==2:raise OSError('simulated save failure')
                return original_replace(a,b)
            with patch('editor.os.replace',side_effect=replace):
                with self.assertRaises(ValueError):commit_parameter_changes(p)
            self.assertEqual(before,{name:(root/name).read_bytes() for name in p['buffers']})

    def test_external_change_and_invalid_luts_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);car,report=self.setup_car(root)
            for text in ['1|nan\n2|2','2|1\n1|2','1|1\n1|2']:
                with self.assertRaises(ValueError):preview_parameter_changes(car,report,{}, {'data/power.lut':text})
            with self.assertRaises(ValueError):preview_parameter_changes(car,report,{}, {'../outside.lut':'1|1\n2|2'})
            p=preview_parameter_changes(car,report,{'total_mass':1300})
            (root/'data/car.ini').write_text('[BASIC]\nTOTALMASS=1400\n')
            with self.assertRaises(ValueError):commit_parameter_changes(p)
            self.assertIn('1400',(root/'data/car.ini').read_text())


if __name__=='__main__':unittest.main()
