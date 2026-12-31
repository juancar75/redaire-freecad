# SPDX-License-Identifier: GPL-3.0-or-later
"""Plantillas de planta en DWG, PDF e IFC (core/dwg.py, core/pdf_vec.py, core/ifc_plan.py y gui/floors.py)."""
import os
import stat
import sys
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import dwg, ifc_plan, pdf_vec  # noqa: E402


# ---------------------------------------------------------------- PDF de prueba
def make_pdf(content: bytes, extra_objs=None, page_extra=b"", resources=b"", compress=True, objstm=False) -> bytes:
    """PDF mínimo de una página A4 apaisada (842 × 595 pt) con ``content`` como flujo de contenido."""
    body = zlib.compress(content) if compress else content
    flt = b"/Filter /FlateDecode " if compress else b""
    objs = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Contents 4 0 R /Resources << " + resources
           + b" >> " + page_extra + b">>",
        4: b"<< " + flt + b"/Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream",
    }
    objs.update(extra_objs or {})
    out = b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"
    if objstm:                                   # el catálogo y el árbol de páginas, dentro de un ObjStm
        inner = {k: objs.pop(k) for k in (1, 2)}
        hdr = b" ".join(b"%d %d" % (k, 0) for k in inner)
        offs, data = [], b""
        for k, v in inner.items():
            offs.append((k, len(data)))
            data += v + b"\n"
        hdr = b" ".join(b"%d %d" % kv for kv in offs) + b"\n"
        raw = zlib.compress(hdr + data)
        objs[9] = (b"<< /Type /ObjStm /N %d /First %d /Filter /FlateDecode /Length %d >>\nstream\n"
                   % (len(inner), len(hdr), len(raw)) + raw + b"\nendstream")
        out += b"9 0 obj\n" + objs.pop(9) + b"\nendobj\n"
    for k, v in sorted(objs.items()):
        out += b"%d 0 obj\n" % k + v + b"\nendobj\n"
    out += b"trailer\n<< /Root 1 0 R /Size 20 >>\n%%EOF\n"
    return out


K100 = 25.4 / 72.0 * 100.0           # mm de obra por punto a 1:100


def test_pdf_lineas_escala_y_color():
    d = pdf_vec.parse(make_pdf(b"1 0 0 RG 0 0 m 72 0 l S 0 0 1 rg 10 10 20 20 re f"), 1, 100)
    assert set(d.layers) == {"PDF trazo #FF0000", "PDF relleno #0000FF"}
    (a, b), = [pl for pl in d.layers["PDF trazo #FF0000"]]
    assert a == pytest.approx((0, 0)) and b[0] == pytest.approx(72 * K100)     # 1 pulgada a 1:100 = 2540 mm
    assert b[0] == pytest.approx(2540.0)
    rect = d.layers["PDF relleno #0000FF"][0]
    assert len(rect) == 5 and rect[2] == pytest.approx((30 * K100, 30 * K100))
    assert any("Escala 1:100" in w for w in d.warnings)


def test_pdf_capas_oc_form_y_cm():
    """Capas del PDF (contenido opcional, como las saca AutoCAD), Form XObject con /Matrix y matriz cm."""
    form = b"0 0 m 10 0 l S"
    content = (b"/OC /oc1 BDC 2 0 0 2 0 0 cm 0 0 m 0 10 l S EMC "
               b"q 1 0 0 1 100 0 cm /Fm1 Do Q "
               b"BT /F1 12 Tf (texto) Tj ET")
    extra = {
        5: b"<< /Type /OCG /Name (MUROS) >>",
        6: b"<< /Type /XObject /Subtype /Form /BBox [0 0 50 50] /Matrix [1 0 0 1 0 5] /OC 7 0 R /Length "
           + str(len(form)).encode() + b" >>\nstream\n" + form + b"\nendstream",
        7: b"<< /Type /OCG /Name <FEFF00540041004200490051005500450053> >>",
    }
    d = pdf_vec.parse(make_pdf(content, extra, resources=b"/Properties << /oc1 5 0 R >> /XObject << /Fm1 6 0 R >>"),
                      1, 50)
    assert set(d.layers) == {"MUROS", "TABIQUES"}
    k = 25.4 / 72.0 * 50
    assert d.layers["MUROS"][0][1] == pytest.approx((0, 20 * k))              # cm ×2
    # el cm ×2 sigue (no hay q/Q alrededor), más el cm del q y la /Matrix del formulario
    a, b = d.layers["TABIQUES"][0]
    assert a == pytest.approx((200 * k, 10 * k)) and b == pytest.approx((220 * k, 10 * k))


