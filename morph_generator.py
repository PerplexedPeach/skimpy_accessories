"""Generate missing accessory morphs locally; never modify game or source assets."""
import struct
from pathlib import Path
import re
import numpy as np
from scipy.spatial import cKDTree
def parse(b):
 if b[:4] != b'@@b@':
  raise ValueError('Unsupported PDX mesh signature')
 i=4; levels=[]; props={}
 while i<len(b):
  c=b[i]
  if c==91:
   lev=0
   while b[i]==91:lev+=1;i+=1
   j=b.index(0,i);name=b[i:j].decode();i=j+1
   levels=levels[:lev-1]+[name]
   # Preserve repeated sibling names (e.g. material meshes).
   name0=name; n=1
   while any(k[:len(levels)]==tuple(levels) for k in props):
    levels[-1]=name0+'#'+str(n);n+=1
  elif c==33:
   n=b[i+1];name=b[i+2:i+2+n].decode();i+=n+2;t=chr(b[i]); count=struct.unpack_from('<I',b,i+1)[0];i+=5
   if t in ('i','f'):
    key=tuple(levels+[name])
    if key in props:raise ValueError('Duplicate mesh field: '+str(key))
    props[key]=(i,count,t);i+=4*count
   elif t=='s':
    for _ in range(count):
     nn=struct.unpack_from('<I',b,i)[0];i+=4+nn
   else:raise ValueError((i,t,count,levels,name))
  else:raise ValueError((i,c,levels,b[i:i+80]))
 if i != len(b):raise ValueError('Unexpected end of mesh')
 return props
def read(b,prop):
 i,c,t=prop;return np.frombuffer(b,dtype='<f4' if t=='f' else '<i4',count=c,offset=i)
def groups(b):
 p=parse(b);out={}
 for k,v in p.items():
  if k[-1]=='p' and k[-2].startswith('mesh'):
   path=k[:-1];out[path]={key[len(path):]:v for key,v in p.items() if key[:len(path)]==path}
 return out
def arrays(b,g): return {k:read(b,v) for k,v in g.items()}
def unit(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
def surface(q,p,tri,k=48):
 t=p[tri]; centers=t.mean(1)
 if not len(tri):raise ValueError('Body mesh has no triangles')
 ids=cKDTree(centers).query(q,k=list(range(1,min(k,len(tri))+1)))[1]
 A,B,C=np.moveaxis(t[ids],2,0); P=q[:,None,:]; U=B-A; V=C-A; W=P-A
 dot=lambda x,y:np.sum(x*y,axis=-1)
 d00=dot(U,U);d01=dot(U,V);d11=dot(V,V);d20=dot(W,U);d21=dot(W,V);den=d00*d11-d01*d01
 v=np.divide(d11*d20-d01*d21,den,out=np.zeros_like(den),where=den>1e-15);w=np.divide(d00*d21-d01*d20,den,out=np.zeros_like(den),where=den>1e-15)
 u=1-v-w;bary=np.stack([u,v,w],-1);D=A+v[...,None]*U+w[...,None]*V-P
 best=np.where((bary>=0).all(-1)&(den>1e-15),dot(D,D),np.inf)
 for ia,ib,a,b in [(0,1,A,B),(1,2,B,C),(2,0,C,A)]:
  e=b-a;le=dot(e,e);f=np.clip(np.divide(dot(P-a,e),le,out=np.zeros_like(le),where=le>1e-15),0,1);d=dot(a+f[...,None]*e-P,a+f[...,None]*e-P)
  mask=d<best;nw=np.zeros_like(bary);nw[...,ia]=1-f;nw[...,ib]=f;bary=np.where(mask[...,None],nw,bary);best=np.minimum(best,d)
 j=best.argmin(1);r=np.arange(len(q));return tri[ids[r,j]],bary[r,j]
def normals(p,tri):
 t=p[tri];fn=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);n=np.zeros_like(p)
 for j in range(3):np.add.at(n,tri[:,j],fn)
 return unit(n)

BODY = Path("gfx/models/portraits/female_body")
ATTACHMENTS = Path("gfx/models/portraits/attachments/female_accessories")
COMMON = {name: name for name in (
    "breast_shape_1", "breast_shape_2", "breast_shape_3", "breast_shape_4", "breast_size_2_max")}
CBO = {**COMMON, **{name: name for name in (
    "hips_max", "hips_min", "waist_max", "waist_min", "butt_size_min")},
    "butt_size_max_1": "butt_size_max", "butt_size_max_2": "butt_size_2_max"}
# Deliberately limited to visually tested assets; other outfits are unchanged.
PROFILES = {"vanilla": {"lida_l_harness_1": COMMON},
            "cbo": {"lida_l_harness_1": CBO, "lida_skimpy_plate": CBO}}


def one_mesh(data):
    parts = groups(data)
    if len(parts) != 1:
        raise ValueError("Expected one body mesh")
    return arrays(data, next(iter(parts.values())))


def body_morph(layers, name):
    rel = BODY / "blendshapes" / ("female_bs_body_" + name + ".mesh")
    owner = next((root for root in reversed(layers) if (root / rel).is_file()), None)
    if owner is None:
        raise ValueError("Required body morph not found: " + str(rel))
    target = one_mesh((owner / rel).read_bytes())
    # Animation can reorder the body mesh; match the morph's UV vertex order
    # to its source body instead of subtracting unrelated vertex indices.
    candidates = [owner, *reversed(layers)]
    for root in dict.fromkeys(candidates):
        path = root / BODY / "female_body.mesh"
        if not path.is_file():
            continue
        data = one_mesh(path.read_bytes())
        if np.array_equal(data[("u0",)], target[("u0",)]) and data[("p",)].shape == target[("p",)].shape:
            return path, data, target
    raise ValueError("No UV-compatible source body found for " + name)


