"""Elastic solid embedded plate on declared unilateral support springs.

Numerical component model only. N/mm/MPa internally. Centred square plate,
finite annular upper traction footprint, four finite stud-footprint springs
and compression-only distributed foundation. No concrete fracture, stud
slip law, weld toe, tolerances or building support approval is inferred.
The contact calculator owns the concrete resistance equations.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from itertools import product
from typing import Any, NoReturn

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.linalg import splu
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

from app.services.calculators.civil import steel_von_mises_mpa

SCHEMA = "scaffold.civil.embedded_plate_elastic_contact/1"
_SIGNS = np.array([
    [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
    [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1],
], dtype=float)
_Q = 1. / math.sqrt(3.)
_GAUSS = tuple(product((-_Q, _Q), repeat=3))
_GL3 = tuple(zip(*np.polynomial.legendre.leggauss(3), strict=True))


def _fail(message: str) -> NoReturn:
    raise ValueError("ROOF_PLATE_CONTACT: " + message)


def validate_plate_basis(raw: Any) -> dict[str, Any]:
    fields = {"schema", "basis_ref", "steel_E_mpa", "steel_nu", "steel_fy_mpa",
              "gamma_m0", "steel_density_kn_m3", "concrete_normal_n_mm3",
              "anchor_axial_n_mm", "anchor_shear_n_mm", "mesh_levels"}
    if not isinstance(raw, dict) or set(raw) != fields or raw["schema"] != SCHEMA:
        _fail("explicit elastic plate and contact spring basis required")
    ref = raw["basis_ref"]
    if not isinstance(ref, str) or not ref.strip() or len(ref) > 1000:
        _fail("explicit material, contact stiffness and analysis basis required")
    bounds = {
        "steel_E_mpa": (180000., 230000.), "steel_nu": (.2, .35),
        "steel_fy_mpa": (235., 460.), "gamma_m0": (1., 3.),
        "steel_density_kn_m3": (70., 85.), "concrete_normal_n_mm3": (1., 1e4),
        "anchor_axial_n_mm": (100., 1e7), "anchor_shear_n_mm": (100., 1e7),
    }
    for key, (lo, hi) in bounds.items():
        value = raw[key]
        if type(value) not in (int, float) or not lo <= value <= hi:
            _fail(key + " outside bounded numerical domain")
    levels = raw["mesh_levels"]
    if (not isinstance(levels, list) or len(levels) != 2
            or any(not isinstance(row, list) or len(row) != 2
                   or any(type(v) is not int for v in row)
                   or not (6 <= row[0] <= 16 and 2 <= row[1] <= 4)
                   or row[0] % 2 for row in levels)
            or not all(a < b for a, b in zip(*levels, strict=True))):
        _fail("two increasing bounded even-XY solid mesh levels required")
    return raw


def _shape(q: np.ndarray) -> np.ndarray:
    return np.asarray(np.prod(1 + _SIGNS*q, axis=1)/8.)


def _b_matrix(q: np.ndarray, size: np.ndarray) -> np.ndarray:
    d = np.column_stack([
        _SIGNS[:, j] * np.prod(1 + _SIGNS[:, [k for k in range(3) if k != j]] *
                               q[[k for k in range(3) if k != j]], axis=1) / (4*size[j])
        for j in range(3)])
    x, y, z = d.T
    b = np.zeros((6, 24))
    b[0, 0::3], b[1, 1::3], b[2, 2::3] = x, y, z
    b[3, 0::3], b[3, 1::3] = y, x
    b[4, 1::3], b[4, 2::3] = z, y
    b[5, 0::3], b[5, 2::3] = z, x
    return b


def _circle(x: float, y: float, radius: float) -> Polygon:
    a = np.arange(64)*2*math.pi/64
    return Polygon(np.column_stack((x+radius*np.cos(a), y+radius*np.sin(a))))


def _polygon_quadrature(geometry: Any):
    """Degree <= 4 exact, signed Duffy integration of polygon rings."""
    if geometry.is_empty:
        return
    if geometry.geom_type != "Polygon":
        for polygon in getattr(geometry, "geoms", ()):
            yield from _polygon_quadrature(polygon)
        return
    poly = orient(geometry, sign=1.)
    origin = np.array([poly.centroid.x, poly.centroid.y])
    for ring in (poly.exterior, *poly.interiors):
        points = np.asarray(ring.coords)
        for a, b in zip(points[:-1], points[1:], strict=True):
            v, w = a-origin, b-origin
            det = v[0]*w[1]-v[1]*w[0]
            if abs(det) < 1e-14:
                continue
            for gu, wu in _GL3:
                for gv, wv in _GL3:
                    u, t = (gu+1)/2, (gv+1)/2
                    yield origin+u*v+(1-u)*t*w, float(det*(1-u)*wu*wv/4)


def _rigid_map(points: np.ndarray, origin: np.ndarray) -> np.ndarray:
    """Rigid motion matrix [translation mm, rotation rad], work conjugate."""
    n = len(points)
    return np.column_stack([np.tile(np.eye(3), (n, 1)),
                            *[np.cross(a, points-origin).ravel() for a in np.eye(3)]])


class _Plate:
    def __init__(self, half: float, thickness: float, xy: np.ndarray,
                 stem_diameter: float, throat: float, basis: dict[str, Any],
                 level: list[int]):
        n, nz = level
        self.basis = basis
        self.half, self.thickness = half, thickness
        self.n, self.nz = n, nz
        self.xs = np.linspace(-half, half, n+1)
        self.zs = np.linspace(0., thickness, nz+1)
        self.xyz = np.array([(x, y, z) for z in self.zs for y in self.xs for x in self.xs])
        self.nd = len(self.xyz)*3
        self.xy = xy
        self.size = np.array([2*half/n, 2*half/n, thickness/nz])
        self.vol = float(np.prod(self.size))
        self.els = np.array([
            [self.node(i+int(sx>0), j+int(sy>0), k+int(sz>0)) for sx,sy,sz in _SIGNS]
            for k in range(nz) for j in range(n) for i in range(n)], dtype=int)
        self.ids = (3*self.els[:,:,None]+np.arange(3)).reshape(-1,24)
        e, nu = basis["steel_E_mpa"], basis["steel_nu"]
        g = e/(2*(1+nu))
        lam = e*nu/((1+nu)*(1-2*nu))
        self.c = np.diag([2*g]*3+[g]*3)
        self.c[:3,:3] += lam
        ke = np.zeros((24,24))
        for q in _GAUSS:
            b = _b_matrix(np.asarray(q), self.size)
            ke += b.T@self.c@b*self.vol/8
        self.k = coo_matrix((np.tile(ke.ravel(),len(self.els)),
                             (np.repeat(self.ids,24,axis=1).ravel(),
                              np.tile(self.ids,(1,24)).ravel())),
                            shape=(self.nd,self.nd)).tocsr()
        self.rigid = _rigid_map(self.xyz,np.zeros(3))
        if np.max(abs(self.k@self.rigid)) > 1e-8*np.max(abs(self.k.diagonal())):
            _fail("solid rigid-motion verification failed")
        # Distributed body weight (positive physical volume, no mass lumping
        # to an arbitrary joint). Exact constant-density Q1 body load.
        self.gravity = np.zeros(self.nd)
        np.add.at(self.gravity,3*self.els.ravel()+2,
                  -self.vol*basis["steel_density_kn_m3"]*1e-6/8)
        self.concrete, self.weights, self.concrete_xy = self._concrete()
        self.anchor = self._anchors(xy)
        self.an = self.anchor[2::3]
        self.sh = self.anchor[np.array([i for i in range(12) if i%3 != 2])]
        self.base_k = (self.k + basis["anchor_shear_n_mm"]*(self.sh.T@self.sh)).tocsr()
        r, leg = stem_diameter/2, math.sqrt(2)*throat
        patch = _circle(0.,0.,r+leg).difference(_circle(0.,0.,r))
        if not (0 < r < r+leg < half):
            _fail("complete weld annulus must fit actual plate")
        self.top_load, self.patch_area = self._top_operator(patch)
        self.corner_b = np.stack([_b_matrix(q,self.size) for q in _SIGNS])

    def node(self, i: int, j: int, k: int) -> int:
        return (k*(self.n+1)+j)*(self.n+1)+i

    def surface_nodes(self, i: int, j: int, k: int) -> np.ndarray:
        return np.array([self.node(i,j,k),self.node(i+1,j,k),
                         self.node(i+1,j+1,k),self.node(i,j+1,k)])

    def face_shape(self, p: np.ndarray, i: int, j: int) -> np.ndarray:
        x,y = (p-np.array([self.xs[i],self.xs[j]]))/self.size[:2]
        return np.array([(1-x)*(1-y),x*(1-y),x*y,(1-x)*y])

    def _concrete(self):
        rows, cols, values, weights, points = [], [], [], [], []
        for j in range(self.n):
            for i in range(self.n):
                ids = self.surface_nodes(i,j,0)
                for a,b in product((-_Q,_Q),repeat=2):
                    p = np.array([self.xs[i],self.xs[j]])+(np.array([a,b])+1)*self.size[:2]/2
                    rows.extend([len(weights)]*4)
                    cols.extend(3*ids+2)
                    values.extend(self.face_shape(p,i,j))
                    weights.append(self.size[0]*self.size[1]/4)
                    points.append(p)
        return (csr_matrix((values,(rows,cols)),shape=(len(weights),self.nd)),
                np.asarray(weights),np.asarray(points))

    def _patch(self, patch: Polygon, k: int):
        # Exact bilinear interpolation integrated on the clipped face.
        for j in range(self.n):
            for i in range(self.n):
                cell = box(self.xs[i],self.xs[j],self.xs[i+1],self.xs[j+1])
                if not patch.intersects(cell):
                    continue
                ids = self.surface_nodes(i,j,k)
                for p,w in _polygon_quadrature(patch.intersection(cell)):
                    yield ids,self.face_shape(p,i,j),p,w

    def _anchors(self, xy: np.ndarray):
        a = np.zeros((12,self.nd))
        for k,(x,y) in enumerate(xy):
            patch = _circle(float(x),float(y),5.)
            if not (-self.half < x-5 < x+5 < self.half and -self.half < y-5 < y+5 < self.half):
                _fail("complete nominal stud footprint must fit plate")
            weights = np.zeros(len(self.xyz))
            for ids,shape,p,w in self._patch(patch,0):
                weights[ids] += w*shape
            if not math.isclose(float(weights.sum()),patch.area,rel_tol=1e-10):
                _fail("stud patch area verification failed")
            weights /= patch.area
            if np.max(abs(weights@self.xyz-np.array([x,y,0.]))) > 1e-9:
                _fail("stud patch centroid verification failed")
            for j in range(3):
                a[3*k+j,j::3] = weights
        return csr_matrix(a)

    def _top_operator(self, patch: Polygon):
        jmat = np.zeros((6,6))
        nodal = np.zeros((self.nd,6))
        area = 0.
        for ids,shape,p,w in self._patch(patch,self.nz):
            r = np.r_[p,0.]
            t = np.column_stack((np.eye(3),*[np.cross(a,r) for a in np.eye(3)]))
            jmat += w*t.T@t
            for i,s in zip(ids,shape,strict=True):
                nodal[3*i:3*i+3] += w*s*t
            area += w
        if not math.isclose(area,patch.area,rel_tol=1e-10):
            _fail("top patch quadrature area verification failed")
        op = np.linalg.solve(jmat,nodal.T).T
        top_rigid = _rigid_map(self.xyz,np.array([0.,0.,self.thickness]))
        if np.max(abs(top_rigid.T@op-np.eye(6)))>1e-8:
            _fail("unit top wrench reproduction failed")
        return op,float(area)

    def _state(self, u: np.ndarray, matrix: bool=False):
        kc = self.basis["concrete_normal_n_mm3"]*self.weights
        ka = self.basis["anchor_axial_n_mm"]
        w = self.concrete@u
        a = self.an@u
        wc,at = np.minimum(w,0.),np.maximum(a,0.)
        comp, tension = kc*wc, ka*at
        r = self.base_k@u+self.concrete.T@comp+self.an.T@tension
        energy = .5*(float(u@(self.base_k@u))+float(wc@comp)+float(at@tension))
        if not matrix:
            return r,energy,comp,tension
        k = (self.base_k+self.concrete.T@diags(kc*(w<=0))@self.concrete+
             self.an.T@diags(ka*(a>=0))@self.an).tocsc()
        return r,energy,comp,tension,k

    def solve(self, action: dict[str, Any], factor: float, *, include_tangent: bool=False) -> dict[str, Any]:
        try:
            w = np.asarray([*action["force_kn"],*action["moment_knm"]],dtype=float)
        except (KeyError,TypeError,ValueError) as exc:
            raise ValueError("ROOF_PLATE_CONTACT: explicit six component bottom wrench required") from exc
        if w.shape != (6,) or not np.isfinite(w).all() or np.max(abs(w)) > 1e6:
            _fail("wrench outside bounded finite numerical domain")
        if type(factor) not in (float,int) or not 0. <= factor <= 3.:
            _fail("explicit nonnegative plate self weight factor required")
        bottom = w*np.array([1e3]*3+[1e6]*3)
        top = bottom.copy()
        top[3:] -= np.cross([0.,0.,self.thickness],top[:3])
        load = self.top_load@top+self.gravity*factor
        target = bottom+self.rigid.T@(self.gravity*factor)
        if np.max(abs(self.rigid.T@load-target))>1e-5:
            _fail("external bottom wrench transport failed")
        u = np.zeros(self.nd)
        scale = max(1.,float(np.max(abs(load))))
        for it in range(50):
            r,energy,comp,tension,k = self._state(u,True)
            residual = r-load
            if np.max(abs(residual)) <= 2e-8*scale:
                break
            try:
                step = splu(k).solve(-residual)
            except RuntimeError as exc:
                raise ValueError("ROOF_PLATE_CONTACT: singular unilateral stiffness") from exc
            slope = float(residual@step)
            if not np.isfinite(step).all() or slope>=0.:
                _fail("non-descent elastic contact step")
            merit = energy-float(load@u)
            for i in range(32):
                alpha = .5**i
                v = u+alpha*step
                rr,ee,_,_ = self._state(v)
                if (ee-float(load@v) <= merit+1e-4*alpha*slope+1e-11
                        or np.max(abs(rr-load)) <= 2e-8*scale):
                    u=v
                    break
            else:
                _fail("contact line search did not converge")
        else:
            _fail("unilateral contact iteration limit")
        # Local equilibrium independently from actual spring reaction points.
        shear = (self.basis["anchor_shear_n_mm"]*(self.sh@u)).reshape(4,2)
        af = np.column_stack((shear,tension))
        cf = np.column_stack((np.zeros((len(comp),2)),comp))
        anchors = np.column_stack((self.xy,np.zeros(4)))
        concrete = np.column_stack((self.concrete_xy,np.zeros(len(comp))))
        support = np.r_[af.sum(axis=0)+cf.sum(axis=0),
                        np.cross(anchors,af).sum(axis=0)+np.cross(concrete,cf).sum(axis=0)]
        residual = support-target
        if (np.max(abs(residual[:3]))>max(1e-4,1e-7*np.max(abs(target[:3])))
                or np.max(abs(residual[3:]))>max(.01,1e-7*np.max(abs(target[3:])))
                or not math.isclose(2*energy,float(load@u),abs_tol=1e-6,rel_tol=2e-7)):
            _fail("support resultant or elastic energy verification failed")
        stress = np.einsum("ab,qbc,ec->eqa",self.c,self.corner_b,u[self.ids])
        # In a Q1 affine brick the stress is multi-affine and von Mises
        # convex, so the element-corner maximum bounds this DISCRETE field.
        max_vm = max(steel_von_mises_mpa(s.tolist()) for s in stress.reshape(-1,6))
        fy = self.basis["steel_fy_mpa"]/self.basis["gamma_m0"]
        bottom_nodes = (self.n+1)**2
        vertical = u[2:3*bottom_nodes:3]
        plane = np.column_stack((np.ones(bottom_nodes),self.xyz[:bottom_nodes,:2]))
        warped = vertical-plane@np.linalg.lstsq(plane,vertical,rcond=None)[0]
        motion = self.top_load.T@u
        tangent = {}
        if include_tangent:
            # Use the converged active set. Exclude springs at the zero
            # branch boundary so the chosen local tangent is not optimistic.
            active_c=(self.concrete@u)<-1e-10
            active_a=(self.an@u)>1e-10
            kt=(self.base_k+self.concrete.T@diags(
                self.basis["concrete_normal_n_mm3"]*self.weights*active_c)@self.concrete+
                self.an.T@diags(self.basis["anchor_axial_n_mm"]*active_a)@self.an).tocsc()
            try:
                cm=self.top_load.T@splu(kt).solve(self.top_load)
            except RuntimeError as exc:
                raise ValueError("ROOF_PLATE_CONTACT: singular active contact tangent") from exc
            d=np.array([.001,.001,.001,1.,1.,1.])
            cm=1e6*d[:,None]*cm*d[None,:]
            if (not np.isfinite(cm).all() or not np.allclose(cm,cm.T,atol=1e-12,rtol=1e-8)
                    or np.linalg.eigvalsh((cm+cm.T)/2)[0]<=0.):
                _fail("active contact tangent compliance is not positive reciprocal")
            tangent={"top_tangent_compliance_m_rad_per_kn_knm":((cm+cm.T)/2).tolist()}
        return {
            **tangent,
            "scope":"discretized_elastic_plate_and_declared_support_springs_only",
            "anchor_tensions_kn":(tension/1000).tolist(),
            "anchor_shears_kn":(shear/1000).tolist(),
            "concrete_compression_kn":float(-comp.sum()/1000),
            "compression_area_mm2":float(self.weights[comp<0].sum()),
            "peak_concrete_compression_mpa":float(max(0.,-vertical.min()*self.basis["concrete_normal_n_mm3"])),
            "equilibrium_residual_scaled":(residual/np.array([1.]*3+[self.half]*3)).tolist(),
            "iterations":it+1,
            "plate_elastic_vm_corner_bound_mpa":float(max_vm),
            "plate_elastic_utilization":float(max_vm/fy),
            "within_discrete_elastic_bound":bool(max_vm<=fy),
            "plate_yield_limit_mpa":float(fy),
            "bottom_plane_deviation_mm":float(np.max(abs(warped))),
            "top_work_conjugate_motion_mm_rad":motion.tolist(),
            "anchor_patch_displacements_mm":(self.anchor@u).reshape(4,3).tolist(),
            "support_residual_n_nmm":residual.tolist(),
            "plate_weight_kn":float(-self.gravity.sum()/1000),
            "plate_weight_factor":float(factor),
            "loaded_weld_annulus_polygon_area_mm2":self.patch_area,
            "mesh":{"xy_divisions":self.n,"thickness_divisions":self.nz,
                    "elements":len(self.els),"nodes":len(self.xyz)},
            "capacity_approval":False,
        }


@lru_cache(maxsize=4)
def _assembled_plate(half: float, thickness: float, anchor_xy: tuple[tuple[float, ...], ...],
                     diameter: float, throat: float, basis_json: str,
                     level: tuple[int, int]) -> _Plate:
    # Only immutable geometry/material/mesh inputs enter the key.
    # Solve initializes fresh displacement and contact states each time.
    # The private assembled model is read-only during solve. The bounded
    # process-local cache avoids remeshing identical heads or replays.
    return _Plate(half,thickness,np.asarray(anchor_xy),diameter,throat,
                  json.loads(basis_json),list(level))


def contact_plate_models(basis: dict[str, Any], fit: dict[str, Any],
                         link: dict[str, Any]) -> list[_Plate]:
    """Build both meshes using the same actual geometry as contact replay."""
    b = validate_plate_basis(basis["declaration"]["flexible_plate"])
    if (not isinstance(link,dict) or link.get("schema") not in (
                "scaffold.roof_vertical_bearing_link/3", "scaffold.roof_vertical_bearing_link/4")
            or not isinstance(link.get("strength_basis"),dict)):
        _fail("actual circular link and lower full-ring weld source required")
    d = link.get("diameter_mm")
    throat = link["strength_basis"]["welds"]["lower"]["throat_mm"]
    if (d is None or type(d) not in (int,float) or type(throat) not in (int,float)
            or not 20.<=d<=100. or not 3.<=throat<=15. or math.sqrt(2)*throat>d/2):
        _fail("finite supported lower annular interface required")
    pw,pd,pt = fit["plate_mm"]
    if not (pw==pd and 100.<=pw<=300. and 10.<=pt<=40.
            and fit["plate_offset_mm"]==[0.,0.]):
        _fail("centred square plate, bounded thickness and all weight factors required")
    xy = np.asarray([v["xy_mm"] for v in fit["studs"]],dtype=float)
    if (xy.shape!=(4,2) or not np.isfinite(xy).all()
            or any(v["shaft_diameter_mm"]!=10. for v in fit["studs"])):
        _fail("four actual D10 stud footprints required")
    basis_json=json.dumps(b,sort_keys=True,allow_nan=False,separators=(",",":"))
    anchor_xy=tuple(tuple(float(v) for v in point) for point in xy)
    return [_assembled_plate(pw/2,pt,anchor_xy,d,throat,basis_json,tuple(level))
            for level in b["mesh_levels"]]


def flexible_plate_contact_cases(basis: dict[str, Any], fit: dict[str, Any],
                                 link: dict[str, Any], demands: dict[str, Any],
                                 weight_factors: dict[str, float]) -> dict[str, Any]:
    """Independent two-mesh contact replay at actual bottom wrenches."""
    if set(weight_factors) != set(demands):
        _fail("all weight factors required")
    levels=[{c:model.solve(action,weight_factors[c]) for c,action in sorted(demands.items())}
            for model in contact_plate_models(basis, fit, link)]
    result={}
    for c,fine in levels[1].items():
        coarse=levels[0][c]
        result[c]={**fine,
            "coarse_mesh":coarse["mesh"],
            "coarse_plate_elastic_vm_corner_bound_mpa":coarse["plate_elastic_vm_corner_bound_mpa"],
            "maximum_anchor_tension_mesh_change_kn":max(abs(x-y) for x,y in zip(
                fine["anchor_tensions_kn"],coarse["anchor_tensions_kn"],strict=True)),
            "maximum_anchor_shear_mesh_change_kn":max(math.dist(x,y) for x,y in zip(
                fine["anchor_shears_kn"],coarse["anchor_shears_kn"],strict=True)),
            "plate_vm_mesh_change_mpa":abs(fine["plate_elastic_vm_corner_bound_mpa"]-
                                          coarse["plate_elastic_vm_corner_bound_mpa"]),
            "coarse_within_discrete_elastic_bound":coarse["within_discrete_elastic_bound"],
            "mesh_independence_verified":False}
    return result



def coupled_plate_displacements(plates: list[_Plate], stiffness: np.ndarray,
                                external: np.ndarray, weights: list[float]) -> tuple[np.ndarray, int]:
    """Coupled convex elastic frame/contact energy in N and mm.

    Port rotations are scaled by 100 mm. Stiffness and load are the
    condensed roof-frame energy at the actual top interface. Local plate
    self-weight is applied only inside its own FE model. No qualification
    or validated concrete law is inferred.
    """
    if not 1 <= len(plates) <= 8 or len(weights) != len(plates):
        _fail("bounded complete coupled plate inventory required")
    n=6*len(plates)
    if (stiffness.shape!=(n,n) or external.shape!=(n,) or not np.isfinite(stiffness).all()
            or not np.isfinite(external).all() or any(not 0.<=w<=3. for w in weights)):
        _fail("invalid condensed frame or weight source")
    if not np.allclose(stiffness,stiffness.T,rtol=1e-8,atol=1e-5):
        _fail("condensed frame stiffness is not symmetric")
    stiffness=(stiffness+stiffness.T)/2.
    if np.linalg.eigvalsh(stiffness)[0] < -max(1e-5,1e-9*np.max(abs(stiffness))):
        _fail("negative condensed frame stiffness")
    scale=np.array([1.,1.,1.,100.,100.,100.])
    ops=[p.top_load*scale for p in plates]
    gravity=[p.gravity*w for p,w in zip(plates,weights,strict=True)]
    u=[np.zeros(p.nd) for p in plates]

    def state(values, matrix=False):
        q=np.concatenate([a.T@x for a,x in zip(ops,values,strict=True)])
        reaction=stiffness@q-external
        rows=[p._state(x,matrix) for p,x in zip(plates,values,strict=True)]
        residual=[row[0]-g+a@reaction[6*i:6*i+6]
                  for i,(row,g,a) in enumerate(zip(rows,gravity,ops,strict=True))]
        energy=math.fsum(row[1]-float(g@x) for row,g,x in zip(rows,gravity,values,strict=True))
        energy+=float(.5*q@stiffness@q-external@q)
        return q,rows,residual,energy

    load_scale=max(1.,*(float(np.max(abs(g+a@external[6*i:6*i+6])))
                        for i,(g,a) in enumerate(zip(gravity,ops,strict=True))))

    def norm(rows):
        return max(float(np.max(abs(r))) for r in rows)

    for it in range(40):
        q,rows,residual,energy=state(u,True)
        if norm(residual)<=2e-9*load_scale:
            return q,it+1
        inv_r=[]
        inv_a=[]
        for row,r,a in zip(rows,residual,ops,strict=True):
            try:
                factor=splu(row[4])
                inv_r.append(factor.solve(r))
                inv_a.append(factor.solve(a))
            except RuntimeError as exc:
                raise ValueError("ROOF_PLATE_CONTACT: coupled local tangent singular") from exc
        c=np.zeros((n,n))
        for i,(a,b) in enumerate(zip(ops,inv_a,strict=True)):
            c[6*i:6*i+6,6*i:6*i+6]=a.T@b
        v=np.concatenate([a.T@r for a,r in zip(ops,inv_r,strict=True)])
        correction=np.linalg.solve(np.eye(n)+stiffness@c,stiffness@v)
        step=[-r+b@correction[6*i:6*i+6] for i,(r,b) in enumerate(zip(inv_r,inv_a,strict=True))]
        slope=math.fsum(float(r@d) for r,d in zip(residual,step,strict=True))
        if not math.isfinite(slope) or slope>=0.:
            _fail("coupled contact Newton direction is not descent")
        for j in range(32):
            alpha=.5**j
            trial=[x+alpha*d for x,d in zip(u,step,strict=True)]
            _,_,rr,ee=state(trial)
            if ee<=energy+1e-4*alpha*slope+1e-8 or norm(rr)<=2e-9*load_scale:
                u=trial
                break
        else:
            _fail("coupled contact line search did not converge")
    raise ValueError("ROOF_PLATE_CONTACT: coupled contact iteration limit")


def recouple_frame_contacts(model: Any, contacts: list[tuple[str, _Plate, str]],
                            combos: dict[str, Any], *, stacks: list[Any] | None = None,
                            extra_stiffness: Any = None) -> dict[str, Any]:
    """Replace rigid-contact results with exact port-compatible equilibrium.

    Requires the pinned PyNite linear analysis and six fixed reference
    DOFs at every actual contact. Each case is solved independently.
    """
    from Pynite import Analysis

    fixed=[6*model.nodes[name].ID+j for name,_,_ in contacts for j in range(6)]
    free,known,_=Analysis._partition_D(model)
    if len(set(fixed))!=len(fixed) or set(fixed)!=set(known) or not free:
        _fail("coupled contact requires exactly the actual six-DOF support inventory")
    k=model.Ke(next(iter(combos)),False,True,True).tocsr()
    if extra_stiffness is not None:
        from scipy.sparse import issparse

        if (not issparse(extra_stiffness) or extra_stiffness.shape != k.shape
                or not np.isfinite(extra_stiffness.data).all()
                or extra_stiffness[fixed,:].nnz or extra_stiffness[:,fixed].nnz):
            _fail("extra port stiffness must be internal, finite and match frame DOFs")
        diff=extra_stiffness-extra_stiffness.T
        if diff.nnz and np.max(abs(diff.data))>1e-7:
            _fail("extra port stiffness must be reciprocal")
        k=k+extra_stiffness
    factor=splu(k[free][:,free].tocsc())
    kfs=k[free][:,fixed].toarray()
    ksf=k[fixed][:,free]
    response=factor.solve(kfs)
    condensed=k[fixed][:,fixed].toarray()-ksf@response
    transform=np.tile([.001,.001,.001,.01,.01,.01],len(contacts))
    stiffness=1e6*transform[:,None]*condensed*transform[None,:]
    if stacks is not None:
        for stack in stacks:
            stack.validate_floor_cases(combos)
    results={}
    for case,factors in sorted(combos.items()):
        load=(model.P(case)-model.FER(case)).ravel()
        baseline=factor.solve(load[free])
        external=1e6*transform*(load[fixed]-ksf@baseline)
        plates = [p for _, p, _ in contacts]
        weights = [factors.get(weight_case, 0.) for _, _, weight_case in contacts]
        series_report = {}
        if stacks is None:
            q, iterations = coupled_plate_displacements(plates, stiffness, external, weights)
        else:
            from app.services.calculators.roof_support_stack_stiffness import coupled_series_displacements

            q, relative, substrate, iterations, rows = coupled_series_displacements(
                plates, stiffness, external, weights, stacks, case=case)
            rel = relative*transform
            sub = substrate*transform
            series_report = {
                "relative_plate_motion_m_rad": {
                    name: rel[6*i:6*i+6].tolist() for i, (name, _, _) in enumerate(contacts)},
                "substrate_motion_m_rad": {
                    name: sub[6*i:6*i+6].tolist() for i, (name, _, _) in enumerate(contacts)},
                "column_stack_replay": {name: row for (name, _, _), row in zip(contacts, rows, strict=True)},
            }
        support=q*transform
        interior=baseline-response@support
        Analysis._store_displacements(model,interior[:,None],support[:,None],free,fixed,model.load_combos[case])
        results[case]={"iterations":iterations,"contact_motion_m_rad":{
            name:support[6*i:6*i+6].tolist() for i,(name,_,_) in enumerate(contacts)}, **series_report}
    Analysis._calc_reactions(model,False)
    model.solution="Linear"
    return results
