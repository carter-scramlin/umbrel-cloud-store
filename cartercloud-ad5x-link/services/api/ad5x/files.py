"""Bounded content classification; archives are never renamed into G-code."""
import io
import json
import re
import struct
import zipfile
from pathlib import PurePosixPath
from defusedxml import ElementTree
from .core import Fault, digest

MAX_FILE = 100 * 1024 * 1024
MAX_EXPANDED = 250 * 1024 * 1024
MAX_ENTRIES = 1024


def archive(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        entries = z.infolist()
        total = 0
        seen = set()
        for item in entries:
            path = PurePosixPath(item.filename)
            if path.is_absolute() or '..' in path.parts or '\\' in item.filename or ':' in item.filename or item.filename in seen:
                raise Fault('unsafe_archive', 'Archive contains an unsafe or duplicate path.', 400)
            seen.add(item.filename)
            if item.flag_bits & 1 or (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise Fault('unsafe_archive', 'Encrypted archives and symbolic links are unsupported.', 400)
            total += item.file_size
            if len(entries) > MAX_ENTRIES or total > MAX_EXPANDED or item.file_size > MAX_FILE or item.file_size / max(1, item.compress_size) > 200:
                raise Fault('archive_limit', 'Archive exceeds extraction limits.', 413)
        return z
    except zipfile.BadZipFile:
        raise Fault('invalid_archive', 'The archive is damaged.', 400)


def gcode_info(data):
    if b'\x00' in data:
        raise Fault('unsupported_format', 'Binary printer formats are unsupported.', 415)
    text = data.decode('utf-8', errors='replace')
    if text.count('\ufffd') > 5:
        raise Fault('unsupported_format', 'This is not text G-code.', 415)
    commands = re.findall(r'^\s*(?:N\d+\s+)?([GMT]\d+)\b', text, re.M)
    if not commands:
        raise Fault('unsupported_format', 'No G-code commands were found.', 415)
    tools = sorted(set(int(n) for n in re.findall(r'^\s*T(\d+)\b', text, re.M))) or [0]
    ref = re.search(r'^;\s*referenced_tools\s*=\s*([\d,; ]+)', text, re.M)
    if ref:
        tools = sorted(set(tools + [int(x) for x in re.findall(r'\d+', ref[1])]))
    if any(t > 15 for t in tools):
        raise Fault('unsupported_tools', 'At most sixteen logical tools are supported.', 415)
    config = {}
    for key in ['printer_model', 'printer_settings_id', 'nozzle_diameter', 'filament_type', 'filament_colour', 'filament_color', 'print_settings_id']:
        m = re.search(r'^;\s*' + key + r'\s*=\s*(.+)$', text, re.M)
        if m:
            config[key] = m[1].strip().strip('"')
    layers = len(re.findall(r'^;\s*(?:LAYER_CHANGE|CHANGE_LAYER)', text, re.M))
    temp = [float(v) for v in re.findall(r'^\s*M(?:104|109)\s+[^\n;]*?S(\d+(?:\.\d+)?)', text, re.M)]
    bed = [float(v) for v in re.findall(r'^\s*M(?:140|190)\s+[^\n;]*?S(\d+(?:\.\d+)?)', text, re.M)]
    estimate=re.search(r'^;\s*estimated printing time \(normal mode\)\s*=\s*(.+)$',text,re.M)
    used=re.search(r'^;\s*total filament used \[g\]\s*=\s*(.+)$',text,re.M)
    return {'tools': tools, 'config': config, 'layers': layers, 'estimated_time':estimate[1].strip() if estimate else None,'estimated_filament_g':used[1].strip() if used else None, 'max_nozzle_temp': max(temp, default=None), 'max_bed_temp': max(bed, default=None), 'estimated': True}


def classify(data, name):
    if not data or len(data) > MAX_FILE:
        raise Fault('file_limit', 'Choose a nonempty file smaller than 100 MiB.', 413)
    result = {'name': PurePosixPath(name.replace('\\', '/')).name[:180], 'hash': digest(data), 'bytes': len(data), 'plates': [], 'warnings': [], 'objects': []}
    if data[:4] == b'PK\x03\x04':
        with archive(data) as z:
            names = z.namelist()
            gcodes = [n for n in names if re.fullmatch(r'Metadata/plate_\d+\.gcode', n, re.I)]
            models = [n for n in names if n.lower().endswith('.model')]
            if not gcodes and not models:
                raise Fault('unsupported_format', 'Archive contains neither a 3MF model nor a sliced plate.', 415)
            result['kind'] = 'sliced_3mf' if gcodes else 'project_3mf'
            for n in sorted(gcodes):
                result['plates'].append({'id': int(re.search(r'plate_(\d+)', n, re.I)[1]), 'entry': n, **gcode_info(z.read(n))})
            for n in models:
                root = ElementTree.fromstring(z.read(n))
                for obj in root.findall('.//{*}object'):
                    result['objects'].append({'id': n + ':' + obj.get('id', ''), 'name': obj.get('name') or 'Object ' + obj.get('id', ''), 'material_id': obj.get('pid'), 'material_index': obj.get('pindex')})
            # Preserve original Orca/Bambu assignments and settings verbatim as data.
            metadata = {}
            for n in names:
                if n.lower() in ['metadata/model_settings.config', 'metadata/project_settings.config', 'metadata/slice_info.config']:
                    raw = z.read(n)
                    if len(raw) > 4 * 1024 * 1024:
                        raise Fault('metadata_limit', 'Project metadata is too large.', 413)
                    metadata[n] = raw.decode('utf-8', errors='replace')
            result['metadata'] = metadata
            if 'Metadata/model_settings.config' in metadata:
                root = ElementTree.fromstring(metadata['Metadata/model_settings.config'])
                result['objects'] = [{'id':o.get('id'), 'name':next((m.get('value') for m in o.findall('metadata') if m.get('key')=='name'), 'Object '+str(o.get('id'))), 'tool':next((int(m.get('value'))-1 for m in o.findall('metadata') if m.get('key')=='extruder' and str(m.get('value')).isdigit()),None)} for o in root.findall('./object')]
                if not gcodes:
                    plates=[]
                    for plate in root.findall('./plate'):
                        meta={m.get('key'):m.get('value') for m in plate.findall('metadata')}
                        if str(meta.get('plater_id','')).isdigit(): plates.append({'id':int(meta['plater_id']),'name':meta.get('plater_name') or 'Plate '+meta['plater_id']})
                    if plates: result['plates']=plates
                result['assignments'] = [{'object': o.get('id'), 'metadata': [dict(m.attrib) for m in o.findall('.//metadata')]} for o in root.findall('.//object')]
            if not result['plates']:
                result['plates'] = [{'id': 1, 'name': 'Plate 1 (verify in imported project)'}]
            result['warnings'].append('Imported project settings are retained. A verified AD5X profile is required before slicing or printing.')
            return result
    if len(data) >= 84 and 84 + struct.unpack('<I', data[80:84])[0] * 50 == len(data):
        result['kind'] = 'stl'
    elif data.lstrip().lower().startswith(b'solid') and b'facet normal' in data[:4096].lower() and b'endsolid' in data[-2048:].lower():
        result['kind'] = 'stl'
    else:
        result['kind'] = 'gcode'
        result['plates'] = [{'id': 1, **gcode_info(data)}]
    if result['kind'] == 'stl':
        result['plates'] = [{'id': 1}]
        result['objects'] = [{'id': 'model', 'name': result['name'], 'tool': 0}]
    return result


def selected_gcode(project, data, plate):
    if project['kind'] == 'gcode':
        return data
    if project['kind'] == 'sliced_3mf':
        entry = next((p['entry'] for p in project['plates'] if p['id'] == plate), None)
        if not entry:
            raise Fault('invalid_plate', 'Select an available sliced plate.', 422)
        with archive(data) as z:
            return z.read(entry)
    raise Fault('slice_required', 'This model needs slicing first.')


def preview(data, maximum=120000):
    """Extrusion moves grouped by layer and logical tool; estimates are not measured."""
    layers, segments = [[]], 0
    x = y = z = e = 0.0
    absolute_xyz = absolute_e = True
    tool = 0
    seen_layer=False
    for line in data.decode('utf-8', errors='replace').splitlines():
        if line.startswith((';LAYER_CHANGE', '; CHANGE_LAYER')):
            if not seen_layer: layers=[[]]
            else: layers.append([])
            seen_layer=True
        code = line.split(';')[0].strip()
        if code in ['G90', 'G91']: absolute_xyz = code == 'G90'
        if code in ['M82', 'M83']: absolute_e = code == 'M82'
        if re.fullmatch(r'T\d+', code): tool = int(code[1:])
        if not re.match(r'G(?:0|1|92)\s', code): continue
        values = {k: float(v) for k,v in re.findall(r'([XYZE])(-?(?:\d+(?:\.\d*)?|\.\d+))', code)}
        if code.startswith('G92'):
            e = values.get('E',e); continue
        nx = values.get('X', x) if absolute_xyz else x + values.get('X', 0)
        ny = values.get('Y', y) if absolute_xyz else y + values.get('Y', 0)
        nz = values.get('Z', z) if absolute_xyz else z + values.get('Z', 0)
        ne = values.get('E', e) if absolute_e else e + values.get('E', 0)
        if ne > e and (nx != x or ny != y):
            if segments >= maximum: return {'layers': layers, 'truncated': True, 'arcs_supported': False}
            layers[-1].append([round(x,3),round(y,3),round(nx,3),round(ny,3),tool,round(nz,3)])
            segments += 1
        x,y,z,e = nx,ny,nz,ne
    return {'layers': layers, 'truncated': False, 'arcs_supported': False}


def assign_objects(data, mapping):
    """Write an immutable derived 3MF using explicit Orca object IDs. Preserve all other entries."""
    with archive(data) as source:
        path='Metadata/model_settings.config'
        if path not in source.namelist():
            raise Fault('object_assignment_unsupported','This 3MF lacks Orca object metadata. Assign materials in Orca and export again.',422)
        root=ElementTree.fromstring(source.read(path))
        objects={o.get('id'):o for o in root.findall('./object')}
        if any(k not in objects for k in mapping):
            raise Fault('invalid_object','An object ID is absent from the project.',422)
        for ident,tool in mapping.items():
            obj=objects[ident]
            meta=next((m for m in obj.findall('metadata') if m.get('key')=='extruder'),None)
            if meta is None:meta=ElementTree.SubElement(obj,'metadata',{'key':'extruder'})
            meta.set('value',str(tool+1))
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as target:
            for entry in source.infolist():
                target.writestr(entry,ElementTree.tostring(root,encoding='utf-8',xml_declaration=True) if entry.filename==path else source.read(entry.filename))
        return output.getvalue()