def effective_body(layers):
    path = next((root / BODY / "female_body.mesh" for root in reversed(layers)
                 if (root / BODY / "female_body.mesh").is_file()), None)
    if path is None:
        raise ValueError("No female body mesh found in selected layers")
    return one_mesh(path.read_bytes())


def transfer_accessory(source, output, layers, folder, targets):
    prefix = "female_accessories_" + folder
    src = source / ATTACHMENTS / folder
    dst = output / ATTACHMENTS / folder
    asset = (src / (prefix + ".asset")).read_text(encoding="utf-8-sig")
    base = (src / (prefix + ".mesh")).read_bytes()
    template = (src / (prefix + "_bs_breast_size_max.mesh")).read_bytes()
    bg, tg = list(groups(base).values()), list(groups(template).values())
    if not bg or len(bg) != len(tg):
        raise ValueError("Incompatible morph template: " + folder)
    profiles = []
    for g, template_g in zip(bg, tg):
        h = arrays(base, g)
        q = h[("p",)].reshape(-1, 3).astype(float)
        tr = h[("tri",)].reshape(-1, 3)
        if template_g[("p",)][1] != q.size or template_g[("tri",)][1] != tr.size:
            raise ValueError("Incompatible morph topology: " + folder)
        profiles.append((h, q, tr, normals(q, tr)))
    effective = effective_body(layers)[("p",)].reshape(-1, 3)
    effective_tree = cKDTree(effective)
    cache = {}
    declarations, attributes = [], []
    dst.mkdir(parents=True, exist_ok=True)
    for attr, file in targets.items():
        if re.search(r'\bname\s*=\s*"bs_body_' + re.escape(attr) + r'"', asset):
            continue
        path, body, morph = body_morph(layers, file)
        p = body[("p",)].reshape(-1, 3).astype(float)
        delta = morph[("p",)].reshape(-1, 3) - p
        if not np.isfinite(delta).all():
            raise ValueError("Non-finite body morph: " + file)
        if path not in cache:
            # Permit the verified CBO Animation reordering only when the
            # point sets agree to within 0.01 game units, in both directions.
            if (effective_tree.query(p)[0].max() > .01 or
                    cKDTree(p).query(effective)[0].max() > .01):
                raise ValueError("Effective body geometry differs from morph source: " + str(path))
            tri = body[("tri",)].reshape(-1, 3)
            cache[path] = [surface(q, p, tri) for _, q, _, _ in profiles]
        blob = bytearray(template)
        for (h, q, tr, base_normal), g, (idx, w) in zip(profiles, tg, cache[path]):
            d = np.sum(delta[idx] * w[..., None], axis=1)
            d[np.linalg.norm(d, axis=1) < .005] = 0
            pos = q + d
            n = unit(h[("n",)].reshape(-1, 3) + normals(pos, tr) - base_normal)
            tangents = h[("ta",)].reshape(-1, 4).copy()
            tangents[:, :3] = unit(tangents[:, :3] - n * np.sum(tangents[:, :3] * n, axis=1, keepdims=True))

            def put(key, values):
                offset, count, dtype = g[key]
                arr = np.asarray(values, dtype="<f4" if dtype == "f" else "<i4").ravel()
                if arr.size != count or not np.isfinite(arr).all():
                    raise ValueError("Invalid generated field: " + str(key))
                blob[offset:offset + count * 4] = arr.tobytes()

            put(("p",), pos)
            put(("n",), n)
            put(("ta",), tangents)
            put(("u0",), h[("u0",)])
            put(("tri",), h[("tri",)])
            put(("aabb", "min"), pos.min(0))
            put(("aabb", "max"), pos.max(0))
            center = (pos.min(0) + pos.max(0)) / 2
            put(("boundingsphere",), np.r_[center, np.linalg.norm(pos-center, axis=1).max()])
        name = prefix + "_bs_" + attr
        # Some assets use a distinct object name in their morph files.
        old = (prefix + "_bs_breast_size_maxShape").encode() + b"\0"
        if blob.count(old) == 1:
            blob = blob.replace(old, (name + "Shape").encode() + b"\0", 1)
        verified = list(groups(blob).values())
        if len(verified) != len(profiles):
            raise ValueError("Generated mesh group count changed")
        for g, (h, _, _, _) in zip(verified, profiles):
            actual = arrays(blob, g)
            if not (np.array_equal(actual[("tri",)], h[("tri",)]) and
                    np.array_equal(actual[("u0",)], h[("u0",)])):
                raise ValueError("Generated topology or UV mismatch")
        (dst / (name + ".mesh")).write_bytes(blob)
        declarations.append(f'\tblend_shape = {{ id = "{name}" type = "{name}.mesh" }}')
        attributes.append(f'\tattribute = {{ name = "bs_body_{attr}" blend_shape = "{name}" }}')
    if declarations:
        # These original supported assets contain one pdxmesh and one entity.
        if asset.count("pdxmesh = {") != 1 or asset.count("entity = {") != 1 or "\n\tmeshsettings" not in asset:
            raise ValueError("Unsupported accessory asset structure: " + folder)
        text = asset.replace("\n\tmeshsettings", "\n" + "\n".join(declarations) + "\n\n\tmeshsettings", 1)
        end = text.rfind("}")
        text = text[:end] + "\n".join(attributes) + "\n" + text[end:]
        (dst / (prefix + ".asset")).write_text(text, encoding="utf-8")
    return len(declarations)


def generate(source, output, layers, profile):
    """Generate only missing local morphs in a staging tree."""
    total = 0
    for folder, targets in PROFILES[profile].items():
        count = transfer_accessory(source, output, layers, folder, targets)
        print(f"{profile}: {folder}: {count} new morphs")
        total += count
    return total
