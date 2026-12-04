# SPDX-License-Identifier: GPL-3.0-or-later
"""Incidencias en BCF 2.1 (BIM Collaboration Format, buildingSMART): un .bcfzip que abren BIMcollab, Solibri,
Navisworks, Revit (con complemento), BlenderBIM/Bonsai o usBIM.

Cada incidencia (un choque, un paso de muro) es un *topic* con su título, tipo, estado, descripción y un punto
de vista: cámara en perspectiva mirando al punto y los GlobalId IFC de los elementos implicados (los del IFC de
RedAire son estables, así que la incidencia sigue apuntando a su conducto en las siguientes entregas).

Coordenadas de BCF en metros (las de RedAire, en mm, se dividen entre 1000).
"""
from __future__ import annotations

import datetime as _dt
import uuid
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape


@dataclass
class Topic:
    title: str
    point: Tuple[float, float, float]          # mm
    description: str = ""
    topic_type: str = "Clash"
    status: str = "Open"
    labels: Sequence[str] = ()
    components: Sequence[str] = ()             # GlobalId IFC de los elementos
    guid: str = field(default_factory=lambda: str(uuid.uuid4()))
    distance: float = 4000.0                   # mm de la cámara al punto


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _markup(t: Topic, author: str, vp_guid: str) -> str:
    labels = "".join(f"<Labels>{escape(lb)}</Labels>" for lb in t.labels)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Markup xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<Topic Guid="{t.guid}" TopicType="{escape(t.topic_type)}" TopicStatus="{escape(t.status)}">'
            f"<Title>{escape(t.title)}</Title>{labels}<CreationDate>{_now()}</CreationDate>"
            f"<CreationAuthor>{escape(author)}</CreationAuthor>"
            f"<Description>{escape(t.description)}</Description></Topic>"
            f'<Viewpoints Guid="{vp_guid}"><Viewpoint>viewpoint.bcfv</Viewpoint></Viewpoints>'
            "</Markup>\n")


def _viewpoint(t: Topic, vp_guid: str) -> str:
    x, y, z = (c / 1000.0 for c in t.point)
    d = t.distance / 1000.0
    # cámara desde arriba y en diagonal (como una isométrica), mirando al punto
    cx, cy, cz = x - d * 0.6, y - d * 0.6, z + d * 0.55
    dx, dy, dz = x - cx, y - cy, z - cz
    n = (dx * dx + dy * dy + dz * dz) ** 0.5
    dx, dy, dz = dx / n, dy / n, dz / n
    ux, uy, uz = -dz * dx, -dz * dy, dx * dx + dy * dy          # arriba perpendicular a la dirección
    m = (ux * ux + uy * uy + uz * uz) ** 0.5 or 1.0
    comps = "".join(f'<Component IfcGuid="{escape(g)}"/>' for g in t.components if g)
    sel = f"<Components><Selection>{comps}</Selection><Visibility DefaultVisibility=\"true\"/></Components>" \
        if comps else "<Components><Visibility DefaultVisibility=\"true\"/></Components>"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<VisualizationInfo Guid="{vp_guid}">{sel}'
            "<PerspectiveCamera>"
            f"<CameraViewPoint><X>{cx:.4f}</X><Y>{cy:.4f}</Y><Z>{cz:.4f}</Z></CameraViewPoint>"
            f"<CameraDirection><X>{dx:.6f}</X><Y>{dy:.6f}</Y><Z>{dz:.6f}</Z></CameraDirection>"
            f"<CameraUpVector><X>{ux / m:.6f}</X><Y>{uy / m:.6f}</Y><Z>{uz / m:.6f}</Z></CameraUpVector>"
            "<FieldOfView>60</FieldOfView></PerspectiveCamera></VisualizationInfo>\n")


def write(path: str, topics: List[Topic], project: str = "RedAire", author: str = "RedAire",
          project_guid: Optional[str] = None) -> str:
    """Escribe el .bcfzip (BCF 2.1)."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bcf.version", '<?xml version="1.0" encoding="UTF-8"?>\n'
                                  '<Version VersionId="2.1"><DetailedVersion>2.1</DetailedVersion></Version>\n')
        z.writestr("project.bcfp", '<?xml version="1.0" encoding="UTF-8"?>\n'
                                   f'<ProjectExtension><Project ProjectId="{project_guid or uuid.uuid4()}">'
                                   f"<Name>{escape(project)}</Name></Project>"
                                   "<ExtensionSchema></ExtensionSchema></ProjectExtension>\n")
        for t in topics:
            vp = str(uuid.uuid4())
            z.writestr(f"{t.guid}/markup.bcf", _markup(t, author, vp))
            z.writestr(f"{t.guid}/viewpoint.bcfv", _viewpoint(t, vp))
    return path


def read_titles(path: str) -> List[str]:
    """Títulos de los topics de un .bcfzip (para comprobar)."""
    import re
    out = []
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith("markup.bcf"):
                m = re.search(r"<Title>(.*?)</Title>", z.read(n).decode("utf-8"))
                out.append(m.group(1) if m else "")
    return out
