import struct, zlib, sys, py_compile, base64, importlib.util, os
sys.stdout.reconfigure(encoding='utf-8')
ORIG = r'D:/Users/Lenovo/Downloads/qq down/WeLearn.Helper.exe'
NEWPY_SRC = r'D:/dsh/welearn-helper/new_main.py'
NEWPY = r'D:/dsh/welearn-helper/new_main_build.py'
OUT = r'D:/dsh/welearn-helper/WeLearnHelper_new.exe'
ICON_DIR = r'D:/dsh/welearn-helper/icons'
SIZES = [16, 24, 32, 48, 64, 128, 256]

icon_pngs = []
for s in SIZES:
    p = os.path.join(ICON_DIR, f'icon_{s}.png')
    icon_pngs.append((s, open(p, 'rb').read()))

src = open(NEWPY_SRC, 'r', encoding='utf-8').read()
b64 = base64.b64encode(open(os.path.join(ICON_DIR, 'icon_128.png'), 'rb').read()).decode()
old = "APP_ICON_B64 = ''"
assert old in src
src = src.replace(old, "APP_ICON_B64 = '" + b64 + "'")
open(NEWPY, 'w', encoding='utf-8').write(src)

buf = bytearray(open(ORIG, 'rb').read())
pe = struct.unpack_from('<I', buf, 0x3c)[0]
opt = struct.unpack_from('<H', buf, pe + 20)[0]
nsec = struct.unpack_from('<H', buf, pe + 6)[0]
sec_off = pe + 24 + opt
rsrc = None
for i in range(nsec):
    s = sec_off + i * 40
    name = bytes(buf[s:s + 8]).rstrip(b'\0').decode(errors='replace')
    vs, va, rs, rw = struct.unpack_from('<IIII', buf, s + 8)
    if name == '.rsrc':
        rsrc = (s, vs, va, rs, rw)
print('rsrc', rsrc and tuple(hex(x) if isinstance(x, int) else x for x in rsrc))
assert rsrc
_, rsrc_vs, rsrc_va, rsrc_rs, rsrc_rw = rsrc

manifest = bytes(buf[0x51f0c:0x51f0c + 1293])