def test_pdf_giro_curvas_objstm_y_sin_comprimir():
    content = b"0 0 m 0 100 100 100 100 0 c S"
    d = pdf_vec.parse(make_pdf(content, page_extra=b"/Rotate 90 ", compress=False, objstm=True), 1, 100)
    pl = d.layers["PDF trazo #000000"][0]
    assert len(pl) == pdf_vec.BEZIER_STEPS + 1
    # Rotate 90 (horario): (x, y) → (y, ancho − x)
    assert pl[0] == pytest.approx((0, 842 * K100)) and pl[-1] == pytest.approx((0, 742 * K100))


def test_pdf_escaneado_avisa_y_errores():
    img = b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /BitsPerComponent 8 /ColorSpace /DeviceGray " \
          b"/Length 1 >>\nstream\n\x00\nendstream"
    d = pdf_vec.parse(make_pdf(b"q 842 0 0 595 0 0 cm /Im1 Do Q", {5: img}, resources=b"/XObject << /Im1 5 0 R >>"))
    assert d.count == 0 and any("escaneado" in w for w in d.warnings)
    with pytest.raises(ValueError, match="página 2"):
        pdf_vec.parse(make_pdf(b""), 2)
    with pytest.raises(ValueError):
        pdf_vec.parse(b"no soy un pdf")
    with pytest.raises(ValueError):
        pdf_vec.parse(make_pdf(b""), 1, 0)


def test_pdf_page_count(tmp_path):
    p = tmp_path / "a.pdf"
    p.write_bytes(make_pdf(b"0 0 m 1 1 l S"))
    assert pdf_vec.page_count(str(p)) == 1
    assert pdf_vec.read(str(p), 1, 200).count == 1


# ---------------------------------------------------------------- DWG
def test_dwg_ordenes_y_busqueda(tmp_path):
    oda = tmp_path / "ODAFileConverter"
    oda.write_text("")
    assert dwg.is_oda(str(oda)) and not dwg.is_oda("/usr/bin/dwg2dxf")
    src = str(tmp_path / "obra" / "planta.dwg")
    cmd = dwg.command(str(oda), src, "/tmp/sal")
    assert cmd[1:] == [str(tmp_path / "obra"), "/tmp/sal", dwg.ODA_VERSION, "DXF", "0", "1", "planta.dwg"]
    assert dwg.command("/usr/bin/dwg2dxf", "/obra/p.dwg", "/s") == ["/usr/bin/dwg2dxf", "-y", "-o", os.path.join("/s", "p.dxf"),
                                                                    "/obra/p.dwg"]
    assert dwg.candidates(str(oda))[0] == str(oda)
    assert dwg.find("/no/existe", str(oda)) == str(oda)
    assert "ODA File Converter" in dwg.HOW_TO and "DXF" in dwg.HOW_TO


