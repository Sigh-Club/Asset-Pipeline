"""Merge missing animation clips from one unit GLB into another (same skeleton).

Used to carry the live unit's traversal/run-transition clips (`climb`, `drop`,
`run_start`, `run_stop`) onto a freshly built candidate that has the same 53-joint
skeleton but only authors the combat set. Channel targets are remapped by joint
name; sampler accessor data is copied into the target binary buffer.

Usage:
    python3 tools/merge_unit_clips.py BASE.glb SOURCE.glb OUT.glb CLIP [CLIP ...]
"""
import json
import struct
import sys
from pathlib import Path

ALIGN = 4


def read_glb(path):
    data = Path(path).read_bytes()
    magic, version, _length = struct.unpack_from('<4sII', data, 0)
    assert magic == b'glTF' and version == 2
    offset = 12
    doc, binary = None, b''
    while offset < len(data):
        size, kind = struct.unpack_from('<II', data, offset)
        chunk = data[offset + 8: offset + 8 + size]
        if kind == 0x4E4F534A:
            doc = json.loads(chunk)
        elif kind == 0x004E4942:
            binary = chunk
        offset += 8 + size + ((4 - size % 4) % 4)
    return doc, binary


def write_glb(path, doc, binary):
    doc['buffers'][0]['byteLength'] = len(binary)
    js = json.dumps(doc, separators=(',', ':')).encode('utf-8')
    js += b' ' * ((4 - len(js) % 4) % 4)
    binary += b'\x00' * ((4 - len(binary) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binary)
    with open(path, 'wb') as out:
        out.write(struct.pack('<4sII', b'glTF', 2, total))
        out.write(struct.pack('<II', len(js), 0x4E4F534A))
        out.write(js)
        out.write(struct.pack('<II', len(binary), 0x004E4942))
        out.write(binary)


def main():
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    base_path, source_path, out_path, names = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    doc, binary = read_glb(base_path)
    src, src_bin = read_glb(source_path)
    base_nodes = [n.get('name') for n in doc['nodes']]
    src_nodes = [n.get('name') for n in src['nodes']]
    have = {a['name'] for a in doc.get('animations', [])}
    binary = bytearray(binary)

    def copy_accessor(index):
        acc = dict(src['accessors'][index])
        view = src['bufferViews'][acc['bufferView']]
        start = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
        blen = view['byteLength']
        pad = (ALIGN - len(binary) % ALIGN) % ALIGN
        binary.extend(b'\x00' * pad)
        offset = len(binary)
        binary.extend(src_bin[start:start + blen])
        doc['bufferViews'].append({'buffer': 0, 'byteOffset': offset, 'byteLength': blen})
        acc['bufferView'] = len(doc['bufferViews']) - 1
        acc['byteOffset'] = 0
        doc['accessors'].append(acc)
        return len(doc['accessors']) - 1

    added = []
    for anim in src.get('animations', []):
        if anim['name'] not in names or anim['name'] in have:
            continue
        samplers = []
        for sampler in anim['samplers']:
            samplers.append({'input': copy_accessor(sampler['input']),
                             'output': copy_accessor(sampler['output']),
                             **({'interpolation': sampler['interpolation']} if 'interpolation' in sampler else {})})
        channels = []
        for channel in anim['channels']:
            node = src_nodes[channel['target']['node']]
            if node not in base_nodes:
                raise SystemExit(f"clip {anim['name']}: joint {node} missing in base")
            channels.append({'sampler': channel['sampler'],
                             'target': {'node': base_nodes.index(node), 'path': channel['target']['path']}})
        doc.setdefault('animations', []).append({'name': anim['name'], 'channels': channels, 'samplers': samplers})
        added.append(anim['name'])
    write_glb(out_path, doc, bytes(binary))
    print(f"merged {added} -> {out_path} ({len(doc['animations'])} clips)")


if __name__ == '__main__':
    main()
