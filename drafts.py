"""Create reviewable configuration-only copies; never write to a source car."""
import difflib
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from physics import Ini, decode, read_bytes, integer


def patch_ini(text, changes):
    """Preserve unrelated lines, comments, encoding (caller), and newline convention."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    for section, key, value in changes:
        ini = Ini(''.join(lines))
        section_headers = [i for i, line in enumerate(lines) if re.fullmatch(r'\s*\[' + re.escape(section) + r'\]\s*(?:;.*)?(?:\r?\n)?', line, re.I)]
        entries = ini.sections.get(section, {}).get(key, [])
        if len(section_headers) > 1 or len(entries) > 1:
            raise ValueError(f"[{section}] {key} が重複しているため自動編集できません")
        if entries:
            index = entries[0]['line'] - 1
            old = lines[index].rstrip('\r\n')
            comment = (' ;' + old.split(';', 1)[1]) if ';' in old else ''
            indent = re.match(r'\s*', old).group()
            lines[index] = f'{indent}{key}={value}{comment}{newline}'
        elif section_headers:
            index = section_headers[0] + 1
            lines.insert(index, f'{key}={value}{newline}')
            if not lines[index - 1].endswith(('\r', '\n')):
                lines[index - 1] += newline
        else:
            if lines and not lines[-1].endswith(('\r', '\n')):
                lines[-1] += newline
            lines.extend([newline, f'[{section}]{newline}', f'{key}={value}{newline}'])
    return ''.join(lines)


def create_preview(car, report, options, expected):
    hashes = {item['file']: item['sha256'] for item in report['files']}
    if not isinstance(expected, dict) or expected != hashes:
        raise ValueError("読込後に元データが変わりました。車両を再読込してからやり直してください")
    root = Path(car['path']).resolve()
    buffers, texts, encodings = {}, {}, {}
    for relative, expected_hash in hashes.items():
        data = read_bytes(root / relative, root)
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise ValueError("元データが変更されました。再読込してください")
        buffers[relative] = data
        if sum(map(len, buffers.values())) > 32 * 1024 * 1024:
            raise ValueError("設定作業コピーの上限32 MiBを超えています")
        if relative in ('data/car.ini', 'data/tyres.ini'):
            texts[relative], encodings[relative] = decode(data)
    if not all(name in texts for name in ('data/car.ini', 'data/tyres.ini')):
        raise ValueError("読めるcar.iniとtyres.iniが必要です。ACDのみの車両には対応していません")
    cini = Ini(texts['data/car.ini'])
    version = cini.get('HEADER', 'VERSION')
    match = re.fullmatch(r'(?:extended-|extendedV2-)?([12])', version or '', re.I)
    if not match:
        raise ValueError("car.iniのVERSIONを安全に解釈できないため自動編集しません")
    required_raw = options.get('required_id', '')
    required = integer(str(required_raw)) if required_raw not in ('', None) else None
    existing_required = integer(cini.get('_EXTENSION', 'REQUIRED_VERSION'))
    if required_raw not in ('', None) and (required is None or required < 1):
        raise ValueError("必要CSP IDは正の整数にしてください")
    if existing_required is not None and required is not None and required < existing_required:
        raise ValueError("既存の必要CSP IDより低くすることはできません")
    changes = [('HEADER', 'VERSION', version if version.lower().startswith('extended') else 'extended-' + match[1])]
    if required is not None:
        changes = [('HEADER', 'VERSION', 'extendedV2-' + match[1]), ('_EXTENSION', 'REQUIRED_VERSION', str(required))]
    tyre_changes = []
    if options.get('rays') is True:
        for key, default, high in [('LATERAL_RAYS', 0, 4), ('LONGITUDINAL_RAYS', 4, 8), ('MAX_RAY_ANGLE', 60, 90)]:
            value = options.get(key, default)
            if type(value) is not int or not 0 <= value <= high or key == 'MAX_RAY_ANGLE' and value < 1:
                raise ValueError(f'{key} の指定範囲が不正です')
            tyre_changes.append(('_EXTENSION', key, str(value)))
    if options.get('smoothing') is True:
        tyre_changes.append(('_EXTENSION', 'SMOOTH_LOAD_SENS', '1'))
    patches = []
    for relative, edits in [('data/car.ini', changes), ('data/tyres.ini', tyre_changes)]:
        before = texts[relative]
        after = patch_ini(before, edits)
        if before != after:
            patches.append({'file': relative, 'diff': ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='元/' + relative, tofile='作業コピー/' + relative))})
            buffers[relative] = after.encode(encodings[relative])
    if not patches:
        raise ValueError("指定した設定はすでに存在するため、変更はありません")
    return {'patches': patches, 'buffers': buffers, 'source_hashes': hashes, 'car': car,
            'warnings': ['設定ファイルだけの作業コピーです。3Dモデル・音・全依存ファイルを持つ走行可能な車両複製ではありません。',
                         '拡張指定の追加だけでは、タイヤ特性が改善したことや対象CSPでの動作を保証しません。',
                         'include・上書き優先順位・スクリプト制御の干渉は未検証です。']}


def save_copy(preview, projects_root):
    projects_root = Path(projects_root)
    if projects_root.is_symlink() or projects_root.exists() and projects_root.resolve() != projects_root.absolute():
        raise ValueError("作業フォルダーにリンクは使えません")
    if projects_root.resolve().is_relative_to(Path(preview['car']['path']).resolve()):
        raise ValueError("元車両の内部には作業コピーを保存しません")
    # Check source again at commit time. Preview does not grant permission to overwrite a changed source.
    for relative, expected in preview['source_hashes'].items():
        data = read_bytes(Path(preview['car']['path']) / relative, Path(preview['car']['path']))
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("プレビュー後に元データが変わりました。再読込してください")
    projects_root.mkdir(exist_ok=True)
    destination = projects_root / ('config_' + uuid4().hex[:12])
    destination.mkdir()
    for relative, data in preview['buffers'].items():
        target = destination / relative
        if not target.resolve().is_relative_to(destination.resolve()):
            raise ValueError("作業コピー外のパスです")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(data)
    manifest = {'kind': 'configuration_draft_only', 'created_at': datetime.now(timezone.utc).isoformat(),
                'source': preview['car']['path'], 'source_hashes': preview['source_hashes'],
                'patches': preview['patches'], 'warnings': preview['warnings'],
                'output_hashes': {key: hashlib.sha256(value).hexdigest() for key, value in preview['buffers'].items()}}
    (destination / 'project.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'path': str(destination), 'files': len(preview['buffers']), 'warnings': preview['warnings']}