@pytest.mark.skipif(sys.platform.startswith("win"), reason="conversor falso en shell")
def test_dwg_convierte_con_dwg2dxf_falso(tmp_path):
    """Un «dwg2dxf» de mentira (copia un DXF): RedAire lo llama bien y lee el resultado."""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from test_dxf import ent, make
    src = tmp_path / "fuente.dxf"
    src.write_text(make(ent("LINE", (8, "MUROS"), (10, 0), (20, 0), (11, 5), (21, 0)), units=6))
    exe = tmp_path / "dwg2dxf"
    exe.write_text(f"#!/bin/sh\n# dwg2dxf -y -o SALIDA ENTRADA\ncp '{src}' \"$3\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    plano = tmp_path / "planta.dwg"
    plano.write_bytes(b"AC1032")
    out = dwg.convert(str(plano), str(exe), str(tmp_path / "sal"))
    assert out.endswith("planta.dxf") and os.path.exists(out)
    with pytest.raises(ValueError, match="conversor"):
        dwg.convert(str(plano), "")
    bad = tmp_path / "malo"
    bad.write_text("#!/bin/sh\necho roto >&2\nexit 1\n")
    bad.chmod(bad.stat().st_mode | stat.S_IEXEC)
    with pytest.raises(ValueError, match="no generó"):
        dwg.convert(str(plano), str(bad), str(tmp_path / "sal2"))


def test_dwg_conversor_de_redaire_primero(tmp_path, monkeypatch):
    """El conversor de RedAire (Rust, acadrust) va antes que el ODA y LibreDWG; el elegido a mano, antes que todo.
    Vive fuera del banco de trabajo (las actualizaciones no lo borran) y su versión es la de Cargo.toml."""
    monkeypatch.setattr(dwg, "data_dir", lambda: str(tmp_path / "datos"))
    oda = tmp_path / "ODAFileConverter"
    oda.write_text("")
    assert dwg.find("", str(oda)) == str(oda)
    own = dwg.own_path()
    os.makedirs(os.path.dirname(own))
    open(own, "w").close()
    assert dwg.candidates("", str(oda))[:2] == [own, str(oda)]
    assert dwg.find(str(oda), "") == str(oda)                  # lo elegido por el técnico manda
    assert dwg.is_own(own) and not dwg.is_oda(own) and dwg.label(own) == "conversor de RedAire"
    assert dwg.command(own, "/obra/p.dwg", "/s") == [own, "/obra/p.dwg", os.path.join("/s", "p.dxf")]
    assert dwg.asset_name("windows-x86_64") == "redaire-dwg2dxf-windows-x86_64.exe"
    assert dwg.own_url("linux-x86_64").endswith(f"/releases/download/{dwg.OWN_TAG}/redaire-dwg2dxf-linux-x86_64")
    cargo = open(os.path.join(ROOT, "tools", "redaire-dwg2dxf", "Cargo.toml"), encoding="utf-8").read()
    assert f'version = "{dwg.OWN_VERSION}"' in cargo
    from redaire import updater
    assert dwg.REPO == updater.REPO
    assert not os.path.abspath(dwg.data_dir()).startswith(updater.install_root())


@pytest.mark.skipif(sys.platform.startswith("win"), reason="conversor falso en shell")
def test_dwg_descarga_del_conversor(tmp_path, monkeypatch):
    """Descargar el conversor: se comprueba que arranca antes de dejarlo; si no, no queda nada a medias."""
    monkeypatch.setattr(dwg, "data_dir", lambda: str(tmp_path / "datos"))
    bueno = tmp_path / "bueno"
    bueno.write_text("#!/bin/sh\necho 'redaire-dwg2dxf 1.0.0 (acadrust)'\n")
    exe = dwg.download_own("file://" + str(bueno))
    assert exe == dwg.own_path() and os.access(exe, os.X_OK) and dwg.find() == exe
    malo = tmp_path / "malo"
    malo.write_text("<html>no es un programa</html>")
    os.remove(exe)
    with pytest.raises(ValueError, match="no arranca"):
        dwg.download_own("file://" + str(malo))
    assert os.listdir(os.path.dirname(dwg.own_path())) == []
    with pytest.raises(ValueError, match="no se pudo descargar"):
        dwg.download_own("file://" + str(tmp_path / "no_existe"))


def test_dwg_conversor_de_redaire_se_actualiza(tmp_path, monkeypatch):
    """Con un conversor de RedAire de otra versión, se trae el de esta y se borra el viejo; sin red, sigue el viejo."""
    monkeypatch.setattr(dwg, "data_dir", lambda: str(tmp_path / "datos"))
    assert dwg.update_own() == ("", "")                        # nunca descargado: lo ofrece el cuadro
    os.makedirs(dwg.data_dir())
    viejo = os.path.join(dwg.data_dir(), "redaire-dwg2dxf-0.9.0")
    open(viejo, "w").close()
    assert dwg.find() == viejo

    def falla():
        raise ValueError("sin red")
    exe, msg = dwg.update_own(falla)
    assert exe == viejo and "sigo con la que tenías" in msg and os.path.exists(viejo)

    def bien():
        open(dwg.own_path(), "w").close()
        return dwg.own_path()
    exe, msg = dwg.update_own(bien)
    assert exe == dwg.own_path() and "actualizado" in msg and not os.path.exists(viejo)
    assert dwg.update_own() == (dwg.own_path(), "") and dwg.find() == dwg.own_path()

def _conversor_compilado():
    exe = os.environ.get("REDAIRE_DWG2DXF") or os.path.join(ROOT, "tools", "redaire-dwg2dxf", "target", "release",
                                                             "redaire-dwg2dxf" + (".exe" if os.name == "nt" else ""))
    return exe if os.path.isfile(exe) else ""


@pytest.mark.skipif(not _conversor_compilado(), reason="sin el conversor de RedAire compilado (cargo build --release)")
def test_dwg_conversor_de_redaire_de_verdad(tmp_path):
    """El conversor de Rust de verdad: un DXF de prueba → DWG (acadrust) → DXF → lo que lee RedAire es lo mismo."""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import subprocess
    from test_dxf import ent, make
    from redaire.core import dxf
    exe = _conversor_compilado()
    src = tmp_path / "fuente.dxf"
    txt = make(ent("LINE", (8, "MUROS"), (10, 0), (20, 0), (11, 12), (21, 0))
               + ent("LINE", (8, "MUROS"), (10, 12), (20, 0), (11, 12), (21, 8))
               + ent("CIRCLE", (8, "PILARES"), (10, 6), (20, 4), (40, 0.2)), units=6)
    capas = "".join(ent("LAYER", (2, n), (70, 0), (62, 7), (6, "CONTINUOUS")) for n in ("0", "MUROS", "PILARES"))
    tablas = "0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLAYER\n70\n3\n" + capas + "0\nENDTAB\n0\nENDSEC\n"
    src.write_text(txt.replace("0\nSECTION\n2\nENTITIES", tablas + "0\nSECTION\n2\nENTITIES", 1))
    plano = tmp_path / "planta.dwg"
    r = subprocess.run([exe, str(src), str(plano)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert plano.read_bytes()[:4] == b"AC10"
    d = dxf.read(dwg.convert(str(plano), exe, str(tmp_path / "sal")))
    assert sorted(d.layers) == ["MUROS", "PILARES"] and len(d.layers["MUROS"]) == 2
    assert d.bbox(["MUROS"]) == pytest.approx((0, 0, 12000, 8000), abs=1)
    r = subprocess.run([exe, str(tmp_path / "no_existe.dwg"), str(tmp_path / "x.dxf")], capture_output=True, text=True)
    assert r.returncode == 2 and "no se pudo leer" in r.stderr

@pytest.mark.skipif(sys.platform.startswith("win"), reason="conversor falso en shell")
def test_dwg_cache_no_reconvierte(tmp_path, monkeypatch):
    """Sin carpeta de salida, el DXF va a la caché: el mismo DWG no se vuelve a convertir (cambiar de planta,
    contar plazas o pinchar dentro releen el plano), uno cambiado sí, un fallo no deja nada y solo se guardan
    los CACHE_MAX últimos."""
    monkeypatch.setattr(dwg.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    cuenta = tmp_path / "veces"
    exe = tmp_path / "dwg2dxf"
    exe.write_text(f"#!/bin/sh\necho x >> '{cuenta}'\necho DXF > \"$3\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    plano = tmp_path / "planta.dwg"
    plano.write_bytes(b"AC1032")
    a = dwg.convert(str(plano), str(exe))
    b = dwg.convert(str(plano), str(exe))
    assert a == b and a.startswith(dwg.cache_root()) and cuenta.read_text().count("x") == 1
    plano.write_bytes(b"AC1032 cambiado")
    os.utime(plano, ns=(1, 2_000_000_000_000_000_000))
    c = dwg.convert(str(plano), str(exe))
    assert c != a and cuenta.read_text().count("x") == 2
    bad = tmp_path / "malo"
    bad.write_text("#!/bin/sh\nexit 1\n")
    bad.chmod(bad.stat().st_mode | stat.S_IEXEC)
    with pytest.raises(ValueError):
        dwg.convert(str(plano), str(bad))
    assert not os.path.exists(dwg.cache_dir(str(plano), str(bad)))
    for i in range(dwg.CACHE_MAX + 3):
        p = tmp_path / f"p{i}.dwg"
        p.write_bytes(b"AC1032")
        dwg.convert(str(p), str(exe))
    assert len(os.listdir(dwg.cache_root())) == dwg.CACHE_MAX


# ---------------------------------------------------------------- IFC: corte de mallas (sin ifcopenshell)
def box(x0, y0, z0, x1, y1, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    f = [t for a, b, c, d in q for t in ((a, b, c), (a, c, d))]
    return v, f


def test_corte_de_una_caja():
    v, f = box(0, 0, 0, 4000, 200, 3000)
    polys = ifc_plan.section(v, f, 1000)
    assert len(polys) == 1
    pl = polys[0]
    assert pl[0] == pytest.approx(pl[-1]) and len(pl) == 5                     # cerrado y sin puntos alineados
    assert abs(ifc_plan.area(pl[:-1])) == pytest.approx(4000 * 200)
    assert ifc_plan.section(v, f, 3500) == []
    assert ifc_plan.biggest_closed(polys) is not None


def test_envolvente_convexa():
    h = ifc_plan.hull([(0, 0), (10, 0), (10, 5), (0, 5), (5, 2)])
    assert len(h) == 4 and abs(ifc_plan.area(h)) == pytest.approx(50)


# ---------------------------------------------------------------- IFC real (ifcopenshell)
def make_ifc(path):
    """IFC4 en metros: dos plantas (−3,20 y 0,00) con un muro, un pilar, una viga y un espacio cada una."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    api = pytest.importorskip("ifcopenshell.api")
    np = pytest.importorskip("numpy")
    f = ifcopenshell.file(schema="IFC4")
    proj = api.run("root.create_entity", f, ifc_class="IfcProject", name="Prueba")
    api.run("unit.assign_unit", f, units=[api.run("unit.add_si_unit", f, unit_type="LENGTHUNIT")])
    ctx = api.run("context.add_context", f, context_type="Model")
    body = api.run("context.add_context", f, context_type="Model", context_identifier="Body",
                   target_view="MODEL_VIEW", parent=ctx)
    site = api.run("root.create_entity", f, ifc_class="IfcSite", name="Sitio")
    bld = api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Edificio")
    api.run("aggregate.assign_object", f, products=[site], relating_object=proj)
    api.run("aggregate.assign_object", f, products=[bld], relating_object=site)

    def mat(x, y, z):
        return np.array([[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1.0]])

    for name, z in (("Sotano -1", -3.2), ("Planta baja", 0.0)):
        s = api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name=name)
        s.Elevation = z
        api.run("geometry.edit_object_placement", f, product=s, matrix=mat(0, 0, z))
        api.run("aggregate.assign_object", f, products=[s], relating_object=bld)

        def put(el, rep, x=0.0, y=0.0, dz=0.0, contain=True):
            api.run("geometry.assign_representation", f, product=el, representation=rep)
            api.run("geometry.edit_object_placement", f, product=el, matrix=mat(x, y, z + dz))
            if contain:
                api.run("spatial.assign_container", f, products=[el], relating_structure=s)
            else:
                api.run("aggregate.assign_object", f, products=[el], relating_object=s)

        w = api.run("root.create_entity", f, ifc_class="IfcWall", name="Muro")
        put(w, api.run("geometry.add_wall_representation", f, context=body, length=10, height=3, thickness=0.2))
        c = api.run("root.create_entity", f, ifc_class="IfcColumn", name="P1")
        prof = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=0.4, YDim=0.3)
        put(c, api.run("geometry.add_profile_representation", f, context=body, profile=prof, depth=3), 5, 3)
        b = api.run("root.create_entity", f, ifc_class="IfcBeam", name="V1")
        put(b, api.run("geometry.add_wall_representation", f, context=body, length=6, height=0.5, thickness=0.3),
            0, 5, 2.5)
        sp = api.run("root.create_entity", f, ifc_class="IfcSpace", name="L1")
        sp.LongName = "Cuarto de basuras"
        put(sp, api.run("geometry.add_wall_representation", f, context=body, length=4, height=2.8, thickness=3),
            1, 0.2, contain=False)
    f.write(str(path))
    return path


def test_ifc_planta_cortada_vigas_pilares_y_espacios(tmp_path):
    p = make_ifc(tmp_path / "edificio.ifc")
    sts = ifc_plan.storeys(str(p))
    assert [(n, round(z)) for n, z, g in sts] == [("Sotano -1", -3200), ("Planta baja", 0)]
    plan = ifc_plan.read(str(p), sts[0][2])
    assert plan.storey == "Sotano -1" and plan.elevation == pytest.approx(-3200)
    lay = plan.drawing.layers
    assert set(lay) == {"IFC muros", "IFC pilares", ifc_plan.BEAM_LAYER, ifc_plan.SPACE_LAYER}
    muro = lay["IFC muros"][0]
    assert abs(ifc_plan.area(muro[:-1])) == pytest.approx(10000 * 200)
    kinds = {m.kind: m for m in plan.members}
    assert kinds["pilar"].z0 == pytest.approx(0) and kinds["pilar"].z1 == pytest.approx(3000)
    assert kinds["viga"].z0 == pytest.approx(2500) and kinds["viga"].z1 == pytest.approx(3000)
    assert abs(ifc_plan.area(kinds["pilar"].poly)) == pytest.approx(400 * 300)
    sp, = plan.spaces
    assert sp.name == "L1 Cuarto de basuras" and abs(ifc_plan.area(sp.poly)) == pytest.approx(4000 * 3000)
    # corte por encima del muro: solo la viga (proyección) y el espacio a media altura
    alto = ifc_plan.read(str(p), storey_name="Planta baja", cut_h=3500)
    assert "IFC muros" not in alto.drawing.layers and ifc_plan.BEAM_LAYER in alto.drawing.layers
    with pytest.raises(ValueError, match="no encuentro"):
        ifc_plan.read(str(p), storey_name="Ático")


# ---------------------------------------------------------------- GUI (FreeCAD simulado)
@pytest.fixture()
def gui():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_planta_con_plano_pdf_y_recarga(gui, tmp_path):
    import FreeCAD as App
    from redaire.gui import floors
    p = tmp_path / "planta.pdf"
    p.write_bytes(make_pdf(b"0 0 m 72 0 l S 0 0 m 0 72 l S"))
    doc = App.newDocument("pdf")
    f = floors.make_floor(doc, "Planta baja", 0)
    assert floors.plan_kind(str(p)) == "PDF" and floors.plan_kind("x.DWG") == "DWG"
    d = floors.load_plan(f, str(p), "auto", None, {"pagina": 1, "escala": 50})
    assert f.TipoPlano == "PDF" and floors.plan_options(f) == {"pagina": 1, "escala": 50}
    assert d.count == 2 and floors.template_of(f) is not None
    assert "plano PDF" in floors.plan_message(f, d)
    floors.reload(f)                                    # recuerda página y escala
    assert sum(floors.is_template(o) for o in doc.Objects) == 1
    tpl = floors.template_of(f)
    xs = [v.Point.x for w in tpl.Shape.children for v in w.Vertexes]
    assert max(xs) == pytest.approx(25.4 * 50)          # 72 pt = 1 pulgada a 1:50


def test_planta_con_plano_ifc_crea_vigas_pilares_y_locales(gui, tmp_path):
    p = make_ifc(tmp_path / "edificio.ifc")
    import FreeCAD as App
    from redaire.gui import floors, objects, structure_tool, zonas
    doc = App.newDocument("ifc")
    f = floors.make_floor(doc, "Sótano 1", -3500)
    opts = {"planta": "Sotano -1", "planta_guid": "", "corte": 1000, "vigas": True, "locales": True}
    d = floors.load_plan(f, str(p), "auto", None, opts)
    assert f.TipoPlano == "IFC" and d.creado == {"vigas": 1, "pilares": 1, "locales": 1}
    els = [o for o in doc.Objects if objects.proxy_type(o) == structure_tool.TYPE]
    viga = next(o for o in els if o.Tipo == "viga")
    assert viga.Techo == pytest.approx(-3500 + 3000) and viga.Descuelgue == pytest.approx(500)
    room, = zonas.rooms(doc)
    assert room.Label == "L1 Cuarto de basuras" and room.Planta == "Sótano 1"
    assert room.Puntos[0].z == pytest.approx(-3500 + 5)
    msg = floors.plan_message(f, d)
    assert "1 locales" in msg and "Datos de los locales" in msg
    floors.reload(f)                                    # vuelve a leer: pone al día, no duplica
    assert len(zonas.rooms(doc)) == 1
    assert len([o for o in doc.Objects if objects.proxy_type(o) == structure_tool.TYPE]) == 2


def test_cuadros_pdf_ifc_y_dwg(gui, tmp_path, monkeypatch):
    """Los cuadros guiados devuelven lo elegido (FreeCAD simulado: exec acepta)."""
    import FreeCAD as App
    from redaire.gui import floors
    from redaire.gui.qt import QtWidgets as QW
    monkeypatch.setattr(QW.QDialog, "exec", lambda self: 1)
    p = tmp_path / "planta.pdf"
    p.write_bytes(make_pdf(b"0 0 m 72 0 l S"))
    doc = App.newDocument("cuadros")
    f = floors.make_floor(doc, "Planta baja", 0)
    assert floors.ask_plan_options(str(p), f) == {"pagina": 1, "escala": 100.0}
    assert floors.ask_plan_options(str(tmp_path / "a.dxf"), f) == {}
    # DWG sin conversor: el cuadro explica y, si no se elige nada, se cancela
    monkeypatch.setattr(floors, "dwg_converter", lambda: "")
    monkeypatch.setattr(QW.QDialog, "exec", lambda self: 0)
    assert floors.ask_plan_options(str(tmp_path / "a.dwg"), f) is None
    monkeypatch.setattr(floors, "dwg_converter", lambda: "/opt/ODAFileConverter")
    assert floors.ask_plan_options(str(tmp_path / "a.dwg"), f) == {"conversor": "/opt/ODAFileConverter"}
    # sin conversor: «Descargar el conversor de RedAire» lo trae con un clic y el cuadro se cierra con él
    monkeypatch.setattr(floors, "dwg_converter", lambda: "")
    monkeypatch.setattr(floors, "download_own_converter", lambda: "/datos/RedAire/bin/redaire-dwg2dxf-1.0.0")

    def pulsa_descargar(self):
        b = next(b for b in self.findChildren(QW.QPushButton) if "conversor de RedAire" in b.text())
        b.click()
        return self.result()
    monkeypatch.setattr(QW.QDialog, "exec", pulsa_descargar)
    assert floors.ask_plan_options(str(tmp_path / "a.dwg"), f) == {"conversor": "/datos/RedAire/bin/redaire-dwg2dxf-1.0.0"}
    pytest.importorskip("ifcopenshell")
    ip = make_ifc(tmp_path / "e.ifc")
    monkeypatch.setattr(QW.QDialog, "exec", lambda self: 1)
    sot = floors.make_floor(doc, "Sótano 1", -3200)
    o = floors.ask_plan_options(str(ip), sot)
    assert o["planta"] == "Sotano -1" and o["corte"] == 1000 and o["vigas"] and o["locales"]


def test_actualizar_acadrust(tmp_path, monkeypatch):
    """El script de la revisión semanal sube acadrust, el conversor y RedAire, y lo anota (sobre una copia)."""
    import importlib.util
    import shutil
    for rel in ("tools/redaire-dwg2dxf/Cargo.toml", "tools/redaire-dwg2dxf/src/main.rs", "redaire/core/dwg.py",
                "package.xml", "redaire/__init__.py", "CHANGELOG.md"):
        os.makedirs(tmp_path / os.path.dirname(rel), exist_ok=True)
        shutil.copy(os.path.join(ROOT, rel), tmp_path / rel)
    spec = importlib.util.spec_from_file_location("act", os.path.join(ROOT, "tools", "redaire-dwg2dxf",
                                                                       "actualizar_acadrust.py"))
    act = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(act)
    monkeypatch.setattr(act, "ROOT", str(tmp_path))
    old = act.current_acadrust()
    assert act.update(old) == ""
    conv = act.update("9.9.9", "2030-01-01")
    assert conv and act.current_acadrust() == "9.9.9"
    assert f'version = "{conv}"' in (tmp_path / "tools/redaire-dwg2dxf/Cargo.toml").read_text(encoding="utf-8")
    assert "(acadrust 9.9.9)" in (tmp_path / "tools/redaire-dwg2dxf/src/main.rs").read_text(encoding="utf-8")
    assert f'OWN_VERSION = "{conv}"' in (tmp_path / "redaire/core/dwg.py").read_text(encoding="utf-8")
    pkg = (tmp_path / "package.xml").read_text(encoding="utf-8")
    v = pkg.split("<version>")[1].split("<")[0]
    from redaire import __version__
    assert v != __version__
    assert f'__version__ = "{v}"' in (tmp_path / "redaire/__init__.py").read_text(encoding="utf-8")
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8").startswith(f"# Cambios de RedIFC (RedAire y RedAgua)\n\n## {v} — 2030-01-01")
    assert "(acadrust " + old + ")" in open(os.path.join(ROOT, "tools/redaire-dwg2dxf/src/main.rs"), encoding="utf-8").read()