def build_rsrc(icon_pngs, manifest):
    out = bytearray()
    pos = 0

    def alloc_dir(count):
        nonlocal pos
        o = pos
        pos += 16 + 8 * count
        return o

    root_off = alloc_dir(3)
    t3_off = alloc_dir(len(icon_pngs))
    t14_off = alloc_dir(1)
    t24_off = alloc_dir(1)
    name_icon_dirs = [alloc_dir(1) for _ in icon_pngs]
    name_group_dir = alloc_dir(1)
    name_manifest_dir = alloc_dir(1)
    de_icons = []
    for _ in icon_pngs:
        de_icons.append(pos)
        pos += 16
    de_group = pos; pos += 16
    de_manifest = pos; pos += 16
    blob = {}
    cur = pos
    for i, (s, png) in enumerate(icon_pngs, start=1):
        blob[('icon', i)] = (cur, png)
        cur += len(png)
    g = struct.pack('<HHH', 0, 1, len(icon_pngs))
    for i, (s, png) in enumerate(icon_pngs, start=1):
        wb = 0 if s >= 256 else s
        g += struct.pack('<BBBBHHIH', wb, wb, 0, 0, 1, 32, len(png), i)
    blob[('group', 1)] = (cur, g)
    cur += len(g)
    blob[('manifest', 1)] = (cur, manifest)
    cur += len(manifest)
    out = bytearray(cur)

    def wdir(off, count):
        struct.pack_into('<IIHHHH', out, off, 0, 0, 0, 0, 0, count)

    def wentry(off, idx, id_, target, sub):
        struct.pack_into('<II', out, off + 16 + idx * 8, id_, (target | 0x80000000) if sub else target)

    wdir(root_off, 3)
    wentry(root_off, 0, 3, t3_off, True)
    wentry(root_off, 1, 14, t14_off, True)
    wentry(root_off, 2, 24, t24_off, True)
    wdir(t3_off, len(icon_pngs))
    for idx, i in enumerate(range(1, len(icon_pngs) + 1)):
        wentry(t3_off, idx, i, name_icon_dirs[idx], True)
    wdir(t14_off, 1)
    wentry(t14_off, 0, 1, name_group_dir, True)
    wdir(t24_off, 1)
    wentry(t24_off, 0, 1, name_manifest_dir, True)
    for idx in range(len(icon_pngs)):
        wdir(name_icon_dirs[idx], 1)
        wentry(name_icon_dirs[idx], 0, 0, de_icons[idx], False)
    wdir(name_group_dir, 1)
    wentry(name_group_dir, 0, 0, de_group, False)
    wdir(name_manifest_dir, 1)
    wentry(name_manifest_dir, 0, 0, de_manifest, False)

    def data_entry(off, o, size):
        struct.pack_into('<IIII', out, off, rsrc_va + o, size, 0, 0)

    for idx, i in enumerate(range(1, len(icon_pngs) + 1)):
        b = icon_pngs[idx][1]
        data_entry(de_icons[idx], blob[('icon', i)][0], len(b))
        out[blob[('icon', i)][0]:blob[('icon', i)][0] + len(b)] = b
    data_entry(de_group, blob[('group', 1)][0], len(g))
    out[blob[('group', 1)][0]:blob[('group', 1)][0] + len(g)] = g
    data_entry(de_manifest, blob[('manifest', 1)][0], len(manifest))
    out[blob[('manifest', 1)][0]:blob[('manifest', 1)][0] + len(manifest)] = manifest
    return bytes(out)

rs = build_rsrc(icon_pngs, manifest)
print('new rsrc len', len(rs), 'old vs', rsrc_vs, 'raw', rsrc_rs)
assert len(rs) <= rsrc_rs, 'rsrc too big'
buf[rsrc_rw:rsrc_rw + rsrc_rs] = rs + b'\0' * (rsrc_rs - len(rs))
print('rsrc updated')

magic = bytes([0x4d, 0x45, 0x49, 0x0c, 0x0b, 0x0a, 0x0b, 0x0e])
cookie = buf.rfind(magic)
pkg_len, toc_off, toc_len, pyver = struct.unpack_from('>IIII', buf, cookie + 8)
base = len(buf) - pkg_len
toc_start = base + toc_off
idx = buf.find(b'smain\x00', toc_start, cookie)
p = idx - 14
print('main entry', p, 'toc_start', toc_start, 'cookie', cookie)
tmp_pyc = r'D:/dsh/welearn-helper/_final_main.pyc'
py_compile.compile(NEWPY, cfile=tmp_pyc, doraise=True)
raw = open(tmp_pyc, 'rb').read()
assert raw[:4] == importlib.util.MAGIC_NUMBER
marshal_data = raw[16:]
comp = zlib.compress(marshal_data, 9)
delta = len(comp)
new_buf = bytearray()
new_buf += buf[:toc_start]
new_buf += comp
new_buf += buf[toc_start:]
new_cookie = cookie + delta
struct.pack_into('>I', new_buf, new_cookie + 8, pkg_len + delta)
struct.pack_into('>I', new_buf, new_cookie + 12, toc_off + delta)
new_main = p + delta
new_pos = toc_start - base
struct.pack_into('>I', new_buf, new_main + 1, new_pos)
struct.pack_into('>I', new_buf, new_main + 5, len(comp))
struct.pack_into('>I', new_buf, new_main + 9, len(marshal_data))
new_buf[new_main + 13] = 1
new_buf[new_main + 14] = ord('s')
open(OUT, 'wb').write(new_buf)
print('written', OUT, len(new_buf), 'delta', delta)
