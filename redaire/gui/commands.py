# SPDX-License-Identifier: GPL-3.0-or-later
"""Comandos del banco de trabajo (barra de herramientas y menú)."""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui

from ..core.geom import nearest_endpoint, snap_on_segment
from . import objects
from .qt import QtWidgets


def _wt_message(parent, title, text, command="", warning=False):
    """Aviso con «? Ayuda» (whatsthis.message); el botón en marcha da la ficha si no se indica."""
    from .whatsthis import message
    if not command:
        try:
            from .commands import _CURRENT
            command = _CURRENT[0]
        except Exception:
            pass
    return message(parent, title, text, command, warning)

def _picked_endpoints():
    """Extremos de arista más cercanos a cada punto pinchado (Ctrl+clic para varios)."""
    pts = []
    for sel in Gui.Selection.getSelectionEx():
        for sub, picked in zip(sel.SubObjects, sel.PickedPoints):
            if sub.ShapeType == "Vertex":
                pts.append(sub.Point)
            elif sub.ShapeType == "Edge":
                ends = [v.Point for v in sub.Vertexes]
                p = nearest_endpoint(picked, ends)
                pts.append(App.Vector(p))
    return pts


def _picked_on_route(end_tol=300.0):
    """Puntos para terminales: extremo cercano o proyección sobre el tramo pinchado."""
    pts = []
    for sel in Gui.Selection.getSelectionEx():
        for sub, picked in zip(sel.SubObjects, sel.PickedPoints):
            if sub.ShapeType == "Vertex":
                pts.append(sub.Point)
            elif sub.ShapeType == "Edge":
                a, b = sub.Vertexes[0].Point, sub.Vertexes[-1].Point
                pts.append(App.Vector(*snap_on_segment(tuple(picked), tuple(a), tuple(b), end_tol)))
    return pts


def _mark(key: str) -> None:
    """Paso del panel Pasos hecho (los que no dejan rastro en el modelo)."""
    try:
        from . import guide_panel
        guide_panel.mark(App.ActiveDocument, key)
    except Exception:
        pass


def auto_calculate(doc, show=True):
    """Calcula como un paso de deshacer (o dentro del paso de la operación que lo pide). Ver _auto_calculate."""
    with objects.undo_step(doc, "Calcular"):
        return _auto_calculate(doc, show)


def _auto_calculate(doc, show=True):
    """Crea la red si hace falta, enlaza elementos, recalcula y muestra resultados.

    Si hay líneas que no son de ninguna red (y no hay red automática que las recoja), crea una
    red automática para ellas, **una por circuito** (impulsión, retorno...: propiedad
    RedAireCircuito de cada línea): así se pueden dibujar varios circuitos en el mismo documento.
    Devuelve la primera red (o None si no hay ruta dibujada).
    """
    nets = _networks(doc)
    # una red automática por circuito de las líneas libres (las sin circuito, a la de siempre)
    have = set()
    for n in nets:
        if getattr(n, "LineasAuto", False):
            own = getattr(n, "SistemaLineas", "") or ""
            have |= {own} if own else {"", getattr(n, "TipoRed", "") or ""}
    for tag in sorted({objects.line_system(o) for o in objects.auto_lines(doc)} - have):
        nets.append(objects.make_auto_network(doc, tag))
    for n in list(nets):                             # dos ventiladores del mismo circuito, cada uno con sus
        nets += objects.split_by_fan(doc, n)         # conductos (2 redes de extracción por planta): 2 redes
    nets += objects.orphan_fan_networks(doc)         # y el ventilador de otra planta con sus conductos sueltos
    if not nets:
        return None
    from .floors import name_networks_by_floor
    name_networks_by_floor(doc)                      # Planta de cada red desde las plantas del documento
    for n in nets:
        objects.sync_network(n)
        n.touch()
    for r in doc.Objects:
        if objects.proxy_type(r) == "RedAire_Recovery":
            objects.link_recovery(r)
            r.touch()
    doc.recompute()
    from . import inspect_tool                       # si las marcas de avisos están puestas, se rehacen
    if doc.getObject(inspect_tool.MARKS) is not None:
        inspect_tool.show_marks(doc, True)
    if show and App.GuiUp:
        from .panels import show_results
        show_results(nets[0])
    for n in nets:
        App.Console.PrintMessage(f"RedAire {n.Label}: {n.Estado}\n")
    if App.GuiUp:                                    # qué toca ahora, a la vista
        try:
            from . import guide_panel
            guide_panel.refresh()
        except Exception:
            pass
        hint = next_hint(doc)
        if hint:
            _status(hint)
    return nets[0]


def _status(msg: str, ms: int = 15000) -> None:
    """Frase para el técnico en la barra de estado (se ve sin abrir nada)."""
    try:
        Gui.getMainWindow().statusBar().showMessage("RedAire · " + msg, ms)
    except Exception:
        pass


def next_hint(doc) -> str:
    """«Siguiente: …» del panel Pasos, para la barra de estado tras cada cálculo."""
    try:
        from . import guide_panel
        from ..core import guide
        st = guide_panel.state(doc)
        amb = guide_panel._ambiente(doc)
        nxt = guide.next_step(st, amb)
        if all(guide.done_steps(st)[s.key] for s in guide.steps_for(amb) if not s.optional):
            return "Todos los pasos hechos: revisa los avisos y saca el informe y el BC3."
        return f"Siguiente paso: {nxt.title}. {nxt.help}"
    except Exception:
        return ""


def _networks(doc):
    """Objetos RedConductos del documento."""
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]


_CURRENT = [""]          # botón de RedAire en marcha: sus avisos llevan su «? Ayuda»


def _warn(msg, command: str = ""):
    """Aviso modal al usuario, con el «? Ayuda» de la herramienta que lo da."""
    from .whatsthis import message
    message(Gui.getMainWindow(), "RedAire", msg, command or _CURRENT[0], warning=True)


def _info(title: str, msg: str, command: str = ""):
    from .whatsthis import message
    message(Gui.getMainWindow(), title, msg, command or _CURRENT[0])


class _Cmd:
    """Base de los comandos: icono, texto de menú y tooltip; activo si hay documento abierto."""
    ICON = ""
    MENU = ""
    TIP = ""

    ACCEL = ""     # atajo de teclado (secuencias de dos teclas, como en FreeCAD: "R, T")
    # Deshacer: cada botón es UN paso de Ctrl+Z con su nombre de menú, cálculo incluido. "lazy": el paso se abre
    # cuando la herramienta toca el documento (no deja pasos vacíos); "eager": todo lo que hace el botón; "": nada.
    UNDO = "lazy"

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        act = cls.__dict__.get("Activated")
        if act is None or getattr(act, "_undo", False):
            return

        def Activated(self, *a, _act=act, **k):
            mode = type(self).UNDO
            _CURRENT[0] = next((n for n, c in COMMANDS.items() if c is self), "")
            if not mode:
                return _act(self, *a, **k)
            with objects.undo_step(App.ActiveDocument, self.MENU or type(self).__name__, lazy=mode != "eager"):
                return _act(self, *a, **k)
        Activated._undo = True
        Activated.__doc__ = act.__doc__
        cls.Activated = Activated

    def GetResources(self):
        """Recursos del comando para FreeCAD (icono, menú, tooltip y atajo)."""
        res = {"Pixmap": objects.icon(self.ICON), "MenuText": self.MENU, "ToolTip": self.TIP}
        if self.ACCEL:
            res["Accel"] = self.ACCEL
        return res

    def IsActive(self):
        """Activo solo con un documento abierto."""
        return App.ActiveDocument is not None


def _undo_place(f):
    """place(pt) de los botones que piden un clic: colocar y calcular es UN paso de deshacer."""
    import functools

    @functools.wraps(f)
    def w(self, *a, **k):
        with objects.undo_step(App.ActiveDocument, self.MENU):
            return f(self, *a, **k)
    return w


def _not_in_garage(doc) -> bool:
    """Herramientas de climatización (fancoil, difusor, flexible, recuperador): no se usan en un garaje."""
    if doc is None:
        return False
    try:
        from . import ambientes
        return ambientes.current(doc) != "garaje"
    except Exception:
        return True


class CmdRoute(_Cmd):
    """Dibujar conducto con el ratón (estilo 3skeng): altura de trabajo, ejes, montantes y tes."""
    ICON = "RedAire_Route.svg"
    MENU = "Dibujar conducto"
    ACCEL = "R, T"
    TIP = ("Dibuja el conducto pinchando puntos: 1) la boca del ventilador o el final de un conducto, "
           "2) cada cambio de dirección. Se alinea solo con X/Y; U/D montante; Enter o Esc termina y "
           "calcula. El panel te dice en cada momento qué hacer.")

    def Activated(self):
        """Arranca la herramienta de trazado."""
        from . import route_tool
        route_tool.start()


class CmdBranch(_Cmd):
    """Sacar un ramal: como Dibujar conducto, pero el primer clic tiene que caer sobre un conducto (te)."""
    ICON = "RedAire_Branch.svg"
    MENU = "Sacar ramal (te)"
    TIP = ("Pincha SOBRE un conducto donde sale el ramal (ahí se pone la te) y luego los puntos del "
           "ramal. Enter o Esc termina y calcula.")

    def Activated(self):
        """Arranca la herramienta de trazado en modo ramal."""
        from . import route_tool
        route_tool.start(mode="ramal")


class CmdGuide(_Cmd):
    """Panel «Pasos»: el modo guiado para dibujar una red (qué toca ahora y un botón para hacerlo)."""
    ICON = "RedAire_Guide.svg"
    MENU = "Pasos: dibujar la red guiado"
    TIP = ("Abre el panel de pasos: equipo → conducto → ramales → rejillas → calcular → revisar. "
           "Resalta el que toca y cada paso es un botón.")

    def IsActive(self):
        """Siempre activo (también sin documento: dice que abras uno)."""
        return True

    def Activated(self):
        from . import guide_panel
        guide_panel.start()


class CmdPlace(_Cmd):
    """Colocar difusores/rejillas en el techo y conectarlos al conducto más cercano (como Revit)."""
    ICON = "RedAire_Place.svg"
    MENU = "Colocar y conectar terminales"
    TIP = ("Pincha donde va cada difusor o rejilla (a la altura del falso techo): se conecta solo al "
           "conducto más cercano con su te, ramal y bajada. Retroceso deshace, Esc termina y calcula.")

    def Activated(self):
        """Arranca la herramienta de colocación."""
        from . import place_tool
        place_tool.start()


class CmdSeries(_Cmd):
    """Terminales en conducto: N rejillas o difusores repartidos en el conducto que se pincha."""
    ICON = "RedAire_Series.svg"
    MENU = "Terminales en conducto"
    ACCEL = "R, R"
    TIP = ("Pincha el conducto y pon de golpe N rejillas en su lateral o N difusores en el falso "
           "techo, repartidos y ya conectados (como en EasyDuct).")

    def Activated(self):
        """Abre el panel con los conductos seleccionados."""
        from . import series_tool
        series_tool.start()


class CmdReport(_Cmd):
    """Calcular e informe: calcula todas las redes y abre el informe HTML (listado y mediciones)."""
    ICON = "RedAire_Report.svg"
    MENU = "Calcular e informe"
    ACCEL = "R, C"
    TIP = ("Calcula todas las redes del documento y abre un informe (resumen, avisos, tramos con el camino "
           "crítico primero, piezas, terminales y mediciones UNE). Se imprime a PDF desde el navegador.")

    def Activated(self):
        """Calcula, escribe <documento>_informe.html junto al archivo y lo abre."""
        path = calculate_and_report(App.ActiveDocument)
        if path is None:
            _warn("No hay ninguna red calculada: dibuja la ruta y coloca los terminales.")
        else:
            _mark("informe")


class CmdAllDocs(_Cmd):
    """Toda la documentación de una vez: informe, BC3, DXF por planta e IFC (gui/all_docs.py)."""
    ICON = "RedAire_AllDocs.svg"
    MENU = "Toda la documentación"
    TIP = ("Un solo cuadro (carpeta y qué sale): calcula y saca el informe, el BC3, un DXF por planta y el IFC con "
           "las opciones de siempre, y al final te dice qué ha salido y qué no. Para elegir plantas, capas u "
           "opciones, usa el botón de cada uno.")

    def Activated(self):
        from . import all_docs
        doc = App.ActiveDocument
        if not _networks(doc):
            _warn("Aún no hay ninguna red: dibuja el conducto (Pasos o R, T); la documentación sale de lo calculado.")
            return
        all_docs.dialog(doc)


class CmdWorkshop(_Cmd):
    """Despiece de taller y lista de materiales (HTML para imprimir y CSV para Excel)."""
    ICON = "RedAire_Workshop.svg"
    MENU = "Despiece de taller y materiales"
    ACCEL = "R, F"
    TIP = ("Calcula todas las redes y saca la lista de materiales (chapa por espesor, tubo por Ø, piezas, "
           "manguitos, cuelgues, rejillas) y el despiece de piezas con marca, medidas, espesor y peso.")

    def Activated(self):
        if workshop_files(App.ActiveDocument) is None:
            _warn("No hay ninguna red calculada: dibuja la ruta y coloca los terminales.")


class CmdLabels(_Cmd):
    """Etiquetas de planta (textos en el modelo) y DXF de la red por planta para GstarCAD/AutoCAD."""
    ICON = "RedAire_Labels.svg"
    MENU = "Etiquetas y plano DXF"
    ACCEL = "R, E"
    TIP = ("Cuadro guiado: eliges plantas, capas y carpeta, y sale un DXF por planta en las coordenadas del plano "
           "de arquitectura (para insertarlo como referencia): conductos con su contorno, flechas y marcas cortas, "
           "montantes, ventiladores, silenciadores y compuertas, zona de garaje, vigas y pilares, detección CO/NO₂, "
           "cuadros, admisión natural y, si quieres, las zonas Voronoi y el CFD; cada cosa en su capa RA_* y la "
           "leyenda aparte. También pone los rótulos en el modelo.")

    def Activated(self):
        from .export_dialog import dxf_dialog
        if dxf_dialog(App.ActiveDocument):
            _mark("planos")


class CmdSheet(_Cmd):
    """Láminas con cajetín en PDF y DXF, una por planta."""
    ICON = "RedAire_Sheet.svg"
    MENU = "Planos con cajetín (PDF)"
    ACCEL = "R, M"
    TIP = ("Calcula las redes y saca una lámina por planta (A3 a A0, escala normalizada elegida sola) con la "
           "arquitectura, los conductos con sus flechas de sentido del aire, las marcas, la leyenda y el "
           "cajetín (obra, plano, escala, fecha, empresa y firma a la derecha), en PDF y en DXF a escala de "
           "papel. Empresa y autor salen de las propiedades del documento (Empresa, Creado por).")

    def Activated(self):
        doc = App.ActiveDocument
        from .organizer import scenes as _scenes
        scs = _scenes(doc)
        chosen = None
        if scs:                                           # con escenas guardadas: láminas por planta o por escena
            from .qt import QtWidgets
            opts = ["Una por planta", "Una por escena (todas)"] + [f"Escena: {s.get('nombre', '')}" for s in scs]
            item, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAire · Láminas",
                                                      "¿Qué láminas saco?", opts, 0, False)
            if not ok:
                return
            if item == opts[1]:
                chosen = scs
            elif item.startswith("Escena: "):
                chosen = [s for s in scs if s.get("nombre") == item[len("Escena: "):]]
        if plan_sheets(doc, scenes=chosen) is None:
            _warn("No hay ninguna red calculada: dibuja la ruta y coloca los terminales.")
            return
        _mark("laminas")


class CmdJoint(_Cmd):
    """Plano conjunto: arquitectura en gris y las instalaciones de todos los bancos en color (gui/conjunto.py)."""
    ICON = "RedAire_Joint.svg"
    MENU = "Plano conjunto (arquitectura en gris)"
    TIP = ("Por cada planta, un DXF y un PDF con el plano de arquitectura en gris y encima las instalaciones de RedAire y "
           "RedAgua, cada sistema en su color y con su leyenda. Eliges plantas, sistemas, colores, tono de gris y escala. "
           "El archivo del arquitecto no se toca.")

    def Activated(self):
        from .conjunto import dialogo
        if dialogo(App.ActiveDocument):
            _mark("conjunto")


class CmdText(_Cmd):
    """Texto libre en el plano (como «Insertar texto» de EasyDuct), guiado."""
    ICON = "RedAire_Text.svg"
    MENU = "Texto en el plano"
    ACCEL = "R, 3"
    TIP = ("Escribe el texto (varias líneas), elige tamaño y giro y pincha dónde va; cada clic pone otro igual, Esc "
           "termina. Sale en la vista, en el DXF de la planta (capa RA_TEXTOS) y en las láminas con cajetín.")

    def Activated(self):
        from .annot_tool import start_text
        start_text(App.ActiveDocument)


class CmdDimension(_Cmd):
    """Medir y acotar en el plano (como «Medir» y «Poner cota» de EasyDuct), guiado."""
    ICON = "RedAire_Dimension.svg"
    MENU = "Medir y acotar"
    ACCEL = "R, 4"
    TIP = ("Pincha dos puntos (se enganchan a la plantilla) y RedAire te dice la distancia; el tercer clic coloca "
           "la línea de cota. «Solo medir» no deja cota. Las cotas salen en la vista, en el DXF de la planta (capa "
           "RA_COTAS) y en las láminas con cajetín.")

    def Activated(self):
        from .annot_tool import start_dim
        start_dim(App.ActiveDocument)


class CmdLibrary(_Cmd):
    """Biblioteca propia de rejillas y ventiladores (como las bibliotecas de EasyDuct), guiada."""
    ICON = "RedAire_Library.svg"
    MENU = "Biblioteca propia (rejillas y ventiladores)"
    ACCEL = "R, 5"
    TIP = ("Crea tus rejillas (por medida: área efectiva, caudales, ΔP, LwA y alcance) y tus ventiladores (curvas de "
           "presión estática) desde su ficha, pegando la tabla de Excel o del PDF; o parte de uno de serie. Se "
           "guardan en tu carpeta de usuario (no se borran al actualizar), salen en los desplegables y se pueden "
           "exportar e importar para pasarlos a otro ordenador.")

    def Activated(self):
        from .library import start
        start()


class CmdCopyArea(_Cmd):
    """Copiar o mover una red (o parte), guiado paso a paso, en la misma planta o a otra (como EasyDuct)."""
    ICON = "RedAire_CopyArea.svg"
    MENU = "Copiar o mover red"
    ACCEL = "R, O"
    TIP = ("Copia o mueve una red entera o parte, guiado: 1) pincha un conducto y se coge su red (tramos, "
           "rejillas, compuertas y ventilador) o usa lo seleccionado; 2) elige copiar o mover, planta de destino, "
           "giro y simetría, y pincha el punto base; 3) pincha el destino viendo la vista previa. Conserva la "
           "altura sobre el suelo, circuito, modelos y caudales, y se calcula sola. Retroceso vuelve, Esc cancela.")

    def Activated(self):
        from .copy_tool import start
        start(App.ActiveDocument)


class CmdLockSize(_Cmd):
    """Bloquear el ancho, el alto o la medida de tramos calculados y recalcular (como EasyDuct), guiado."""
    ICON = "RedAire_LockSize.svg"
    MENU = "Bloquear medida (ancho / alto)"
    ACCEL = "R, 2"
    TIP = ("Pincha uno o varios tramos calculados, marca el candado del ancho, del alto (o los dos, o el diámetro), "
           "escribe la medida y «Aplicar y recalcular»: RedAire calcula la otra cota. «Liberar» vuelve al "
           "dimensionado automático. Retroceso quita el último tramo, Esc termina, Ctrl+Z deshace.")

    def Activated(self):
        from .lock_tool import start
        start(App.ActiveDocument)


class CmdNoise(_Cmd):
    """Ruido, guiado: el ventilador en la ventana del vecino y las rejillas en un local, con su límite legal."""
    ICON = "RedAire_Noise.svg"
    MENU = "Ruido (vecinos y locales)"
    ACCEL = "R, 6"
    TIP = ("Pincha el ventilador y el punto del vecino: nivel de su descarga, aspiración o radiado frente al "
           "RD 1367/2007 (área acústica y periodo) y el silenciador que lo arregla. O pincha las rejillas de un "
           "local y dónde se escucha: nivel por su ruido propio. «Guardar en el plano» deja el punto RU-….")

    def Activated(self):
        from .noise_tool import start
        start(App.ActiveDocument)


class CmdSimulate(_Cmd):
    """Simular con el ventilador real: caudal real en cada rejilla, con la red equilibrada o sin equilibrar."""
    ICON = "RedAire_Simulate.svg"
    MENU = "Simular con el ventilador real"
    ACCEL = "R, 7"
    TIP = ("Con las medidas ya fijadas, corta la curva del ventilador elegido con la red y reparte el aire como en "
           "la puesta en marcha: punto de trabajo y caudal real de cada rejilla, sin equilibrar (como se monta) o "
           "equilibrada (con las compuertas). Marca las que se salen del ±10 %. No hay que seleccionar nada.")

    def Activated(self):
        from .simulate_tool import start
        start(App.ActiveDocument)


class CmdThermal(_Cmd):
    """Pérdidas térmicas del conducto: temperatura en cada boca, % perdido frente al RITE y condensaciones."""
    ICON = "RedAire_Thermal.svg"
    MENU = "Pérdidas térmicas del conducto"
    ACCEL = "R, 8"
    TIP = ("Con el aislamiento de la red, a qué temperatura llega el aire a cada boca, cuánto calor se pierde "
           "frente al 4 % del RITE (IT 1.2.4.2.1.1), la comparación con el aislamiento mínimo y los tramos que "
           "condensan. Botones «Verano» e «Invierno». No hay que seleccionar nada.")

    def Activated(self):
        from .thermal_tool import start
        start(App.ActiveDocument)


class CmdFlex(_Cmd):
    """Conexión flexible a difusores: activa o quita en las redes seleccionadas (o en todas)."""
    ICON = "RedAire_Flex.svg"
    MENU = "Flexible a difusores"
    ACCEL = "R, J"
    TIP = ("Conecta cada difusor con flexible (tipo Biflex): desde el difusor hasta 1,5 m por su ramal "
           "(RITE IT 1.3.4.2.10.3), pérdidas ASHRAE con la compresión de la red (4 %). Con redes "
           "seleccionadas actúa en ellas; si no, te pregunta en qué red (o en todas). Si ya lo tienen, lo quita.")

    def Activated(self):
        doc = App.ActiveDocument
        sel = [o for o in Gui.Selection.getSelection() if objects.proxy_type(o) == "RedAire_Network"]
        nets = sel or _networks(doc)
        if not nets:
            _warn("No hay redes: traza una red con difusores primero.")
            return
        if not sel and len(nets) > 1:              # varias redes: se pregunta en cuál (no se supone «todas»)
            opts = [f"Todas las redes ({len(nets)})"] + [n.Label for n in nets]
            item, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAire · Flexible a difusores",
                                                      "¿En qué red pongo (o quito) el flexible de los difusores?",
                                                      opts, 0, False)
            if not ok or item not in opts:
                return
            if opts.index(item) > 0:
                nets = [nets[opts.index(item) - 1]]
        on = not all(getattr(n, "FlexibleDifusores", False) for n in nets)
        objects.begin(doc, "Flexible a difusores")
        for n in nets:
            objects.add_flex_props(n)
            n.FlexibleDifusores = on
        objects.end(doc)
        auto_calculate(doc, show=False)
        nconn = sum(len(objects.RESULTS[n.Name][1].flex) for n in nets if n.Name in objects.RESULTS)
        msg = (f"Flexible a difusores {'activado' if on else 'quitado'} en {len(nets)} red(es)"
               + (f": {nconn} conexiones flexibles." if on else "."))
        long_ = [w for n in nets if n.Name in objects.RESULTS
                 for w in objects.RESULTS[n.Name][1].warnings if "IT 1.3.4.2.10.3" in w]
        if long_:                                    # sin ventana: van a la vista de informe y a «Avisos» (R, W)
            msg += f" {len(long_)} pasan de 1,5 m: míralos con Avisos (R, W)."
            for w in long_:
                App.Console.PrintWarning(f"RedAire: {w}\n")
        App.Console.PrintMessage(f"RedAire: {msg}\n")
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg, 10000)

    def IsActive(self):
        """No en un garaje (allí no hay fancoils, difusores ni recuperadores)."""
        return _not_in_garage(App.ActiveDocument)


class CmdCutLine(_Cmd):
    """Eje de corte: dos clics en la vista (mejor en planta); la letra va sola (A, B…)."""
    ICON = "RedAire_CutLine.svg"
    MENU = "Eje de corte"
    ACCEL = "R, L"
    TIP = ("Marca un eje de corte con dos clics (en planta). Al exportar la vista a DXF, cada eje saca su "
           "sección con los conductos cortados y el aislamiento rayado. Se mira a la izquierda del primer "
           "punto al segundo; «InvertirVista» lo da la vuelta.")

    def Activated(self):
        from . import detail
        from .floors import PickPoints
        doc = App.ActiveDocument
        view = Gui.ActiveDocument.ActiveView
        bar = Gui.getMainWindow().statusBar()

        def done(pts):
            objects.begin(doc, "Eje de corte")
            c = detail.make_cut((*pts[0], 0.0), (*pts[1], 0.0), doc)
            objects.end(doc)
            doc.recompute()
            bar.showMessage(f"RedAire: {c.Label} creado. Exporta la vista para sacar la sección.", 8000)

        bar.showMessage("RedAire: pincha el primer punto del eje de corte (Esc cancela)")
        self._pick = PickPoints(view, 2, 0.0, done, lambda t: bar.showMessage("RedAire: " + t))


class CmdExportView(_Cmd):
    """La vista actual (orientación y encuadre) a DXF, con marcas, leyenda y los cortes marcados."""
    ICON = "RedAire_ExportView.svg"
    MENU = "Exportar vista (DXF)"
    ACCEL = "R, Z"
    TIP = ("Exporta a DXF lo que ves en la vista activa: contornos reales sin aristas ocultas, aislamiento "
           "discontinuo, marcas numeradas con su leyenda (datos del cálculo) y la sección de cada eje de "
           "corte. Escala del detalle 1:20 (textos y marcas). Para GstarCAD/AutoCAD.")

    def Activated(self):
        from . import detail
        doc = App.ActiveDocument
        auto_calculate(doc, show=False)
        out = detail.export_view(doc, Gui.ActiveDocument.ActiveView)
        if out is None:
            _warn("No hay nada calculado que exportar: dibuja y calcula alguna red.")
            return
        path, det = out
        _wt_message(
            Gui.getMainWindow(), "RedAire",
            f"Vista exportada:\n{path}\n\n{len(det.marks)} marcas en la leyenda y {len(det.cuts)} cortes.", "")


LABELS_GROUP = "RedAireEtiquetas"


def _pos_of(t):
    """Posición de un texto (Draft o anotación)."""
    if hasattr(t, "LabelText") and hasattr(t, "Position"):      # App::Annotation
        return t.Position
    try:
        return t.Placement.Base
    except Exception:
        return getattr(t, "Position", App.Vector())


def label_adjustments(doc):
    """{clave: (desplazamiento, oculta)} de las etiquetas que se movieron u ocultaron a mano."""
    g = doc.getObject(LABELS_GROUP)
    out = {}
    for t in list(getattr(g, "Group", []) or []) if g is not None else []:
        key = getattr(t, "RedAireClave", "")
        auto = getattr(t, "RedAireAuto", None)
        if not key or auto is None:
            continue
        d = _pos_of(t) - auto
        vo = getattr(t, "ViewObject", None)
        hidden = vo is not None and getattr(vo, "Visibility", True) is False
        if d.Length > 1.0 or hidden:
            out[key] = ((d.x, d.y, d.z), hidden)
    return out


def apply_adjustments(items, adj):
    """Aplica a las etiquetas nuevas lo que se movió u ocultó a mano en las anteriores."""
    for it in items:
        if it.key in adj:
            (dx, dy, dz), hidden = adj[it.key]
            it.auto = (it.x, it.y, it.z)
            it.x, it.y, it.z = it.x + dx, it.y + dy, it.z + dz
            it.hidden = hidden
    return items


def _put_texts(doc, items, legend_at=None, legend=""):
    """Textos en el modelo (Draft; sin Draft, anotaciones), en el grupo «Etiquetas RedAire».

    Cada texto guarda su clave y su posición automática: lo que se mueva u oculte a mano se
    conserva al rehacerlas (``label_adjustments``)."""
    g = doc.getObject(LABELS_GROUP) if hasattr(doc, "getObject") else None
    if g is None:
        g = doc.addObject("App::DocumentObjectGroup", LABELS_GROUP)
        g.Label = "Etiquetas RedAire"
    for o in list(getattr(g, "Group", []) or []):
        doc.removeObject(o.Name)
    g.Group = []
    try:
        import Draft
    except Exception:
        Draft = None
    for it in items:
        if it.kind == "tramo_corto":                  # solo dibujo de plano: nada en el modelo
            continue
        pos = App.Vector(it.x, it.y, it.z)
        if it.kind == "flecha":                       # sentido del aire: asta y punta (sin texto)
            from ..core.labels import arrow_shape
            import Part
            (p0, p1), tri = arrow_shape(it)
            V = lambda q: App.Vector(q[0], q[1], it.z)
            t = doc.addObject("Part::Feature", "Flecha")
            # la punta es una cara: así nunca se toma como eje de conducto (auto_lines quita lo que tiene caras)
            t.Shape = Part.makeCompound([Part.makePolygon([V(p0), V(p1)]),
                                         Part.Face(Part.makePolygon([V(q) for q in tri] + [V(tri[0])]))])
            try:
                t.ViewObject.LineColor = (0.05, 0.25, 0.65)
                t.ViewObject.LineWidth = 2.0
            except Exception:
                pass
        elif Draft is not None:
            pl = App.Placement(pos, App.Rotation(App.Vector(0, 0, 1), it.angle))
            t = Draft.make_text(it.text.split("\n"), placement=pl)
            try:
                t.ViewObject.FontSize = it.height
                t.ViewObject.Justification = "Center"
            except Exception:
                pass
        else:
            t = doc.addObject("App::Annotation", "Etiqueta")
            t.LabelText = it.text.split("\n")
            t.Position = pos
        t.Label = f"Flecha {it.ref}" if it.kind == "flecha" else f"Etiqueta {it.ref}"
        try:
            t.addProperty("App::PropertyString", "RedAireClave", "RedAire", "Clave de la etiqueta")
            t.addProperty("App::PropertyVector", "RedAireAuto", "RedAire", "Posición que le dio RedAire")
            t.RedAireClave = it.key
            t.RedAireAuto = App.Vector(*getattr(it, "auto", (it.x, it.y, it.z)))
        except Exception:
            pass
        if it.hidden:
            try:
                t.ViewObject.Visibility = False
            except Exception:
                pass
        g.addObject(t)
    if legend and legend_at is not None:
        lines = legend.split("\n")
        pos = App.Vector(*legend_at)
        if Draft is not None:
            t = Draft.make_text(lines, placement=App.Placement(pos, App.Rotation()))
            try:
                t.ViewObject.FontSize = items[0].height if items else 150.0
            except Exception:
                pass
        else:
            t = doc.addObject("App::Annotation", "Leyenda")
            t.LabelText = lines
            t.Position = pos
        t.Label = "Leyenda RedAire"
        g.addObject(t)
    return g


@objects.undoable("Rótulos")
def plan_labels(doc, folder=None, open_it=True, texts=True, files=True, recalc=True, layers=None,
                only_floors=None):
    """Etiquetas en el modelo y un DXF por planta. Devuelve la lista de DXF (o None sin redes).
    ``files=False``: solo los textos del modelo (la puesta al día automática); ``recalc=False``: con los
    resultados que ya hay (sin recalcular). ``layers``: capas de lo que no es conducto (core/plan_extras; None =
    las de por defecto); ``only_floors``: nombres de las plantas a sacar (None = todas)."""
    import os
    import re
    import tempfile
    from ..core import dxf, dxf_out, labels, load_config
    from . import floors as fl
    from .objects import CONFIG_PATH, RESULTS
    if recalc:
        auto_calculate(doc, show=False)
    from . import plan_extras
    from ..core import plan_extras as px
    from . import annot_tool
    from ..core import annot
    nets = [n for n in _networks(doc) if n.Name in RESULTS]
    extras = plan_extras.collect(doc, layers) if files else []
    notes = annot_tool.collect(doc) if files else []
    if not nets and not extras and not notes:
        return None
    cfg = load_config(CONFIG_PATH)
    items, _ = _label_items(doc, nets, cfg) if nets else ([], None)
    items = apply_adjustments(items, label_adjustments(doc))
    legend = labels.legend(items) if labels._cfg(cfg).get("modo", "leyenda") == "leyenda" else None
    if texts and items:
        x0, y0, x1, y1 = labels.bbox(items)
        z = min((i.z for i in items), default=0.0)
        _put_texts(doc, items, (x1 + 2000.0, y1, z), labels.legend_text(legend) if legend else "")
    if not files:
        return []
    if folder is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
    fls = fl.floors(doc)
    groups = labels.by_floor(items, [(f.Label, f.Cota) for f in fls])
    xgroups = px.by_floor(extras, [(f.Label, f.Cota) for f in fls])
    ngroups = annot.by_floor(notes, [(f.Label, f.Cota) for f in fls])
    out = []
    for name in list(dict.fromkeys(list(groups) + list(xgroups) + list(ngroups))):
        its, xs, ns = groups.get(name, []), xgroups.get(name, []), ngroups.get(name, [])
        if (not its and not xs and not ns) or (only_floors is not None and name not in only_floors):
            continue
        f = next((x for x in fls if x.Label == name), None)
        slug = re.sub(r"[^\w-]+", "_", name).strip("_") or "red"
        path = os.path.join(folder, f"{doc.Label}_plano_{slug}.dxf")
        if f is not None:
            args = fl.placement_args(f)
            dxf_out.write(path, its, lambda q, a=args: dxf.unplace_point(q, **a), args["scale"],
                          args["angle_deg"], legend=labels.legend(its) if legend else None, extras=xs, notes=ns)
        else:
            dxf_out.write(path, its, legend=labels.legend(its) if legend else None, extras=xs, notes=ns)
        out.append(path)
    App.Console.PrintMessage(f"RedAire: {len(items)} etiquetas; DXF: {', '.join(out)}\n")
    if open_it and App.GuiUp and out:
        from .qt import QtCore, QtGui
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))
    return out


class LabelsObserver:
    """Pone al día las etiquetas del modelo después de cada recálculo, si el documento ya las tiene
    (se pidieron una vez con «Etiquetas y plano DXF»). Sin DXF ni recalcular: solo los textos."""

    def __init__(self):
        self.busy = False

    def slotRecomputedDocument(self, doc):
        if self.busy or doc is None or doc.getObject(LABELS_GROUP) is None:
            return
        self.busy = True
        try:
            plan_labels(doc, open_it=False, files=False, recalc=False)
        except Exception as e:                       # nunca romper el recálculo
            App.Console.PrintWarning(f"RedAire: no se pudieron poner al día las etiquetas: {e}\n")
        finally:
            self.busy = False


_OBSERVER = None


def install_labels_observer():
    """Registra (una sola vez) el observador que pone al día las etiquetas."""
    global _OBSERVER
    if _OBSERVER is None:
        _OBSERVER = LabelsObserver()
        try:
            App.addDocumentObserver(_OBSERVER)
        except Exception:
            pass
    return _OBSERVER


class AmbienteObserver:
    """Al activar o abrir un documento, enseña las barras de su ambiente (garaje: barra Garaje, sin
    Climatización)."""

    def slotActivateDocument(self, doc):
        try:
            from . import profiles
            if profiles.other_bench():      # en RedAgua o RedGas no salen las barras de RedAire
                return
            profiles.apply()
        except Exception:
            pass


_AMB_OBSERVER = None


def install_ambiente_observer():
    """Registra (una sola vez) el observador de documentos de la interfaz para las barras del ambiente."""
    global _AMB_OBSERVER
    if _AMB_OBSERVER is None:
        _AMB_OBSERVER = AmbienteObserver()
        try:
            Gui.addDocumentObserver(_AMB_OBSERVER)
        except Exception:
            pass
    return _AMB_OBSERVER


def _label_items(doc, nets, cfg):
    """Etiquetas de todas las redes con lo que solo sabe el documento: con varios circuitos, marcas con
    prefijo («I-T2», «R-T2»); el equipo de cada red que sale de un recuperador toma su nombre y no se
    rotula aparte (se rotula el recuperador una vez). Devuelve (etiquetas, contornos de equipos)."""
    from ..core import labels
    from ..core.model import SYSTEM_LABELS
    from .objects import RESULTS, proxy_type
    count: dict = {}
    for n in nets:
        count[getattr(n, "TipoRed", "")] = count.get(getattr(n, "TipoRed", ""), 0) + 1
    seen: dict = {}
    recs = []
    for o in doc.Objects:
        if proxy_type(o) == "RedAire_Recovery":
            try:
                bb = o.Shape.BoundBox
                recs.append((o.Label, (bb.XMin, bb.YMin, bb.XMax, bb.YMax), bb.ZMin))
            except Exception:
                pass
    items, used = [], set()
    for n in nets:
        net, res = RESULTS[n.Name]
        sysk = getattr(n, "TipoRed", "")
        pre = ""
        if len(nets) > 1:
            seen[sysk] = seen.get(sysk, 0) + 1
            pre = labels.SYSTEM_PREFIX.get(sysk, "?") + (str(seen[sysk]) if count[sysk] > 1 else "") + "-"
        its = labels.labels(net, res, cfg, prefix=pre)
        for it in its:
            it.key = f"{n.Name}:{it.kind}:{it.ref}"
            if it.kind == "equipo" and net.source is not None:
                p = net.nodes[net.source.node].xyz
                for name, (x0, y0, x1, y1), _ in recs:
                    if x0 - 500 <= p[0] <= x1 + 500 and y0 - 500 <= p[1] <= y1 + 500:
                        it.data = dict(it.data or {}, nombre=f"{name} · {SYSTEM_LABELS.get(sysk, sysk)}")
                        it.hidden = True                  # en la leyenda sí; en planta, el recuperador
                        used.add(name)
        items += its
    boxes = []
    for name, (x0, y0, x1, y1), z in recs:
        boxes.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        if name in used or not nets:
            h = float(labels._cfg(cfg)["altura_texto"]) * 1.2
            items.append(labels.Label("equipo_caja", name, name, (x0 + x1) / 2, (y0 + y1) / 2, z, 0.0, h,
                                      key=f"rec:{name}"))
    return items, boxes


#: categoría del sólido (gui/detail._elements) → capa de la lámina
CAD_LAYER = {"seg": "RA_CONDUCTOS", "fit": "RA_CONDUCTOS", "ins": "RA_AISLAMIENTO", "term": "RA_TERMINALES",
             "rec": "RA_EQUIPOS", "fan": "RA_EQUIPOS", "reg": "RA_REGISTROS"}


def _cad_plan(doc, z0=None, z1=None, hidden=()):
    """Planta «como en CAD»: aristas vistas desde arriba de los sólidos 3D de las redes calculadas y de
    los recuperadores cuyo centro cae entre las cotas z0 y z1. [(capa, polilínea XY en mm)]."""
    from . import detail
    out = []
    for cat, sh, _ in detail._elements(doc, hidden):
        try:
            zc = sh.BoundBox.Center.z
        except Exception:
            continue
        if (z0 is not None and zc < z0 - 1.0) or (z1 is not None and zc >= z1 - 1.0):
            continue
        for pts in detail._project(sh, App.Rotation()):
            if len(pts) >= 2:
                out.append((CAD_LAYER.get(cat, "RA_CONDUCTOS"), pts))
    return out


SERVICE_SIDES = {"lado del cuadro eléctrico": None, "lado admisión-impulsión": ["+Y"],
                 "lado expulsión-retorno": ["-Y"], "ambos": ["+Y", "-Y"], "ninguno": []}
ELECTRIC_SIDES = {"lado expulsión-retorno": "-Y", "lado admisión-impulsión": "+Y"}


def electric_side(o) -> str:
    """Costado del cuadro eléctrico del recuperador: el de su versión de catálogo (LH, RH…) o el de la propiedad."""
    c = objects.recovery_layout(o).get("cuadro")
    return ("+Y" if c > 0 else "-Y") if c else ELECTRIC_SIDES.get(getattr(o, "LadoCuadroElectrico", ""), "-Y")


def add_service_props(o, kind: str):
    """Propiedades de la zona de mantenimiento: lado de servicio del recuperador, lado de agua y
    válvulas del fancoil, lado del mecanismo de la compuerta cortafuegos."""
    G = "Mantenimiento"
    try:
        if kind == "rec" and not hasattr(o, "LadoCuadroElectrico"):
            o.addProperty("App::PropertyEnumeration", "LadoCuadroElectrico", G,
                          "Lateral largo donde va el cuadro eléctrico (conexiones eléctricas) del recuperador")
            o.LadoCuadroElectrico = list(ELECTRIC_SIDES)
        if kind == "rec" and not hasattr(o, "LadoMantenimiento"):
            o.addProperty("App::PropertyEnumeration", "LadoMantenimiento", G,
                          "Lado de las puertas de registro (filtros, ventiladores): por defecto el del cuadro "
                          "eléctrico; o el de las bocas de admisión e impulsión, el de expulsión y retorno, ambos")
            o.LadoMantenimiento = list(SERVICE_SIDES)
            o.LadoMantenimiento = "lado del cuadro eléctrico"
        if kind == "fc" and not hasattr(o, "LadoAgua"):
            o.addProperty("App::PropertyEnumeration", "LadoAgua", G,
                          "Conexiones de agua a la izquierda o a la derecha mirando en el sentido del aire")
            o.LadoAgua = ["izquierda", "derecha"]
            o.addProperty("App::PropertyBool", "ValvulasFancoil", G,
                          "Con kit de válvulas: 720 mm libres del lado del agua en vez de 500 (Daikin 4TW60229-3)")
            o.ValvulasFancoil = True
        if kind == "cf" and not hasattr(o, "LadoMecanismo"):
            o.addProperty("App::PropertyEnumeration", "LadoMecanismo", G,
                          "Lado del mecanismo de la compuerta cortafuegos mirando en el sentido del aire")
            o.LadoMecanismo = ["derecha", "izquierda"]
    except Exception:
        pass


def _first_segment(p, end=False):
    """(net, tramo) de los resultados que empieza (o acaba, end) en el punto p."""
    from .objects import RESULTS
    for net, res in RESULTS.values():
        for sg in res.segments.values():
            q = net.nodes[sg.n_to if end else sg.n_from].xyz
            if math.dist(q, p) < 5.0:
                return net, sg
    return None, None


def fancoil_frame(o):
    """Fancoil de catálogo con red calculada: (datos del modelo, centro del cuerpo, sentido del aire,
    lado del agua «+Y»/«-Y»). El objeto está en la boca de impulsión y el cuerpo detrás. None si no hay
    medidas o el fancoil no arranca ningún tramo calculado."""
    from ..core import equipment as eq
    cat = eq.fancoil_catalogs().get(getattr(o, "CatalogoFancoil", "manual"), {})
    dims = cat.get("medidas_mm")
    b = o.Placement.Base
    net, sg = _first_segment((b.x, b.y, b.z))
    if not dims or sg is None:
        return None
    a_, b_ = net.nodes[sg.n_from].xyz, net.nodes[sg.n_to].xyz
    n = math.hypot(b_[0] - a_[0], b_[1] - a_[1]) or 1.0
    ux = ((b_[0] - a_[0]) / n, (b_[1] - a_[1]) / n)
    Lf = float(dims["fondo"])
    side = "+Y" if getattr(o, "LadoAgua", "izquierda") == "izquierda" else "-Y"
    return cat, (b.x - ux[0] * Lf / 2, b.y - ux[1] * Lf / 2, b.z), ux, side


def fan_accessory_state(o, box, positive, model=None):
    """(todos, marcados) de los accesorios del ventilador ``o`` (core/fan_accessories.py): los de su catálogo
    y la transición de la boca al primer tramo calculado. Casilla que aún no existe: valor de partida."""
    from ..core import equipment as eq
    from ..core import fan_accessories as fa
    model = model or (box.model if box is not None else "")
    data = ((eq.families().get(o.Catalogo) or {}).get("models") or {}).get(model)
    b = o.Placement.Base
    _, sg = _first_segment((b.x, b.y, b.z))
    duct = sg.section if sg is not None else None
    accs0 = fa.accessories(o.Catalogo, model, data)
    init = fa.initial_flags(accs0, positive)
    init["AccTransicion"] = False
    flags = {k: bool(getattr(o, k, v)) for k, v in init.items()}
    return fa.fan_set(o.Catalogo, model, data, positive, flags, box, duct, getattr(o, "BocaLibre", "libre"))


def _inline_accessories(o, box, positive) -> float:
    """Largo (mm) de los accesorios en línea marcados en la boca con conducto."""
    from ..core import fan_accessories as fa
    return fa.inline_length(fan_accessory_state(o, box, positive)[1], positive)


def fan_frame(o):
    """Ventilador de catálogo con caja (core/fan_geom.py) y red calculada: (FanBox, centro, sentido del
    aire en planta, red positiva). None si no hay caja o no arranca ningún tramo calculado."""
    from ..core import equipment as eq
    from ..core import fan_geom as fg
    from ..core.model import POSITIVE_SYSTEMS
    from .objects import RESULTS
    if getattr(o, "Catalogo", "ninguno") == "ninguno" or getattr(o, "TipoEquipo", "") == "fancoil":
        return None
    b = o.Placement.Base
    for net, res in RESULTS.values():
        if net.source is None or math.dist(net.nodes[net.source.node].xyz, (b.x, b.y, b.z)) > 5.0:
            continue
        fs = getattr(res, "fan_selection", None)
        model = o.ModeloVentilador if getattr(o, "ModeloVentilador", "auto") != "auto" else (fs.model if fs else None)
        cat = eq.families().get(o.Catalogo) or {}
        box = fg.fan_box(o.Catalogo, model or "", (cat.get("models") or {}).get(model))
        _, sg = _first_segment((b.x, b.y, b.z))
        if box is None or sg is None:
            return None
        a_, b_ = net.nodes[sg.n_from].xyz, net.nodes[sg.n_to].xyz
        n = math.hypot(b_[0] - a_[0], b_[1] - a_[1]) or 1.0
        ux = ((b_[0] - a_[0]) / n, (b_[1] - a_[1]) / n)
        positive = net.settings.system in POSITIVE_SYSTEMS
        c = box.center_from_connection((b.x, b.y, b.z), ux, positive)
        ext = _inline_accessories(o, box, positive)           # acoplamiento, antirretorno…: la caja se retira
        c = (c[0] - ux[0] * ext, c[1] - ux[1] * ext, c[2])
        air = ux if positive else (-ux[0], -ux[1])            # sentido del aire dentro del ventilador
        return box, c, air, positive
    return None


def _recovery_frame(o):
    """Recuperador: (familia, modelo, centro, ux, L, W, H)."""
    from ..core import service as sv
    from .objects import recovery_model_data
    md = recovery_model_data(o)
    L, W, H = (float(v) for v in (md.get("size_mm") or [1200, 800, 400])[:3])
    rot = o.Placement.Rotation
    ang = math.degrees(rot.Angle) * (1 if rot.Axis.z >= 0 else -1) if hasattr(rot, "Angle") else 0.0
    ux = (math.cos(math.radians(ang)), math.sin(math.radians(ang)))
    b = o.Placement.Base
    mname = getattr(o, "ModeloElegido", "") or (o.Modelo if getattr(o, "Modelo", "auto") != "auto" else "")
    return sv.family_of(getattr(o, "Familia", "")), mname, (b.x, b.y, b.z), ux, L, W, H


def equipment_ports(doc, store=True):
    """Conexiones de agua, condensados, refrigerante y eléctrica de fancoils y recuperadores
    (core/equip_ports.py). Con ``store`` las escribe en la propiedad PuertosEquipo de cada equipo.
    Devuelve [(objeto, [EqPort])]."""
    from ..core import equip_ports as ep
    from .objects import proxy_type
    out = []
    for o in doc.Objects:
        ports = None
        if proxy_type(o) == "RedAire_Recovery":
            add_service_props(o, "rec")
            fam, mname, c, ux, L, W, H = _recovery_frame(o)
            side = electric_side(o)
            ports = ep.recovery(o.Label, fam, c, ux, L, W, H, side, mname)
        elif getattr(o, "TipoEquipo", "") == "fancoil":
            add_service_props(o, "fc")
            fr = fancoil_frame(o)
            if fr is not None and "FWD" in str(fr[0].get("codigo", "")):
                cat, c, ux, side = fr
                ports = ep.daikin_fwd(getattr(o, "Nombre", "") or o.Label, cat, c, ux, side)
        elif proxy_type(o) == "RedAire_Source":
            fr = fan_frame(o)
            if fr is not None:
                box, c, air, _ = fr
                ports = ep.fan(getattr(o, "Nombre", "") or o.Label, box, c, air)
        if ports is None:
            continue
        if store:
            if not hasattr(o, "PuertosEquipo"):
                o.addProperty("App::PropertyString", "PuertosEquipo", "Mantenimiento",
                              "Conexiones de agua, condensados y eléctrica (mm); VERIFICAR = cara conocida, "
                              "cota sobre la cara a comprobar en el plano del fabricante")
            o.PuertosEquipo = ep.text(ports)
        out.append((o, ports))
    return out


def service_zones(doc):
    """Zonas de mantenimiento de recuperadores, fancoils y compuertas cortafuegos (core/service.py) y
    sus interferencias con los tramos. Devuelve [service.Zone] numeradas."""
    from ..core import load_config, service as sv
    from .objects import CONFIG_PATH, RESULTS, proxy_type
    zones = []
    segs = []                                       # (ref, a, b) en planta de todos los tramos
    for name, (net, res) in RESULTS.items():
        for sid, sg in res.segments.items():
            a, b = net.nodes[sg.n_from].xyz, net.nodes[sg.n_to].xyz
            segs.append((f"{name}:{sid}", (a[0], a[1]), (b[0], b[1])))

    seg_at = _first_segment

    for o in doc.Objects:
        pt = proxy_type(o)
        try:
            b = o.Placement.Base
        except Exception:
            continue
        if pt == "RedAire_Recovery":
            add_service_props(o, "rec")
            fam, mname, _, ux, L, W, _ = _recovery_frame(o)
            sides = SERVICE_SIDES.get(getattr(o, "LadoMantenimiento", "lado del cuadro eléctrico"), [])
            if sides is None:                       # puertas del lado de las conexiones eléctricas
                sides = [electric_side(o)]
            new = sv.equipment_zones(o.Label, fam, (b.x, b.y), ux, L, W, sides, model=mname)
        elif getattr(o, "TipoEquipo", "") == "fancoil":
            add_service_props(o, "fc")
            fr = fancoil_frame(o)
            if fr is None:
                continue
            cat, (cx_, cy_, _), ux, side = fr
            dims = cat["medidas_mm"]
            Lf, Wf = float(dims["fondo"]), float(dims["ancho"])
            c = (cx_, cy_)
            new = sv.equipment_zones(getattr(o, "Nombre", o.Label), "daikin_fwd" if "FWD" in str(cat.get("codigo", ""))
                                     else sv.family_of(cat.get("serie", "")), c, ux, Lf, Wf, [], side,
                                     bool(getattr(o, "ValvulasFancoil", True)))
        elif pt == "RedAire_Source" and fan_frame(o) is not None:
            box, c, air, _ = fan_frame(o)
            new = sv.fan_zones(getattr(o, "Nombre", "") or o.Label, box, (c[0], c[1]), air)
        elif pt == "RedAire_ExtraLoss" and "cortafuegos" in (getattr(o, "Tipo", "") or ""):
            add_service_props(o, "cf")
            net, sg = seg_at((b.x, b.y, b.z), end=True)
            if sg is None:
                continue
            a_, b_ = net.nodes[sg.n_from].xyz, net.nodes[sg.n_to].xyz
            n = math.hypot(b_[0] - a_[0], b_[1] - a_[1]) or 1.0
            ux = ((b_[0] - a_[0]) / n, (b_[1] - a_[1]) / n)
            Lc = float(getattr(o, "Longitud", 0) or 0) * 1000.0 or \
                load_config(CONFIG_PATH)["dibujo"]["compuerta_largo"] * 1000.0
            from ..core import registros as rgs
            a_reg = rgs.size_for(sg.section)[0] or 0.0            # registro de 4.3 a cada lado (UNE-EN 12097)
            reach = rgs.OFFSET_M * 1000.0 + a_reg / 2
            new = [sv.damper_zone(o.Label, (b.x, b.y), ux, Lc, sg.section.a if sg.section else 300.0, reach)]
        else:
            continue
        for z in new:
            z.z = b.z
        zones += new
    sv.number(zones)
    for z in zones:
        z.clashes = sv.clashes(z, segs)
    return zones


def _arch_polys(floor):
    """Polilíneas de la plantilla de arquitectura de la planta, en mm de modelo (planta XY)."""
    from . import floors as fl
    t = fl.template_of(floor) if floor is not None else None
    sh = getattr(t, "Shape", None)
    out = []
    for e in (getattr(sh, "Edges", None) or []):
        try:
            v = e.Vertexes
            out.append([(v[0].Point.x, v[0].Point.y), (v[-1].Point.x, v[-1].Point.y)])
        except Exception:
            continue
    return out


def sheet_discipline(doc) -> str:
    """Disciplina del título de la lámina: la del ambiente del proyecto (garaje → ventilación)."""
    try:
        from . import ambientes
        if ambientes.is_garage(doc):
            return "Ventilación de garaje"
    except Exception:
        pass
    return "Climatización"


def sheet_info(doc, cfg, floor_name: str, number: int) -> dict:
    """Campos del cajetín: obra = etiqueta del documento; empresa y autor, de las propiedades del
    documento (Empresa, Creado por) o, si están vacías, de ``lamina`` en la configuración."""
    lam = (cfg or {}).get("lamina", {})
    return {"obra": getattr(doc, "Label", "") or lam.get("obra", ""),
            "plano": f"{sheet_discipline(doc)} · red de conductos" + (f" · {floor_name}" if floor_name else ""),
            "numero": f"{lam.get('prefijo', 'C')}-{number:02d}",
            "empresa": (getattr(doc, "Company", "") or lam.get("empresa", "")),
            "autor": (getattr(doc, "CreatedBy", "") or lam.get("autor", "")),
            "titulacion": lam.get("titulacion", ""),
            "programa": f"RedAire {getattr(__import__('redaire'), '__version__', '')}".strip()}


def plan_sheets(doc, folder=None, open_it=True, scenes=None):
    """Láminas con cajetín (PDF y DXF en mm de papel), una por planta; con ``scenes`` (escenas del organizador),
    una por escena: su planta, solo sus redes visibles y su nombre en el título. Devuelve la lista de PDF."""
    import os
    import re
    import tempfile
    from ..core import labels, load_config, pdf_out, sheet
    from . import floors as fl
    from .objects import CONFIG_PATH, RESULTS
    auto_calculate(doc, show=False)
    nets = [n for n in _networks(doc) if n.Name in RESULTS]
    if not nets:
        return None
    cfg = load_config(CONFIG_PATH)
    adj = label_adjustments(doc)
    fls = fl.floors(doc)
    cotas = [(f.Label, f.Cota) for f in fls]

    def all_items(hm, nets_=None):
        c = dict(cfg)
        if hm:
            base = labels._cfg(cfg)
            k = hm / float(base["altura_texto"])
            c["etiquetas"] = dict(base, altura_texto=hm, separacion=float(base["separacion"]) * k)
        out, _ = _label_items(doc, nets_ if nets_ is not None else nets, c)
        return apply_adjustments(out, adj)                  # lo movido u ocultado a mano
    groups = labels.by_floor(all_items(None), cotas)
    # trabajos: (planta, redes, título, nombre de fichero, ocultos)
    if scenes:
        jobs = []
        for sc in scenes:
            hid = set(sc.get("ocultos", []))
            sub = [n for n in nets if n.Name not in hid]
            floor = sc.get("planta", "")
            if not floor and fls:                          # sin planta en la escena: la de su primera red
                floor = next((getattr(n, "Planta", "") for n in sub if getattr(n, "Planta", "")), "")
            if sub:
                jobs.append((floor, sub, sc.get("nombre", ""), "escena_" + sc.get("nombre", ""), hid))
    else:
        jobs = [(g, nets, "", g, set()) for g, its in groups.items() if its]
    try:
        zones = service_zones(doc)
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: zonas de mantenimiento no disponibles: {e}\n")
        zones = []
    for z in zones:
        if z.clashes:
            App.Console.PrintWarning(f"RedAire: AVISO {z.ref} ({z.owner}, {z.purpose}): pasa por dentro "
                                     f"{', '.join(z.clashes)}\n")
    try:
        eports = [p for _, ps in equipment_ports(doc) for p in ps]
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: conexiones de equipos no disponibles: {e}\n")
        eports = []
    floor_of = {}                                   # planta de cada zona: la más alta con cota ≤ z del equipo
    cs_sorted = sorted(cotas, key=lambda kv: kv[1])

    def floor_at(z):
        nm = cs_sorted[0][0] if cs_sorted else ""
        for n_, c_ in cs_sorted:
            if c_ <= z + 1.0:
                nm = n_
        return nm
    for z in zones:
        nm = cs_sorted[0][0] if cs_sorted else ""
        for n_, c_ in cs_sorted:
            if c_ <= getattr(z, "z", 0.0) + 1.0:
                nm = n_
        floor_of.setdefault(nm, set()).add(z.ref)
    if folder is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
    out = []
    for k, (name, jnets, title, slug_src, hid) in enumerate(jobs, 1):
        f = next((x for x in fls if x.Label == name), None)
        make = (lambda hm, name=name, jn=jnets: labels.by_floor(all_items(hm, jn), cotas).get(name, []))
        boxes = _label_items(doc, jnets, cfg)[1]
        cs = sorted(c for _, c in cotas)
        z0 = f.Cota if f is not None else None
        z1 = next((c for c in cs if z0 is not None and c > z0 + 1.0), None)
        try:
            cad = _cad_plan(doc, z0, z1, hid)
        except Exception as e:                               # sin sólidos: el dibujo simplificado
            App.Console.PrintWarning(f"RedAire: planta de sólidos no disponible ({e}); dibujo simplificado\n")
            cad = []
        zs = [z for z in zones if z.ref in floor_of.get(name, set())] if fls else zones
        ps = [p for p in eports if floor_at(p.point[2]) == name] if fls else eports
        info = sheet_info(doc, cfg, name, k)
        if title:                                            # lámina de una escena: su nombre en el título
            info["plano"] = f"{sheet_discipline(doc)} · {title}" + (f" · {name}" if name and name not in title else "")
        extra = []
        try:
            from . import ambientes
            t = ambientes.sheet_table(doc, name)
            if t:
                extra.append(t)
        except Exception as e:
            App.Console.PrintWarning(f"RedAire: cuadro del ambiente no disponible ({e})\n")
        try:
            from . import annot_tool
            from ..core import annot
            nts = annot.by_floor(annot_tool.collect(doc), cotas).get(name, []) if fls else annot_tool.collect(doc)
        except Exception as e:
            App.Console.PrintWarning(f"RedAire: textos y cotas no disponibles ({e})\n")
            nts = []
        sh = sheet.build(make, info, _arch_polys(f), cfg, equip=boxes, cad=cad, zones=zs, ports=ps,
                         extra_tables=extra, notes=nts)
        slug = re.sub(r"[^\w-]+", "_", slug_src).strip("_") or "red"
        base = os.path.join(folder, f"{doc.Label}_lamina_{slug}")
        out.append(pdf_out.write(sh, base + ".pdf", sh.info["plano"]))
        sheet.write_dxf(sh, base + ".dxf")
        for note in sh.notes:
            App.Console.PrintWarning(f"RedAire: {name or 'red'}: {note}\n")
        App.Console.PrintMessage(f"RedAire: lámina {sh.paper} a 1:{sh.scale}: {base}.pdf y .dxf\n")
    if open_it and App.GuiUp and out:
        from .qt import QtCore, QtGui
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(out[0]))
    return out


def workshop_files(doc, folder=None, open_it=True):
    """Calcula y escribe <obra>_despiece.html y .csv. Devuelve (html, csv) o None si no hay redes."""
    import os
    import tempfile
    from ..core import load_config, workshop
    from .objects import CONFIG_PATH, RESULTS
    auto_calculate(doc, show=False)
    nets = [n for n in _networks(doc) if n.Name in RESULTS]
    if not nets:
        return None
    items = [(RESULTS[n.Name][1], RESULTS[n.Name][0].settings.circuit_label or n.Label) for n in nets]
    ws = workshop.build(items, load_config(CONFIG_PATH))
    if folder is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
    base = os.path.join(folder, f"{doc.Label}_despiece")
    h = workshop.write_html(ws, base + ".html", doc.Label)
    c = workshop.write_csv(ws, base + ".csv")
    App.Console.PrintMessage(f"RedAire: despiece de {len(ws.pieces)} piezas en {h} y {c}\n")
    if open_it and App.GuiUp:
        from .qt import QtCore, QtGui
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(h))
    return h, c


def calculate_and_report(doc, path=None, open_it=True):
    """Calcula todas las redes y escribe el informe HTML. Devuelve la ruta (o None si no hay redes)."""
    import os
    import tempfile
    from ..core.report_html import write_html
    from .objects import RESULTS
    auto_calculate(doc, show=False)
    nets = [n for n in _networks(doc) if n.Name in RESULTS]
    if not nets:
        return None
    items = [(RESULTS[n.Name][1], RESULTS[n.Name][0].settings.circuit_label or n.Label) for n in nets]
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_informe.html")
    write_html(items, path, doc.Label)
    App.Console.PrintMessage(f"RedAire: informe de {len(items)} red(es) en {path}\n")
    if open_it and App.GuiUp:
        from .qt import QtCore, QtGui
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
    return path


class CmdFloors(_Cmd):
    """Plantas y plantillas DXF de arquitectura (cota, altura de instalación, capas)."""
    ICON = "RedAire_Floors.svg"
    MENU = "Plantas y plantillas DXF"
    ACCEL = "R, P"
    TIP = ("Crea las plantas con su cota y altura de instalación, importa el DXF de arquitectura de cada "
           "una (capas y origen común) y activa la planta de trabajo para trazar a su altura.")

    def Activated(self):
        import FreeCAD as App
        from . import floors
        doc = App.ActiveDocument
        panel = floors.start()
        if doc is not None and not floors.floors(doc):     # documento sin plantas: el asistente, primero
            panel.wizard()


class CmdAlignFloors(_Cmd):
    """Alinear solas las plantas del edificio por sus pilares (gui/alinear_tool.py)."""
    ICON = "RedAire_AlignFloors.svg"
    MENU = "Alinear solas las plantas"
    TIP = ("Cuadra entre sí los planos de las plantas: busca los pilares que se repiten y comprueba con ascensores, "
           "escaleras y patinillos. Te enseña las plantas superpuestas y el error en milímetros, y solo mueve las que "
           "confirmes. Si hay dudas, eliges entre las colocaciones posibles o marcas el mismo punto en los dos planos.")
    UNDO = ""

    def Activated(self):
        from . import alinear_tool, floors
        msg = alinear_tool.run(App.ActiveDocument)
        if floors._DOCK is not None and floors._DOCK[1].doc is not None:
            floors._DOCK[1].show_values()
        if msg and getattr(App, "GuiUp", False):
            import FreeCADGui as Gui
            try:
                Gui.getMainWindow().statusBar().showMessage(f"RedIFC: {msg}", 10000)
            except Exception:
                pass


class CmdOrganizer(_Cmd):
    """Organizador del proyecto (como el Esquema de SketchUp), ordenado como el IFC."""
    ICON = "RedAire_Organizer.svg"
    MENU = "Organizador (plantas, sistemas, etiquetas, escenas)"
    ACCEL = "R, Y"
    TIP = ("Árbol por plantas (IfcBuildingStorey) y por sistemas (IfcDistributionSystem): ojo para mostrar u "
           "ocultar, clic para seleccionar un tramo o una pieza, buscador, estilos de color, rayos X, etiquetas "
           "libres y escenas (vistas guardadas).")

    def IsActive(self):
        return True

    def Activated(self):
        from . import organizer
        organizer.start()


class CmdComponents(_Cmd):
    """Biblioteca de componentes (como SketchUp): guardar un conjunto y repetirlo en cualquier proyecto."""
    ICON = "RedAire_Components.svg"
    MENU = "Componentes (guardar e insertar)"
    TIP = ("Guarda lo seleccionado (conductos con sus medidas fijadas, terminales, compuertas, equipos) como "
           "componente con nombre, p. ej. «baño tipo con su extracción», y lo inserta en este proyecto o en otro, "
           "en la planta que elijas, con un clic para su punto base.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import components
        components.dialog(App.ActiveDocument, Gui.Selection.getSelection())


class CmdBalance(_Cmd):
    """Equilibrado automático: aperturas de catálogo y compuertas de regulación por ramal."""
    ICON = "RedAire_Balance.svg"
    MENU = "Equilibrar redes"
    TIP = ("Calcula cuánto sobra en cada ramal que no es el crítico y lo quita con la apertura del terminal "
           "(curvas de su catálogo) y una compuerta de mariposa en su tramo (SMACNA 1990, tabla 14-18). Al "
           "aplicar, pone las aperturas y dibuja las compuertas CR-… y recalcula.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import balance_tool
        if balance_tool.dialog(App.ActiveDocument) is not None:
            _mark("equilibrar")


class CmdClash(_Cmd):
    """Interferencias con estructura, arquitectura, equipos y otras redes; pasos de muro."""
    ICON = "RedAire_Clash.svg"
    MENU = "Interferencias y pasos de muro"
    TIP = ("Cruza los conductos calculados con los de otras redes, los pilares y vigas de la plantilla DXF (capas "
           "PILAR, VIGA…; canto de vigas en la planta), los equipos y los sólidos de otros oficios. Marca cada "
           "choque en rojo y lista los pasos de muro con el hueco necesario; CSV para Excel.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import clash_tool
        if clash_tool.dialog(App.ActiveDocument) is not None:
            _mark("interferencias")


class CmdFireSectors(_Cmd):
    """Propone sobre el plano los sectores de incendio, el riesgo especial, las escaleras y los vestíbulos (CTE DB-SI, SI 1)."""
    ICON = "RedAire_FireSectors.svg"
    MENU = "Sectores de incendio"
    TIP = ("Propone sobre el plano de la planta los sectores de incendio, los locales de riesgo especial, las escaleras y los "
           "vestíbulos, con su EI y por qué (CTE DB-SI, SI 1). Te pregunta lo que el plano no dice y tú lo confirmas. Sus paredes "
           "cuentan en «Sectorización: compuertas cortafuegos» y salen en el DXF y en el IFC.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import sectores_tool
        sectores_tool.start(App.ActiveDocument)


class CmdFireDampers(_Cmd):
    """Compuertas cortafuegos en los pasos por muros de sector y forjados sectorizadores (CTE DB-SI SI 1-3)."""
    ICON = "RedAire_FireDampers.svg"
    MENU = "Sectorización: compuertas cortafuegos"
    TIP = ("Busca los cruces de los conductos con los muros de sector (capas SECTOR, EI 90… de la plantilla) y los "
           "forjados marcados (ForjadoSectoriza) y dibuja la compuerta cortafuegos EI t (i↔o) que falte "
           "(CTE DB-SI, SI 1, apartado 3): KOOLAIR FDR-3G o FDS-3G a la medida del conducto, con la ΔP de su ficha.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import fire_tool
        if fire_tool.dialog(App.ActiveDocument) is not None:
            _mark("sectorizacion")


class CmdFireDamper(_Cmd):
    """Compuerta cortafuegos con imán: se pega al conducto y salta al paso por el sector más cercano."""
    ICON = "RedAire_FireDamper.svg"
    MENU = "Compuerta cortafuegos (imán)"
    TIP = ("Acerca la compuerta a un conducto: se pega a su eje y, si cerca pasa por un muro de sector, la pared de "
           "un local de riesgo especial o un forjado sectorizador, salta a ese paso con su EI. Verde = bien, ámbar = "
           "elige la EI arriba, rojo = aquí no (≤ 50 cm² o ya hay otra). Te dice la KOOLAIR FDR-3G o FDS-3G que va "
           "con su ΔP. Clic la pone; Retroceso deshace; Esc termina y calcula.")

    def Activated(self):
        doc = App.ActiveDocument
        if not _networks(doc):
            _warn("Aún no hay conductos: dibuja la red (Pasos o R, T). La compuerta se pega a un conducto.")
            return
        from . import damper_tool
        damper_tool.start(doc)


class CmdFireDuct(_Cmd):
    """Conducto EI (foseado de placa rosa en interior, Jeremias SV-FT en verticales por fachada) en vez de compuerta."""
    ICON = "RedAire_FireDuct.svg"
    MENU = "Conducto EI (foseado)"
    TIP = ("Pincha el tramo: elige el motivo (paso de sector, vertical por fachada cerca de una ventana u otro) y dónde "
           "va (interior: foseado de placa rosa; exterior: conducto Jeremias SV-FT). Te dice la EI que pide la norma "
           "(DB-SI SI 3-8 c: EI 60 en redes de humos, sin compuerta; SI 1 3.2; fachada a menos de 1,50 m de huecos: "
           "EI 30, CU 58/13 de Madrid) y si lo elegido la cubre. Va al BC3 (ml), al DXF y al IFC.")

    def Activated(self):
        doc = App.ActiveDocument
        if not _networks(doc):
            _warn("Aún no hay conductos: dibuja la red (Pasos o R, T). El conducto EI se marca sobre un tramo.")
            return
        from . import fire_duct_tool
        fire_duct_tool.start(doc)


class CmdAmbiente(_Cmd):
    """Ambiente del proyecto (garaje, viviendas, oficinas…): prepara el proyecto y añade sus comprobaciones."""
    ICON = "RedAire_Ambiente.svg"
    MENU = "Ambiente del proyecto"
    TIP = ("Elige el tipo de proyecto. Garaje (CTE DB-HS HS 3 y DB-SI SI 3): circuito de extracción, datos de cada "
           "planta (plazas, superficie, altura libre), reparto del caudal exigido y comprobación con CUMPLE / NO "
           "CUMPLE / PENDIENTE y su fuente.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import ambientes
        ambientes.dialog(App.ActiveDocument)


class CmdStart(_Cmd):
    """Nuevo proyecto: pregunta qué vas a hacer (garaje, viviendas, climatización…) y lo prepara."""
    ICON = "RedAire_Start.svg"
    MENU = "Nuevo proyecto…"
    TIP = ("¿Qué vas a hacer? Elige el tipo de proyecto (ventilación de garajes, viviendas, climatización…) "
           "o una red libre: crea el documento y prepara circuito, sección, datos de planta y barras.")

    def IsActive(self):
        """Siempre activo: es como se empieza, también con FreeCAD recién abierto y sin documento."""
        return True

    def Activated(self):
        from . import start
        start.show(force=True)


class _CmdGarage(_Cmd):
    """Base de los botones de la barra Garaje: activos solo en un proyecto con ambiente garaje."""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return ambientes.is_garage(doc)


class CmdGarageSetup(_CmdGarage):
    """Garaje: cuadro con los datos de todas las plantas (plazas, superficie, altura, control de humo)."""
    ICON = "RedAire_GarageSetup.svg"
    MENU = "Datos del garaje"
    TIP = ("Primer paso del garaje: plantas (con su DXF) y, en un solo cuadro, plazas, superficie útil, altura "
           "libre, trasteros y control de humo de cada planta.")

    def Activated(self):
        from . import ambientes
        ambientes.setup_dialog(App.ActiveDocument)


class CmdStructure(_Cmd):
    """Vigas (descuelgues) y pilares dibujados sobre el DXF: el trazado y las interferencias los tienen en cuenta."""
    ICON = "RedAire_Structure.svg"
    MENU = "Vigas y pilares"
    TIP = ("Dibuja sobre el DXF las vigas (inicio y final del eje, ancho y descuelgue) y los pilares (centro y "
           "sección), o tómalos de sus contornos cerrados. Al trazar, el recuadro amarillo avisa si el conducto "
           "cruza un pilar o pasa bajo una viga (y el alto que cabe); también salen en Interferencias.")

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        from . import structure_tool
        structure_tool.start(App.ActiveDocument)


class CmdGarageArea(_CmdGarage):
    """Garaje: dibujar la zona de garaje de la planta activa (contorno y área = superficie útil)."""
    ICON = "RedAire_GarageArea.svg"
    MENU = "Zona de garaje"
    TIP = ("Marca el contorno del garaje en la planta activa: pincha sus esquinas sobre el DXF (Enter termina), "
           "pincha dentro (I: el contorno sale de muros y pilares del plano) o selecciona antes una polilínea cerrada. Su área es la superficie útil de la planta y su contorno el "
           "de las zonas de extracción.")

    def Activated(self):
        from . import zone_tool
        zone_tool.start(App.ActiveDocument)


class CmdFloorSlope(_CmdGarage):
    """Garaje: zona de suelo en pendiente (rampa…): el cálculo avisa si bajo un conducto no queda la altura libre."""
    ICON = "RedAire_FloorSlope.svg"
    MENU = "Suelo en pendiente"
    TIP = ("Marca una zona donde el suelo no está a la cota de la planta (rampa, zona inclinada): sus esquinas, el "
           "punto más bajo y el más alto con su altura. Al calcular, RedAire AVISA en cada tramo bajo el que no quede "
           "la altura libre de paso de la planta (CTE DB-SUA 2: 2,20 m; Madrid 2,10 m puntual bajo conductos). No "
           "cambia el conducto.")

    def Activated(self):
        from . import slope_tool
        slope_tool.start(App.ActiveDocument)


class CmdReadPlan(_Cmd):
    """Reconocer el plano de arquitectura de la planta activa: qué es cada capa (gui/arq_tool.py)."""
    ICON = "RedAire_ReadPlan.svg"
    MENU = "Reconocer plano"
    TIP = ("Lee el plano de la planta activa (DXF, DWG o PDF) y te propone qué es cada capa: muros, pilares, puertas, "
           "ventanas, rótulos de locales, plazas, coches, superficies… con el porqué. Lo corriges y aceptas; se "
           "recuerda para el siguiente plano. Con ello se cuentan plazas, se leen los locales y se pincha dentro.")
    UNDO = ""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return doc is not None and ambientes.current(doc) in ("garaje", "ventilacion_viviendas")

    def Activated(self):
        from . import arq_tool
        arq_tool.run_recognize(App.ActiveDocument)


class CmdCountParking(_CmdGarage):
    """Garaje: contar las plazas de la planta activa en su plano (bloques, rectángulos y rayas)."""
    ICON = "RedAire_CountParking.svg"
    MENU = "Contar plazas"
    TIP = ("Busca las plazas en el plano de la planta activa (dentro de la zona de garaje si ya está marcada): bloques "
           "de coche o plaza, recintos con tamaño de plaza y huecos entre rayas. Marca cada una en la vista y te "
           "propone el número; al aceptar pasa a las plazas de la planta.")
    UNDO = ""

    def Activated(self):
        from . import arq_tool
        arq_tool.start_count(App.ActiveDocument)


class _CmdAsBuilt(_Cmd):
    """Base de los botones del as-built de garaje: activos solo con el ambiente «asbuilt_garaje»."""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return doc is not None and ambientes.current(doc) == "asbuilt_garaje"


class CmdAsBuiltLayers(_CmdAsBuilt):
    """As-built: qué capas del plano son conductos, etiquetas y rejillas; parte del plano y altura del eje."""
    ICON = "RedAire_AsBuiltLayers.svg"
    MENU = "Capas de la instalación"
    TIP = ("As-built: te propongo qué capas del plano de la planta activa son conductos de extracción, de "
           "impulsión, etiquetas (medidas y caudales) y rejillas; lo corriges y aceptas. Si el plano trae varias "
           "copias de la planta, eliges la de la instalación con dos clics. Y la altura del eje de los conductos.")
    UNDO = ""

    def Activated(self):
        from . import asbuilt_tool
        asbuilt_tool.start_layers(App.ActiveDocument)


class CmdAsBuiltBuild(_CmdAsBuilt):
    """As-built: crear la red de RedAire (tramos con su medida bloqueada y rejillas con su caudal) desde el plano."""
    ICON = "RedAire_AsBuiltBuild.svg"
    MENU = "Reconstruir conductos y rejillas"
    TIP = ("As-built: saca del plano cada tramo con su medida (bloqueada, como en obra) y cada rejilla con su "
           "caudal, y los crea como red de RedAire a la cota de su planta: luego se calcula, se comprueba, se "
           "mide y se modifica como cualquier red. Lo que no puede leer, te lo dice.")
    UNDO = ""

    def Activated(self):
        from . import asbuilt_tool
        asbuilt_tool.build(App.ActiveDocument)


class CmdAsBuiltAlign(_CmdAsBuilt):
    """As-built: mover la red reconstruida encima de la planta de arquitectura (dos clics)."""
    ICON = "RedAire_AsBuiltAlign.svg"
    MENU = "Alinear la red con la planta"
    TIP = ("As-built: si la instalación estaba en otra copia del plano, pincha un punto junto a la red (la esquina "
           "de un pilar) y el mismo punto en la planta de arquitectura: la red se mueve entera.")
    UNDO = ""

    def Activated(self):
        from . import asbuilt_tool
        asbuilt_tool.start_align(App.ActiveDocument)


class CmdAsBuiltMeasure(_CmdAsBuilt):
    """As-built: m² de chapa y rejillas por medida, por planta y en total."""
    ICON = "RedAire_AsBuiltMeasure.svg"
    MENU = "Medición de chapa y rejillas"
    TIP = ("As-built: m² de chapa (UNE 100716), metros de conducto circular (UNE 100717) y rejillas por medida, "
           "por planta y en total, sacados del plano; se puede guardar en CSV.")
    UNDO = ""

    def Activated(self):
        from . import asbuilt_tool
        asbuilt_tool.measure(App.ActiveDocument)


class CmdGarageZones(_CmdGarage):
    """Garaje: zonas de influencia (Voronoi) de las rejillas de extracción de cada planta."""
    ICON = "RedAire_GarageZones.svg"
    MENU = "Zonas de extracción (Voronoi)"
    TIP = ("Dibuja en cada planta la zona más cercana a cada rejilla de extracción (Voronoi): verde si todas "
           "tienen ≤ 100 m² (HS 3 3.1.4.2-3 a); rojo si no. El punto más lejano de cada zona es solo un dato. "
           "Separación < 10 m entre rejillas: CTE HS 3 3.1.4.2-3 b (Comprobar CTE).")

    def Activated(self):
        from . import ambientes
        doc = App.ActiveDocument
        out = ambientes.zones(doc)
        if not out:
            _warn("No hay rejillas de extracción en las plantas.")
            return
        _mark("zonas")
        _wt_message(Gui.getMainWindow(), "RedAire · Zonas de extracción",
                                          ambientes.zones_text(out), "")


class CmdGarageCFD(_CmdGarage):
    """Garaje: barrido del aire con OpenFOAM sin salir de RedAire: cuadro guiado (instalar OpenFOAM, caso,
    cálculo con avance y resultado en la vista)."""
    ICON = "RedAire_GarageCFD.svg"
    MENU = "Barrido del aire (CFD)"
    TIP = ("Simulación del aire de la planta activa con OpenFOAM, sin salir de RedAire (si no lo tienes, el cuadro "
           "lo instala). "
           "RedAire monta el caso solo: zona de garaje, vigas y pilares, rejillas con su caudal y su área efectiva "
           "(el chorro sale a la vk de la ficha: su alcance cuenta) y la admisión natural. Avance en el cuadro; "
           "al terminar dibuja velocidad a 1,7 m, flechas, cortes y líneas de corriente. Orientativo: el CTE no "
           "lo pide con conductos y rejillas.")
    timer = None

    def Activated(self):
        from . import cfd
        from . import floors as fl
        doc = App.ActiveDocument
        fls = fl.floors(doc)
        f = fl.work_floor(doc, what="barrido del aire")
        if f is None:
            if fls:                                  # ha cancelado la pregunta de planta
                return
            _warn("Crea antes las plantas del garaje (Datos del garaje).")
            return
        if f.Name in cfd.RUNS and f.Name in cfd.LAST:      # calculando: solo vuelve a abrir el cuadro
            case, info, throws = cfd.LAST[f.Name]
        else:
            auto_calculate(doc)
            try:
                case, info, throws = cfd.prepare(doc, f)
            except ValueError as e:
                _warn(str(e))
                return
        _mark("cfd")
        from . import cfd_panel
        cfd_panel.open_panel(doc, f, case, info, throws)


class CmdGarageDistribute(_CmdGarage):
    """Garaje: pone en cada abertura de extracción de cada planta el caudal exigido / n.º de aberturas."""
    ICON = "RedAire_GarageDistribute.svg"
    MENU = "Repartir caudal del garaje"
    TIP = ("Reparte en las rejillas de extracción de cada planta el caudal exigido (criterio de la planta: "
           "CTE DB-HS, DB-SI, OCAS o REBT). Antes, pon plazas, superficie útil y altura libre en cada planta.")

    def Activated(self):
        from . import ambientes
        ambientes.run_distribute(App.ActiveDocument)
        auto_calculate(App.ActiveDocument)


class CmdGrilleLayout(_CmdGarage):
    """Garaje: rejillas propuestas a lo largo de un conducto (gui/grille_layout_tool.py)."""
    ICON = "RedAire_GrilleLayout.svg"
    MENU = "Rejillas a lo largo del conducto"
    TIP = ("Pincha el conducto: RedAire propone cuántas rejillas y dónde (1 cada 100 m² de su zona, < 10 m "
           "entre ellas, 4·q y Voronoi ≤ 100 m²) y las enseña en la vista. Cambia el número, el modelo o la cara "
           "si quieres; Aceptar las pone y las conecta. Para ponerlas a mano: «Colocar rejillas (imán)».")

    def Activated(self):
        from . import grille_layout_tool
        grille_layout_tool.start(App.ActiveDocument)


class CmdFanRoom(_Cmd):
    """Sala de ventiladores (gui/fan_room_tool.py): piezas a su medida, qué no cabe y detalle DXF de la sala."""
    ICON = "RedAire_FanRoom.svg"
    MENU = "Sala de ventiladores"
    TIP = ("Pincha las esquinas de la sala (o dentro, con el plano) y su altura libre: RedAire dibuja cada pieza a "
           "su medida (ventilador y accesorios, codos, reducciones, tes, compuertas, silenciador) y marca en rojo "
           "lo que se mete en el muro o el techo o choca, y en ámbar lo que ha tenido que achicar. Cámbiala con "
           "«Pieza especial», «Repasar», y saca el detalle DXF de la sala (planta y cortes).")

    def Activated(self):
        from . import fan_room_tool
        fan_room_tool.start(App.ActiveDocument)


class CmdGarageOutlet(_CmdGarage):
    """Garaje: por dónde sale el aire de cada extractor (OCAS de Madrid art. 20 y anexo I; HS 3 3.2.1.4)."""
    ICON = "RedAire_GarageOutlet.svg"
    MENU = "Salida del aire"
    TIP = ("Por dónde sale el aire de cada extractor: cubierta (3 m a tomas y ventanas; en Madrid 1 m sobre los "
           "edificios de 15 m, OCAS anexo I), zona pisable (2,5 m de altura, 15 m al hueco, protección de 2,5 m) o "
           "calzada por rejilla (bajo rasante, ≤ 4 m/s). Te pide solo los datos del caso y te dice si cumple.")

    def Activated(self):
        from . import garage_outlet
        garage_outlet.dialog(App.ActiveDocument)


class CmdGarageCheck(_CmdGarage):
    """Garaje: comprobación CTE DB-HS HS 3 3.1.4.2 y DB-SI SI 3-8 por planta, en HTML."""
    ICON = "RedAire_GarageCheck.svg"
    MENU = "Comprobar CTE del garaje"
    TIP = ("Comprueba cada planta (HS 3 3.1.4.2 y SI 3-8): caudal, aberturas cada 100 m², separación < 10 m, "
           "2/3 cerca del techo, dos redes, F300 60, detección de CO. Informe CUMPLE / NO CUMPLE / PENDIENTE.")

    def Activated(self):
        from . import ambientes
        ambientes.run_check(App.ActiveDocument)


class _CmdZonas(_Cmd):
    """Base de los botones de zonas comunes: activos solo con el ambiente «zonas_comunes»."""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return doc is not None and ambientes.current(doc) == "zonas_comunes"


class CmdRoom(_CmdZonas):
    """Zonas comunes: dibujar un local (basuras, trasteros, CT, CGBT…) por clics o de una polilínea del DXF."""
    ICON = "RedAire_Room.svg"
    MENU = "Local"
    ACCEL = "R, 9"
    TIP = ("Pincha las esquinas del cuarto sobre el DXF (enganchan a sus esquinas; Enter o la primera esquina "
           "cierra), o selecciona su polilínea cerrada. Mientras dibujas ves los m² y el caudal orientativo; al "
           "cerrar eliges el tipo de local y sus datos y sale el caudal exigido por el CTE.")

    def Activated(self):
        from . import zonas
        zonas.start(App.ActiveDocument)


class _CmdClima(_Cmd):
    """Base de los botones de los locales climatizados: activos en los ambientes de climatización."""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return doc is not None and str(ambientes.current(doc) or "").startswith("clima_")


class CmdClimaLocal(_CmdClima):
    """Climatización: dibujar un local climatizado; su caudal sale de la ocupación y del IDA del uso."""
    ICON = "RedAire_ClimaLocal.svg"
    MENU = "Local climatizado"
    TIP = ("Pincha las esquinas del local (o I y un clic dentro: el contorno sale del plano), o selecciona su "
           "polilínea cerrada. Al cerrarlo eliges la zona de ocupación (CTE DB-SI) y, si las tienes, las personas y "
           "el caudal por carga térmica: sale el aire exterior del RITE (IDA del uso) y el caudal del local, que se "
           "reparte solo en sus difusores.")

    def Activated(self):
        from . import clima_local
        clima_local.start(App.ActiveDocument)


class CmdClimaReparto(_CmdClima):
    """Climatización: el caudal de cada local, a partes iguales en sus difusores de impulsión."""
    ICON = "RedAire_ClimaReparto.svg"
    MENU = "Caudal por local"
    TIP = ("Pone en cada difusor de impulsión el caudal de su local (ocupación × l/s por persona del IDA, o el de "
           "carga térmica si es mayor) a partes iguales, y recalcula. Avisa de los locales sin difusores y de los "
           "difusores fuera de todo local.")

    def Activated(self):
        from . import clima_local
        clima_local.reparto(App.ActiveDocument, show=True)


class _CmdGym(_Cmd):
    """Base de los botones del ambiente de gimnasios."""

    def IsActive(self):
        """Solo en un proyecto de gimnasio."""
        from . import gimnasio
        return gimnasio.is_gym(App.ActiveDocument)


class CmdGymSetup(_CmdGym):
    """Gimnasio: tipo de cada sala, personas, carga, aire entre salas y distancias de las expulsiones."""
    ICON = "RedAire_GymSetup.svg"
    MENU = "Datos del gimnasio"
    TIP = ("Un cuadro con todas las salas: tipo (cardio, musculación, vestuario…), personas a la vez, caudal por carga "
           "térmica y aire que pasa entre salas. Y el municipio, con la distancia de cada expulsión a las ventanas.")

    def Activated(self):
        """Abre el cuadro y, si se acepta, reparte y recalcula."""
        from . import gimnasio
        gimnasio.ask_setup(App.ActiveDocument)


class CmdArqLocales(_CmdGym):
    """Gimnasio: todos los locales del plano de una vez, con sus ventanas, vigas y alturas."""
    ICON = "RedAire_ArqLocales.svg"
    MENU = "Locales del plano"
    TIP = ("Lee el plano de la planta: locales (también las salas abiertas entre sí), ventanas, vigas y cerchas. Pones nombre a "
           "los que quieras y escribes las alturas, que en una planta no vienen; se crean todos a la vez.")

    def Activated(self):
        """Lee el plano y crea los locales que se nombren."""
        from . import plano_locales
        plano_locales.start(App.ActiveDocument)


class CmdTrazarLocal(_CmdGym):
    """Gimnasio: dibuja los conductos y las rejillas de un local por las paredes que se digan."""
    ICON = "RedAire_TrazarLocal.svg"
    MENU = "Trazar local"
    TIP = ("Di por qué pared va la impulsión y por cuál el retorno, y RedAire dibuja los conductos por el perímetro, pone "
           "las rejillas, reparte y calcula. El clima, del centro a las paredes. Repítelo para corregir: sustituye lo anterior.")

    def Activated(self):
        """Pide la orden y traza el local."""
        from . import trazar
        trazar.start(App.ActiveDocument)


class CmdGymCheck(_CmdGym):
    """Gimnasio: informe por sala y del conjunto."""
    ICON = "RedAire_GymCheck.svg"
    MENU = "Comprobar gimnasio"
    TIP = ("Reparte, calcula y abre el informe: aire exterior y equilibrio de cada sala, conductos pegados a la pared, "
           "rejillas hacia dentro, clima centrado, cortocircuitos, cruces, bocas del recuperador, codos que no se pueden "
           "fabricar y salidas de aire a la calle.")

    def Activated(self):
        """Reparte, calcula y abre el informe."""
        from . import gimnasio
        gimnasio.run_check(App.ActiveDocument)


class CmdRoomSetup(_CmdZonas):
    """Zonas comunes: cuadro con el tipo y los datos de todos los locales."""
    ICON = "RedAire_RoomSetup.svg"
    MENU = "Datos de los locales"
    TIP = ("Tipo de cada local, superficie útil (la del contorno o la que escribas), altura, potencia del trafo, "
           "calor de los cuadros… con el caudal exigido, la admisión y el riesgo especial del DB-SI al momento.")

    def Activated(self):
        from . import zonas
        zonas.setup_dialog(App.ActiveDocument)


class CmdRoomVent(_CmdZonas):
    """Zonas comunes: ventilación natural del local con rejillas intumescentes KOOLAIR V60 inferior y superior."""
    ICON = "RedAire_RoomVent.svg"
    MENU = "Rejillas de ventilación del local (V60, 210-TA, 25-H)"
    TIP = ("Eliges la rejilla y haces clic en el muro del local: KOOLAIR V60 intumescente (EI 120, pared con la zona "
           "común), 210-TA (toma de aire exterior en fachada) o 25-H (rejilla exterior, opción -MI con malla "
           "antiinsectos), centrada en el muro y con la medida de los cm² exigidos. Sin extractor, abajo y arriba "
           "(ventilación natural); con extractor, solo la admisión abajo (4·q). Cuenta en el informe y en el BC3.")
    CHOICES = (("V60 intumescente (pared interior EI)", "KOOLAIR V60 (intumescente EI 120)"),
               ("210-TA toma exterior (fachada)", "KOOLAIR 210-TA"),
               ("25-H exterior", "KOOLAIR 25-H"),
               ("25-H-MI con malla antiinsectos", "KOOLAIR 25-H-MI"))
    last = "KOOLAIR V60 (intumescente EI 120)"

    def Activated(self):
        from .floors import PickPoints
        from . import zonas
        doc = App.ActiveDocument
        bar = Gui.getMainWindow().statusBar()
        if not zonas.rooms(doc):
            _warn("No hay locales. Siguiente: «Local» (R, 9) para dibujar el cuarto; luego pincha su muro aquí.")
            return

        from .qt import QtWidgets
        box = QtWidgets.QMessageBox(Gui.getMainWindow())
        box.setWindowTitle("RedAire · rejillas del local")
        box.setText("¿Qué rejilla pongo en el muro?")
        box.setInformativeText("V60: pared del local de riesgo especial con la zona común (intumescente EI 120). "
                               "210-TA o 25-H: muro de fachada al exterior (no son intumescentes). Luego clic en el "
                               "muro; la medida sale de los cm² exigidos.")
        btns = {}
        for label, model in self.CHOICES:
            b = box.addButton(label, QtWidgets.QMessageBox.AcceptRole)
            btns[b] = model
            if model == CmdRoomVent.last:
                box.setDefaultButton(b)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        from .whatsthis import help_button
        try:
            box.addButton(help_button("RedAire_RoomVent"), QtWidgets.QMessageBox.HelpRole)
        except Exception:
            pass
        box.exec_() if hasattr(box, "exec_") else box.exec()
        model = btns.get(box.clickedButton())
        if model is None:
            return
        CmdRoomVent.last = model

        def done(pts):
            x, y = pts[0][:2]
            objects.begin(doc, "Ventilación natural del local")
            r, made, e = zonas.make_v60_pair(doc, x, y, model=model, z=_work_point_z(doc))
            objects.end(doc)
            if r is None:
                _warn("Ese punto no está en ningún local ni junto a su muro: pincha dentro del local o en su contorno.")
                return
            msg = zonas.v60_message(r, made, e)
            App.Console.PrintMessage("RedAire: " + msg + "\n")
            bar.showMessage("RedAire: " + msg, 15000)
        bar.showMessage(f"RedAire: clic en el muro del local donde va la {model.replace('KOOLAIR ', '')} (Esc cancela)")
        CmdRoomVent.active = PickPoints(Gui.ActiveDocument.ActiveView, 1, _work_point_z(doc), done,
                                        lambda t: bar.showMessage("RedAire: " + t))


class CmdRoomDistribute(_CmdZonas):
    """Zonas comunes: el caudal exigido de cada local en sus rejillas de extracción y de admisión natural."""
    ICON = "RedAire_RoomDistribute.svg"
    MENU = "Repartir caudal de los locales"
    TIP = ("Pone en las rejillas de extracción de cada local su caudal exigido repartido (una medida para todas, "
           "HS 3 tabla 4.1) y en sus rejillas de admisión natural su caudal y medida. Calcula solo.")
    UNDO = ""

    def Activated(self):
        from . import zonas
        zonas.run_distribute(App.ActiveDocument)


class CmdRoomCheck(_CmdZonas):
    """Zonas comunes: informe de ventilación por local con el criterio aplicado (CTE) y su estado."""
    ICON = "RedAire_RoomCheck.svg"
    MENU = "Informe y comprobación CTE de los locales"
    TIP = ("Reparte el caudal, calcula y abre el informe para la memoria: por local, superficie, tipo, criterio y "
           "apartado del CTE, caudal exigido y de proyecto, extractor, rejillas, aporte, riesgo especial del DB-SI y "
           "CUMPLE / NO CUMPLE / PENDIENTE.")
    UNDO = ""

    def Activated(self):
        from . import zonas
        zonas.run_check(App.ActiveDocument)


class _CmdViv(_Cmd):
    """Base de los botones de ventilación de viviendas: activos solo con el ambiente «ventilacion_viviendas»."""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return doc is not None and ambientes.current(doc) == "ventilacion_viviendas"


class CmdDwRoom(_CmdViv):
    """Ventilación de viviendas: dibujar un local de una vivienda (dormitorio, salón, cocina, baño…)."""
    ICON = "RedAire_DwRoom.svg"
    MENU = "Local de vivienda"
    TIP = ("Pregunta de qué vivienda es (o crea una con sus dormitorios), pinchas las esquinas del local sobre el DXF "
           "(o seleccionas su polilínea cerrada) y, al cerrar, eliges el tipo: dormitorio, salón, cocina, baño… "
           "Sale su caudal de la tabla 2.1 del HS 3 y el de toda la vivienda.")

    def Activated(self):
        from . import viviendas
        viviendas.start(App.ActiveDocument)


class CmdDwFromPlan(_CmdViv):
    """Ventilación de viviendas: locales de una vivienda leídos de los rótulos del plano (gui/arq_tool.py)."""
    ICON = "RedAire_DwFromPlan.svg"
    MENU = "Locales desde el plano"
    TIP = ("Pincha dos esquinas que abarquen una vivienda: leo sus rótulos (DORMITORIO, SALÓN, COCINA, BAÑO…) y la "
           "superficie escrita, saco el contorno de cada local de los muros y puertas y te propongo la tabla con tipo "
           "y área. Al aceptar se crean los locales y se cuentan los dormitorios.")
    UNDO = ""

    def Activated(self):
        from . import arq_tool
        arq_tool.start_rooms(App.ActiveDocument)


class CmdDwSetup(_CmdViv):
    """Ventilación de viviendas: dormitorios, bocas, aireadores y tipo de cada local, con caudales y aberturas."""
    ICON = "RedAire_DwSetup.svg"
    MENU = "Datos de las viviendas"
    TIP = ("Por vivienda: dormitorios (tabla 2.1), bocas autorregulables Siber BE o S&P ALIZE BAR, aireadores Siber EA "
           "y dónde va el conducto (4.2.2: junto a un local habitable, en cubierta u otro). Por local: el tipo. Ves al momento caudales, "
           "aberturas de admisión, paso y extracción (tabla 4.1) y el modelo de cada boca y aireador.")

    def Activated(self):
        from . import viviendas
        viviendas.setup_dialog(App.ActiveDocument)


class CmdDwDistribute(_CmdViv):
    """Ventilación de viviendas: el caudal del módulo elegido en las bocas de extracción de cada local húmedo."""
    ICON = "RedAire_DwDistribute.svg"
    MENU = "Repartir caudal de las viviendas"
    TIP = ("Pone en las bocas de extracción dibujadas dentro de cada cocina, baño y aseo el caudal de su boca "
           "autorregulable (repartido si hay varias) y calcula. Avisa de los locales húmedos sin boca.")
    UNDO = ""

    def Activated(self):
        from . import viviendas
        viviendas.run_distribute(App.ActiveDocument)


class CmdDwCheck(_CmdViv):
    """Ventilación de viviendas: informe y comprobación CTE DB-HS 3 por vivienda."""
    ICON = "RedAire_DwCheck.svg"
    MENU = "Comprobar HS 3 de las viviendas"
    TIP = ("Reparte, calcula y abre el informe para la memoria: por vivienda, caudales de la tabla 2.1, equilibrio, "
           "aberturas de la tabla 4.1 con su modelo, bocas dibujadas, sección de los conductos (4.2.2), cocina de "
           "50 l/s aparte y CUMPLE / NO CUMPLE / PENDIENTE con su fuente.")
    UNDO = ""

    def Activated(self):
        from . import viviendas
        viviendas.run_check(App.ActiveDocument)


class CmdConnect(_Cmd):
    """Conectar al conducto los terminales seleccionados que estén fuera de la ruta."""
    ICON = "RedAire_Connect.svg"
    MENU = "Conectar terminales sueltos"
    TIP = ("Conecta al conducto más cercano las rejillas y difusores que estén fuera de la ruta: los "
           "seleccionados o, sin selección, todos los sueltos.")

    def Activated(self):
        """Conecta y recalcula."""
        from . import place_tool
        n = place_tool.connect_selected()
        if n:
            auto_calculate(App.ActiveDocument)
        else:
            _warn("No hay rejillas ni difusores sueltos: todos están ya sobre un conducto. (Con algo "
                  "seleccionado, solo conecta lo seleccionado.)")


class CmdNetwork(_Cmd):
    """Crear red: con líneas seleccionadas (red separada) o, sin selección, con todas las del documento."""
    ICON = "RedAire_Network.svg"
    ACCEL = "R, N"
    MENU = "Crear red de conductos"
    TIP = ("Crea una red con las líneas seleccionadas. Sin selección usa todas las líneas del "
           "documento. Opcional: 'Calcular' ya la crea sola.")

    def Activated(self):
        """Crea la red y abre su panel de criterios."""
        lines = [s.Object for s in Gui.Selection.getSelectionEx() if hasattr(s.Object, "Shape")]
        objects.begin(App.ActiveDocument, "Crear red")
        if lines:
            net = objects.make_network(lines)
            objects.sync_network(net)
        else:
            net = objects.make_auto_network()
        objects.end(App.ActiveDocument)
        App.ActiveDocument.recompute()
        Gui.ActiveDocument.setEdit(net.Name, 0)


def _ask_floor(doc, what: str = "") -> bool:
    """Antes de pedir un clic: deja clara la planta de trabajo (la pregunta si la activa no es de este documento y
    hay varias). False si el técnico cancela."""
    from . import floors as fl
    return not fl.floors(doc) or fl.work_floor(doc, what=what) is not None


def _work_point_z(doc) -> float:
    """Cota del eje de conductos de la planta activa (suelo + altura de instalación); 0 sin plantas."""
    from . import floors as fl
    f = fl.work_floor(doc, ask=False)
    if f is None:
        return 0.0
    return float(f.Cota) + float(getattr(f, "AlturaInstalacion", 0.0) or 0.0)


def apply_fan_setup(src, catalogo: str, humos: str, montaje: str, ubicacion: str = "") -> None:
    """Catálogo, clase de humos, montaje y ubicación (inmerso o no en la zona de riesgo) del extractor o impulsor
    recién colocado."""
    if ubicacion in (src.getEnumerationsOfProperty("Ubicacion") or []):
        src.Ubicacion = ubicacion
    if catalogo in (src.getEnumerationsOfProperty("Catalogo") or []):
        src.Catalogo = catalogo
    if humos in (src.getEnumerationsOfProperty("TemperaturaHumos") or []):
        src.TemperaturaHumos = humos
    if montaje in (src.getEnumerationsOfProperty("Montaje") or []):
        src.Montaje = montaje


def fan_setup_dialog(src):
    """Al colocar un extractor o impulsor de garaje: un cuadro con su catálogo, humos y montaje (modo guiado).
    El modelo lo elige el cálculo (el más pequeño que cumple); se puede fijar después en Propiedades."""
    if not App.GuiUp:
        return None
    from ..core import equipment as eq
    cats = ["ninguno"] + eq.fan_families("ventilador")
    smoke = any(bool(getattr(f, "ControlHumo", False)) for f in _floors_of(src.Document))
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle(f"RedAire · {src.Label}")
    lay = QtWidgets.QFormLayout(dlg)
    info = QtWidgets.QLabel("Elige el ventilador. RedAire elige solo el modelo y su ajuste con el caudal y la "
                            "presión calculados (el más pequeño que cumple). Dime si va inmerso en la zona de "
                            "riesgo (dentro del garaje, le alcanzan los humos) o fuera (sala de ventiladores "
                            "sectorizada, cubierta): con eso propongo la clase de humos, F300 60 del CTE DB-SI 3-8 "
                            "(F400 90 solo si compruebas la UNE 100166). Todo se cambia luego en Propiedades.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addRow(info)
    c_cat = QtWidgets.QComboBox()
    c_cat.addItems(cats)
    pref = next((c for c in cats if "CHGT" in c), "ninguno") if smoke else next(
        (c for c in cats if "CVHT" in c), "ninguno")
    c_cat.setCurrentIndex(cats.index(pref))
    lay.addRow("Catálogo:", c_cat)
    tip = QtWidgets.QLabel("¿No está tu ventilador? Añádelo desde su ficha en «Biblioteca propia» (R, 5).")
    tip.setStyleSheet("QLabel { color: #555; }")
    lay.addRow(tip)
    c_hum = QtWidgets.QComboBox()
    hum = list(src.getEnumerationsOfProperty("TemperaturaHumos") or ["-"])
    c_hum.addItems(hum)
    # clase de humos por defecto: la del CTE DB-SI 3-8 (F300 60, se puede elegir 300 ºC); F400 90 solo si la planta
    # comprueba la UNE 100166 (opcional, desactivada por defecto) y no hay rociadores
    une = any(bool(getattr(f, "ComprobarUNE100166", False)) and not bool(getattr(f, "Rociadores", False))
              for f in _floors_of(src.Document))
    smoke_cls = "400ºC/2h" if une else "300ºC/2h"
    if smoke and smoke_cls in hum:
        c_hum.setCurrentIndex(hum.index(smoke_cls))
    lay.addRow("Clase de humos:", c_hum)
    c_mon = QtWidgets.QComboBox()
    c_mon.addItems(objects.MOUNTINGS)
    lay.addRow("Montaje:", c_mon)
    c_ub = QtWidgets.QComboBox()
    c_ub.addItems(list(objects.LOCATIONS))
    lay.addRow("¿Inmerso en la zona de humos?", c_ub)
    impulsor = getattr(src, "FuncionGaraje", "") == "impulsor"
    c_rep = QtWidgets.QCheckBox(f"Igual para los siguientes {'impulsores' if impulsor else 'extractores'} "
                                "(no vuelvo a preguntar; lo verás en la barra de estado)")
    c_rep.setChecked(True)
    c_rep.setToolTip("Se copia este ajuste a cada nuevo ventilador de la misma función en plantas con el mismo "
                     "control de humo. Para que vuelva a preguntar, desmarca RepetirAjuste en este ventilador.")

    def on_ub(_=None):
        """Clase de humos según la ubicación: extractor siempre (CTE SI 3-8: F300 60; con la UNE, F400 90); impulsor
        fuera de la zona de riesgo, ninguna (UNE 6.9)."""
        fuera = c_ub.currentText().startswith("fuera")
        want = "-" if (impulsor and fuera) or not smoke else smoke_cls
        if want in hum:
            c_hum.setCurrentIndex(hum.index(want))
    c_ub.currentIndexChanged.connect(on_ub)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_GarageExtractor")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addRow(c_rep)
    lay.addRow(bb)
    ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
    if ok:
        apply_fan_setup(src, c_cat.currentText(), c_hum.currentText(), c_mon.currentText(), c_ub.currentText())
        _set_repeat(src, c_rep.isChecked())
        src.Document.recompute()
    return ok


def _set_repeat(src, on: bool) -> None:
    """Propiedad RepetirAjuste del ventilador de garaje: su ajuste se copia a los siguientes de su función."""
    if not hasattr(src, "RepetirAjuste"):
        src.addProperty("App::PropertyBool", "RepetirAjuste", "Garaje",
                        "Copiar catálogo, clase de humos, montaje y ubicación de este ventilador a los siguientes de "
                        "su función (sin volver a preguntar). Desmárcalo para que RedAire pregunte otra vez")
    src.RepetirAjuste = bool(on)


def _smoke_of(src) -> bool:
    """Control de humo de la planta del ventilador (por su cota)."""
    try:
        from .floors import floor_for_z
        f = floor_for_z(src.Document, float(src.Placement.Base.z))
        return bool(getattr(f, "ControlHumo", False)) if f is not None else False
    except Exception:
        return False


def fan_template(src):
    """Ventilador anterior de la misma función, con RepetirAjuste y en una planta con el mismo control de humo, del
    que se copia el ajuste (o None: se pregunta)."""
    role = getattr(src, "FuncionGaraje", "")
    smoke = _smoke_of(src)
    cands = [o for o in src.Document.Objects if o is not src and objects.proxy_type(o) == "RedAire_Source"
             and getattr(o, "FuncionGaraje", "") == role and getattr(o, "RepetirAjuste", False)
             and _smoke_of(o) == smoke]
    return cands[-1] if cands else None


def fan_setup(src):
    """Ajuste del ventilador de garaje recién colocado: copia el del anterior si el técnico lo pidió (y lo dice en
    la barra de estado y en la consola), o abre el cuadro."""
    tpl = fan_template(src)
    if tpl is None:
        return fan_setup_dialog(src)
    apply_fan_setup(src, str(tpl.Catalogo), str(tpl.TemperaturaHumos), str(tpl.Montaje),
                    str(getattr(tpl, "Ubicacion", "")))
    _set_repeat(src, True)
    src.Document.recompute()
    txt = (f"{src.Label}: igual que {tpl.Label} ({tpl.Catalogo}, {tpl.TemperaturaHumos}, {tpl.Montaje}, "
           f"{getattr(tpl, 'Ubicacion', '')}). Cámbialo en Propiedades; para que pregunte, desmarca RepetirAjuste.")
    App.Console.PrintMessage("RedAire: " + txt + "\n")
    try:
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + txt, 15000)
    except Exception:
        pass
    return True


#: qué equipo se coloca con «Ventilador / UTA» según el ambiente (el primero sale propuesto, el técnico lo cambia)
SOURCE_KINDS = {
    "clima": ("UTA", "Ventilador", "Extractor"),
    "ventilacion_viviendas": ("Extractor", "Ventilador"),
    "": ("Ventilador", "UTA", "Extractor"),
}


def source_kinds(ambiente: str):
    """Equipos que se ofrecen al colocar el origen de una red en ese ambiente (sin garaje ni zonas comunes)."""
    if ambiente.startswith("clima_"):
        return SOURCE_KINDS["clima"]
    return SOURCE_KINDS.get(ambiente, SOURCE_KINDS[""])


def apply_source_setup(src, nombre: str, catalogo: str, montaje: str, perdidas: float) -> None:
    """Lo elegido en el cuadro del equipo recién colocado: nombre (tipo), catálogo, montaje y pérdidas internas."""
    if nombre:
        src.Nombre = nombre
        src.Label = nombre
    if catalogo in (src.getEnumerationsOfProperty("Catalogo") or []):
        src.Catalogo = catalogo
    if montaje in (src.getEnumerationsOfProperty("Montaje") or []):
        src.Montaje = montaje
    src.PerdidasInternas = max(0.0, float(perdidas or 0.0))


def source_setup_dialog(src):
    """Al colocar el ventilador o la UTA (fuera del garaje y de zonas comunes, que tienen su cuadro): pregunta qué
    equipo es, de qué fabricante y serie, cómo va montado y sus pérdidas internas. Antes quedaba como «UTA» sin
    catálogo y sin preguntar nada («Acompaña siempre al técnico»; multifabricante: el técnico elige)."""
    if not App.GuiUp:
        return None
    from ..core import equipment as eq
    from . import ambientes
    kinds = list(source_kinds(ambientes.current(src.Document) or ""))
    cats = ["ninguno (curva a mano en Propiedades)"] + eq.fan_families("ventilador")
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle(f"RedAire · {src.Label}")
    lay = QtWidgets.QFormLayout(dlg)
    info = QtWidgets.QLabel("Dime qué equipo es y de qué fabricante. Con una serie de catálogo, RedAire elige el "
                            "modelo y su ajuste con el caudal y la presión calculados (el más pequeño que cumple). "
                            "Sin catálogo, pon su curva en Propiedades: sin curva no se comprueba el punto de "
                            "trabajo. Las pérdidas internas (filtros, baterías, recuperador) son las de la ficha del "
                            "equipo; 0 = no tiene. Todo se cambia luego en Propiedades.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addRow(info)
    c_kind = QtWidgets.QComboBox()
    c_kind.setEditable(True)                          # se puede escribir otro nombre (VE-01, UTA-2…)
    c_kind.addItems(kinds)
    lay.addRow("Equipo:", c_kind)
    c_cat = QtWidgets.QComboBox()
    c_cat.addItems(cats)
    lay.addRow("Fabricante y serie:", c_cat)
    tip = QtWidgets.QLabel("¿No está tu equipo? Añádelo desde su ficha en «Biblioteca propia» (R, 5).")
    tip.setStyleSheet("QLabel { color: #555; }")
    lay.addRow(tip)
    c_mon = QtWidgets.QComboBox()
    c_mon.addItems(objects.MOUNTINGS)
    lay.addRow("Montaje:", c_mon)
    s_dp = QtWidgets.QDoubleSpinBox()
    s_dp.setRange(0.0, 3000.0)
    s_dp.setDecimals(0)
    s_dp.setSuffix(" Pa")
    s_dp.setValue(float(getattr(src, "PerdidasInternas", 0.0) or 0.0))
    lay.addRow("Pérdidas internas (ficha):", s_dp)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_Source")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addRow(bb)
    ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
    if ok:
        cat = c_cat.currentText()
        apply_source_setup(src, c_kind.currentText().strip(), "ninguno" if cat.startswith("ninguno") else cat,
                           c_mon.currentText(), s_dp.value())
        src.Document.recompute()
    return ok


def _floors_of(doc):
    try:
        from . import floors as fl
        return fl.floors(doc)
    except Exception:
        return []


def _pick_source_point(role: str = ""):
    """Sin líneas: clic en la vista y el ventilador queda ahí, a la cota de conductos de la planta activa.
    Luego se traza el conducto desde él (R, T). ``role``: garaje, «extractor» o «impulsor»."""
    from .floors import PickPoints
    doc = App.ActiveDocument
    what = role or "ventilador"
    if not _ask_floor(doc, what):
        return None
    z = _work_point_z(doc)

    def done(pts):
        x, y = pts[0][:2]
        objects.begin(doc, what.capitalize())
        s = objects.make_source(App.Vector(x, y, z), doc, role)
        objects.end(doc)
        doc.recompute()
        if role:
            fan_setup(s)                             # el del anterior si se pidió «igual para los siguientes»
            try:                                     # ¿ha caído en el cuarto de ventiladores del plano?
                from .fan_room_tool import offer_from_fan
                offer_from_fan(s)
            except Exception as e:
                App.Console.PrintWarning(f"RedAire: sala de ventiladores: {e}\n")
        else:
            source_setup_dialog(s)                   # qué equipo, fabricante, montaje y pérdidas: se pregunta
        App.Console.PrintMessage(f"RedAire: {s.Label} en ({x:.0f}, {y:.0f}, {z:.0f}). Ahora traza el conducto "
                                 "desde él (R, T).\n")
    bar = Gui.getMainWindow().statusBar()
    bar.showMessage(f"RedAire: clic en la planta donde va el {what} (Esc cancela)")
    _pick_source_point.active = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                                           lambda t: bar.showMessage("RedAire: " + t))


class CmdSource(_Cmd):
    """Colocar ventilador/UTA en un extremo pinchado (opcional: si no, va al extremo libre)."""
    ICON = "RedAire_Source.svg"
    ACCEL = "R, Q"
    MENU = "Colocar ventilador / UTA"
    TIP = ("Pincha cerca del extremo de una línea: ahí se coloca el ventilador (origen de la red). "
           "Sin nada seleccionado: clic en la planta y luego traza el conducto desde él.")

    def Activated(self):
        """Coloca el ventilador en el extremo pinchado y recalcula."""
        from . import ambientes
        if ambientes.current(App.ActiveDocument) == "zonas_comunes":
            from . import zonas                      # pregunta el local y la serie, aunque haya algo
            Gui.Selection.clearSelection()           # seleccionado de un clic anterior
            return zonas.start_extractor(App.ActiveDocument)
        pts = _picked_endpoints()
        if not pts:                              # nada útil pinchado: se pide el clic (una selección vieja no vale)
            Gui.Selection.clearSelection()
            return _pick_source_point()          # proyecto en blanco: clic en la planta, como en EasyDuct
        if len(pts) != 1:
            _warn("Pincha UNA línea cerca de su extremo (o un vértice) para colocar el ventilador, "
                  "o no selecciones nada y haz clic en la planta.")
            return
        objects.begin(App.ActiveDocument, "Ventilador")
        s = objects.make_source(pts[0])
        objects.end(App.ActiveDocument)
        source_setup_dialog(s)                       # qué equipo, fabricante, montaje y pérdidas: se pregunta
        auto_calculate(App.ActiveDocument)


class _CmdGarageFan(_Cmd):
    """Garaje: colocar un extractor o un impulsor (ventilador con su función y su circuito)."""
    ROLE = ""

    def Activated(self):
        """Siempre pide el clic en la planta (engancha al extremo de un conducto con los enganches de Draft).
        No usa lo que quedó seleccionado: un clic anterior en la vista (una rejilla, un ramal) lo dejaría en
        el extremo de esa línea sin preguntar."""
        Gui.Selection.clearSelection()
        return _pick_source_point(self.ROLE)


class CmdGarageExtractor(_CmdGarageFan):
    """Garaje: extractor, origen de una red de extracción."""
    ROLE = "extractor"
    ICON = "RedAire_GarageExtractor.svg"
    MENU = "Colocar extractor"
    TIP = ("Clic en la planta donde va el extractor (o pincha el extremo de un conducto). Lo que dibujes "
           "después desde él es extracción. Con control de humo: F300 60 (CTE DB-SI SI 3-8 b).")


class CmdGarageImpulsor(_CmdGarageFan):
    """Garaje: impulsor, origen de una red de admisión mecánica."""
    ROLE = "impulsor"
    ICON = "RedAire_GarageImpulsor.svg"
    MENU = "Colocar impulsor"
    TIP = ("Admisión mecánica: clic donde va el impulsor; lo que dibujes desde él es admisión. "
           "Con control de humo, la aportación no pasa de 120 l/s·plaza (SI 3-8 a).")


class CmdGarageNatural(_Cmd):
    """Garaje: rejillas o huecos de admisión natural (sin conducto), con su superficie útil."""
    ICON = "RedAire_GarageNatural.svg"
    MENU = "Rejilla de admisión natural"
    TIP = ("Clic donde va cada persiana de admisión natural (KOOLAIR 210-TA; «manual» para otra con su % de "
           "área libre). «Repartir caudal» le pone caudal y medida (v ≤ 2,5 m/s). Cuenta en Comprobar CTE y "
           "sale en el BC3.")

    def Activated(self):
        from .floors import PickPoints
        from . import ambientes, floors as fl
        doc = App.ActiveDocument
        if not _ask_floor(doc, "rejilla de admisión natural"):
            return
        z = _work_point_z(doc)
        bar = Gui.getMainWindow().statusBar()
        f = fl.floor_for_z(doc, z)
        pick = None
        if f is not None and str(getattr(f, "Ventilacion", "mecánica")) == "natural":   # HS 3 3.1.4.1
            pick = ambientes.natural_choice_dialog(doc, f, z)
            if pick is None:
                return
            z = float(f.Cota) + pick[2]

        def done(pts):
            x, y = pts[0][:2]
            objects.begin(doc, "Rejilla de admisión natural")
            o = objects.make_natural_opening(App.Vector(x, y, z), doc)
            if pick is not None:
                o.Funcion, o.Fachada = pick[0], pick[1]
            objects.end(doc)
            doc.recompute()
            msg = (f"{o.Label} (KOOLAIR 210-TA{', ' + pick[0] + ', fachada ' + pick[1] if pick else ''}) en "
                   f"({x:.0f}, {y:.0f}). {ambientes.natural_hint(doc, z)} Otra: vuelve a pulsar el botón.")
            App.Console.PrintMessage("RedAire: " + msg + "\n")
            bar.showMessage("RedAire: " + msg, 20000)
        bar.showMessage("RedAire: clic donde va la rejilla de admisión natural, en la fachada (Esc cancela). "
                        + ambientes.natural_hint(doc, z))
        CmdGarageNatural.active = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                                             lambda t: bar.showMessage("RedAire: " + t))


def fan_accessory_rows(src):
    """(filas, opciones de boca libre, boca actual) del ventilador de catálogo ``src`` para el diálogo de
    accesorios: filas = [(propiedad, texto, marcado)] sin las que manda la boca libre. None si no es de catálogo."""
    from ..core import fan_accessories as fa
    fr = fan_frame(src)
    if fr is None:
        return None
    box, _, _, positive = fr
    accs, chosen = objects.fan_accessories(src, positive, box)
    hidden = set(fa.controlled_props(positive))
    on = {a.prop for a in chosen}
    rows, seen = [], set()
    for a in accs:
        if a.prop in hidden or a.prop in seen:
            continue
        seen.add(a.prop)
        qty = f"{a.qty} x " if a.qty > 1 else ""
        rows.append((a.prop, f"{fa.ROLES[a.role][1]}: {qty}{a.code}", a.prop in on))
    return rows, list(src.getEnumerationsOfProperty("BocaLibre") or ["libre"]), getattr(src, "BocaLibre", "libre")


def apply_fan_accessories(src, flags, boca=None):
    """Marca/desmarca los accesorios (propiedad → bool), fija la boca libre, redibuja y recalcula."""
    for k, v in flags.items():
        if hasattr(src, k):
            setattr(src, k, bool(v))
    if boca and hasattr(src, "BocaLibre") and boca in (src.getEnumerationsOfProperty("BocaLibre") or []):
        src.BocaLibre = boca
    src.Document.recompute()
    auto_calculate(src.Document, show=False)


class CmdFanAccessories(_Cmd):
    """Accesorios de montaje del extractor / impulsor / ventilador de catálogo S&P en un diálogo."""
    ICON = "RedAire_FanAccessories.svg"
    MENU = "Accesorios del ventilador"
    TIP = ("Elige el extractor, impulsor o ventilador en la lista (de catálogo S&P CHGT, CVHT o TD-SILENT): marca sus "
           "accesorios (acoplamientos elásticos F400, persiana de sobrepresión PER-CR, visera, rejilla, "
           "antirretorno, antivibratorios, tapa) y qué lleva la boca libre. Se dibujan y van al BC3.")

    def Activated(self):
        doc = App.ActiveDocument
        fans = [o for o in Gui.Selection.getSelection() if objects.proxy_type(o) == "RedAire_Source"]
        if not fans:
            allf = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"] if doc else []
            fans = allf if len(allf) == 1 else []
        if not fans and doc is not None:          # varios: se elige en una lista (sin seleccionar antes)
            allf = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"]
            if not allf:
                _warn("Aún no hay ningún extractor, impulsor o ventilador: colócalo primero (barra Trazado).")
                return
            lab, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAire · Accesorios del ventilador",
                                                     "¿De qué ventilador?", [o.Label for o in allf], 0, False)
            if not ok:
                return
            fans = [o for o in allf if o.Label == lab][:1]
        if len(fans) != 1:
            _warn("Elige UN solo extractor, impulsor o ventilador (has seleccionado varios).")
            return
        src = fans[0]
        got = fan_accessory_rows(src)
        if not got or (not got[0] and len(got[1]) <= 1):
            _warn(f"{src.Label}: elige antes su modelo de catálogo (S&P CHGT, CVHT o TD-SILENT) en Propiedades; "
                  "las otras series no traen tabla de accesorios por modelo.")
            return
        rows, opts, cur = got
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle(f"RedAire · Accesorios de {src.Label}")
        lay = QtWidgets.QVBoxLayout(dlg)
        boxes = {}
        for prop, text, on in rows:
            cb = QtWidgets.QCheckBox(text)
            cb.setChecked(on)
            lay.addWidget(cb)
            boxes[prop] = cb
        lay.addWidget(QtWidgets.QLabel("Boca libre (la que no lleva la red):"))
        combo = QtWidgets.QComboBox()
        combo.addItems(opts)
        if cur in opts:
            combo.setCurrentIndex(opts.index(cur))
        lay.addWidget(combo)
        lay.addWidget(QtWidgets.QLabel("La ΔP de la persiana PER-CR (catálogo S&P) se suma a la presión del "
                                       "ventilador; la del resto no la da el catálogo (aviso). Se miden en el BC3 (RA5, ud, sin precio)."))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        from .whatsthis import add_help
        add_help(bb, "RedAire_FanAccessories")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
        if not ok:
            return
        objects.begin(doc, "Accesorios del ventilador")
        apply_fan_accessories(src, {p: cb.isChecked() for p, cb in boxes.items()}, combo.currentText())
        objects.end(doc)


class CmdFittingChoice(_Cmd):
    """Pieza especial a mano (codo de radio, de gajos, a inglete, transición o K de catálogo) en un nudo."""
    ICON = "RedAire_FittingChoice.svg"
    MENU = "Pieza especial (a mano)"
    TIP = ("Pincha el codo o el cambio de sección (p. ej. en la sala de ventiladores) y elige la pieza: codo de "
           "radio, de gajos, a inglete, transición o K del catálogo. Su K sustituye a la automática en el cálculo; "
           "R/D, gajos, θ o K en Propiedades.")

    def Activated(self):
        pts = _picked_on_route(end_tol=500.0)
        if not pts:                              # nada útil pinchado: se pide el clic (una selección vieja no vale)
            Gui.Selection.clearSelection()
            from .route_pick import pick
            pick("pincha el codo o cambio de sección de la ruta donde va la pieza especial", self.place,
                 endpoint=True)
            return
        if len(pts) != 1:
            _warn("Pincha UN codo o cambio de sección de la ruta (cerca del vértice) para la pieza especial.")
            return
        self.place(pts[0])

    @_undo_place
    def place(self, pt):
        from ..core.model import FITTING_PIECES
        piece, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAire · Pieza especial", "Pieza:",
                                                   FITTING_PIECES, 0, False)
        if not ok:
            return
        doc = App.ActiveDocument
        objects.begin(doc, "Pieza especial")
        objects.make_fitting_choice(pt, doc, piece)
        objects.end(doc)
        auto_calculate(doc)


class CmdSilencer(_Cmd):
    """Silenciador circular de catálogo (S&P SIL-CZ / SIL-CZO) en un punto de la ruta."""
    ICON = "RedAire_Silencer.svg"
    MENU = "Silenciador circular"
    TIP = ("Pincha en la ruta, junto al extractor o impulsor: silenciador S&P SIL-CZ (o SIL-CZO). Ø automático "
           "o fijo y longitud 1, 1,5 o 2·D en Propiedades; su ΔP sale de la ficha al caudal del tramo y va al BC3.")

    def Activated(self):
        pts = _picked_on_route()
        if not pts:                              # nada útil pinchado: se pide el clic (una selección vieja no vale)
            Gui.Selection.clearSelection()
            from .route_pick import pick
            pick("pincha en el conducto, junto al ventilador, donde va el silenciador", self.place)
            return
        if len(pts) != 1:
            _warn("Pincha UN punto de la ruta (en el conducto, junto al ventilador) donde va el silenciador.")
            return
        self.place(pts[0])

    @_undo_place
    def place(self, pt):
        mw = Gui.getMainWindow()
        from ..core import silencers as sil
        fam, ok = QtWidgets.QInputDialog.getItem(mw, "RedAire · Silenciador", "Serie:", sil.families(), 0, False)
        if not ok:
            return
        doc = App.ActiveDocument
        objects.begin(doc, "Silenciador")
        objects.make_silencer(pt, doc, fam)
        objects.end(doc)
        auto_calculate(doc)


class CmdGarageCO(_Cmd):
    """Garaje: detección de CO / NO₂ guiada (core/gas_detection.py): reparto automático de detectores en la zona
    de garaje, detectores clic a clic, la central y los paneles de alarma, según el municipio de la planta."""
    ICON = "RedAire_GarageCO.svg"
    MENU = "Detección de CO / NO₂"
    TIP = ("Detectores de CO (o de CO + NO₂ en Madrid y Alcobendas), central y paneles de alarma de la planta "
           "activa. Un cuadro te dice qué pide su municipio (1 cada 200 m², a 1,5-2 m, cobertura de 10 m) y "
           "reparte los detectores solo en la zona de garaje o los pones tú. Cuentan en Comprobar CTE y van al "
           "BC3 con el cableado.")

    def Activated(self):
        from . import ambientes as amb
        from . import floors as fl
        from .floors import PickPoints
        from ..core import gas_detection as gd
        doc = App.ActiveDocument
        fls = fl.floors(doc)
        f = fl.work_floor(doc, what="detección de CO")
        if f is None:
            if not fls:
                _warn("Crea antes las plantas del garaje (Datos del garaje).")
            return
        choice = amb.co_dialog(doc, f)
        if choice is None:
            return
        rule = amb.floor_rule(f)
        if choice == amb.CO_CHOICES[4]:
            out = amb.detection_zones(doc)
            _wt_message(Gui.getMainWindow(), "RedAire · Cobertura de los detectores",
                                              amb.detection_zones_text(out), "")
            return
        if choice == amb.CO_CHOICES[0]:
            objects.begin(doc, "Repartir detectores")
            n = amb.auto_detectors(doc, f)
            objects.end(doc)
            doc.recompute()
            App.Console.PrintMessage(f"RedAire: {n} detectores de {gd.gases_label(rule.no2)} repartidos en "
                                     f"{f.Label}. {amb.co_hint(doc, float(f.Cota))}\n")
            amb.detection_zones(doc)                    # cobertura a la vista: verde cubierto, rojo huecos
            return
        element = {amb.CO_CHOICES[2]: "central", amb.CO_CHOICES[3]: "panel de alarma"}.get(choice, "detector")
        h = {"central": gd.CENTRAL_H, "panel de alarma": gd.PANEL_H}.get(element, gd.H_DEFAULT)
        z = float(f.Cota) + h
        bar = Gui.getMainWindow().statusBar()
        what = {"central": "la central (sitio vigilado, cerca del acceso de peatones)",
                "panel de alarma": "cada panel de alarma (entradas, cada 50 m de circulación)"}.get(
                    element, "cada detector (zonas peor ventiladas)")
        again = element != "central"

        def done(pts):
            x, y = pts[0][:2]
            objects.begin(doc, "Detección de CO")
            o = objects.make_co_detector(App.Vector(x, y, z), doc, element=element,
                                         gases="CO + NO2" if rule.no2 else "CO")
            objects.end(doc)
            doc.recompute()
            msg = f"{o.Label} en ({x:.0f}, {y:.0f}), a {h / 1000:.2f} m del suelo."
            if element == "detector":
                msg += " " + amb.co_hint(doc, z)
                amb.detection_zones(doc)                # la cobertura se actualiza con cada detector
            App.Console.PrintMessage("RedAire: " + msg + "\n")
            if again:
                bar.showMessage(f"RedAire: {msg} Clic en el siguiente (Esc termina)")
                CmdGarageCO.active = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                                                lambda t: bar.showMessage("RedAire: " + t))
        bar.showMessage(f"RedAire: clic donde va {what} (Esc termina)")
        CmdGarageCO.active = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                                        lambda t: bar.showMessage("RedAire: " + t))


class CmdFanPanel(_Cmd):
    """Garaje: cuadro eléctrico de mando de extractores e impulsores, a 1,5 m del suelo de la planta activa."""
    ICON = "RedAire_FanPanel.svg"
    MENU = "Cuadro eléctrico de mando"
    TIP = ("Clic donde va el cuadro de mando y protección de los extractores e impulsores (maniobra por la central "
           "de CO y, con control de humo, prioridad de incendio). Te pregunta el arranque; el modelo, en Propiedades. Sale en el BC3.")
    KIND = "mando"
    WHERE = "el cuadro eléctrico de mando"

    def Activated(self):
        from . import floors as fl
        from .floors import PickPoints
        doc = App.ActiveDocument
        fls = fl.floors(doc)
        f = fl.work_floor(doc, what="cuadro")
        if fls and f is None:
            return
        z = (float(f.Cota) if f is not None else 0.0) + 1500.0
        bar = Gui.getMainWindow().statusBar()

        def done(pts):
            x, y = pts[0][:2]
            start = None
            if self.KIND == "mando":                 # va al BC3: se pregunta, no se supone
                opts = list(objects.FanPanel.STARTS)
                start, ok = QtWidgets.QInputDialog.getItem(
                    Gui.getMainWindow(), "RedAire · Cuadro de mando",
                    "Arranque de los motores de extractores e impulsores:", opts, 0, False)
                if not ok:
                    return
            objects.begin(doc, "Cuadro " + self.KIND)
            o = objects.make_fan_panel(App.Vector(x, y, z), doc, self.KIND)
            if start:
                o.Arranque = start
            objects.end(doc)
            doc.recompute()
            App.Console.PrintMessage(f"RedAire: {o.Label} en ({x:.0f}, {y:.0f})"
                                     + (f", arranque por {start}" if start else "") + ".\n")
        bar.showMessage(f"RedAire: clic donde va {self.WHERE} (Esc cancela)")
        CmdFanPanel.active = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                                        lambda t: bar.showMessage("RedAire: " + t))


class CmdFirePanel(CmdFanPanel):
    """Garaje: cuadro de mando para bomberos de la extracción de humos, junto al acceso."""
    ICON = "RedAire_FirePanel.svg"
    MENU = "Cuadro de bomberos"
    TIP = ("Clic junto al acceso de bomberos: cuadro de mando manual de la extracción de humos (marcha/paro/"
           "automático por ventilador, con prioridad sobre el cuadro de mando y la central de CO). Va al BC3.")
    KIND = "bomberos"
    WHERE = "el cuadro de bomberos (junto al acceso)"


class CmdFancoil(_Cmd):
    """Colocar un fancoil en el extremo pinchado: origen de su red, con su presión disponible."""
    ICON = "RedAire_Fancoil.svg"
    ACCEL = "R, K"
    MENU = "Colocar fancoil"
    TIP = ("Pincha cerca del extremo de la línea donde va el fancoil. En sus propiedades pon el caudal "
           "nominal y la presión estática disponible del fabricante por velocidad (V1, V2, V3): "
           "RedAire elige la velocidad más baja que cumple o avisa si no llega.")

    def Activated(self):
        pts = _picked_endpoints()
        if not pts:                              # nada útil pinchado: se pide el clic (una selección vieja no vale)
            Gui.Selection.clearSelection()
            from .route_pick import pick
            pick("pincha el extremo del conducto donde va el fancoil", self.place, endpoint=True)
            return
        if len(pts) != 1:
            _warn("Pincha UNA línea cerca de su extremo (o un vértice) para colocar el fancoil.")
            return
        self.place(pts[0])

    @_undo_place
    def place(self, pt):
        objects.begin(App.ActiveDocument, "Fancoil")
        fc = objects.make_fancoil(pt)
        objects.end(App.ActiveDocument)
        auto_calculate(App.ActiveDocument)
        try:
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(fc)
        except Exception:
            pass

    def IsActive(self):
        """No en un garaje (allí no hay fancoils, difusores ni recuperadores)."""
        return _not_in_garage(App.ActiveDocument)


class CmdTerminal(_Cmd):
    """Colocar rejillas pinchando en la ruta (extremo o mitad de tramo); pide caudal y calcula."""
    ICON = "RedAire_Terminal.svg"
    ACCEL = "R, G"
    MENU = "Colocar rejillas (imán)"
    KIND = "rejilla"
    TIP = ("Rejillas con imán: acerca la rejilla a un conducto y se pega a la cara lateral, de arriba, "
           "de abajo o al final libre; verde = bien, ámbar = aviso, rojo = no cabe. Clic para ponerla; "
           "R gira, T arriba/abajo, Esc termina y calcula. (Con puntos ya pinchados en la ruta, pone "
           "una en cada uno, como antes.)")

    def Activated(self):
        """Rejillas: imán (sin puntos preseleccionados). Con puntos pinchados en la ruta: uno en cada."""
        pts = _picked_on_route()
        if not pts and self.KIND == "rejilla":
            from . import magnet_tool
            magnet_tool.start()
            return
        q, ok = QtWidgets.QInputDialog.getDouble(Gui.getMainWindow(), "RedAire",
                                                 f"Caudal por terminal (m3/h) — {len(pts)} terminal(es):",
                                                 300.0, 1.0, 100000.0, 0)
        if not ok:
            return
        if not pts:                              # sin puntos pinchados: clic a clic en el conducto (Esc termina)
            self._pick_loop(q)
            return
        objects.begin(App.ActiveDocument, "Terminales")
        for p in pts:
            objects.make_terminal(p, q, kind=self.KIND)
        objects.end(App.ActiveDocument)
        auto_calculate(App.ActiveDocument)

    def _pick_loop(self, q):
        from .route_pick import pick
        n = [0]

        def done(pt):
            with objects.undo_step(App.ActiveDocument, self.MENU):
                objects.make_terminal(pt, q, kind=self.KIND)
                auto_calculate(App.ActiveDocument, show=False)
            n[0] += 1
            pick(f"{n[0]} {self.KIND}(es) puesto(s) de {q:.0f} m³/h. Pincha el siguiente en el conducto, o Esc "
                 "para terminar", done)
        pick(f"pincha en el conducto donde va cada {self.KIND} ({q:.0f} m³/h); Esc termina", done)


class CmdDiffuser(CmdTerminal):
    """Colocar difusores de techo pinchando en la ruta; pide caudal y calcula."""
    ICON = "RedAire_Diffuser.svg"
    ACCEL = "R, H"
    MENU = "Colocar difusores"
    KIND = "difusor"
    TIP = ("Pide el caudal y luego pincha en el conducto donde va cada difusor de techo (en un extremo o a mitad de "
           "tramo); cada uno se calcula al ponerlo y Esc termina. Para elegir modelo de catálogo y conectarlo "
           "con su plenum, usa «Colocar y conectar».")

    def IsActive(self):
        """No en un garaje (allí no hay fancoils, difusores ni recuperadores)."""
        return _not_in_garage(App.ActiveDocument)


class CmdCalculate(_Cmd):
    """Calcular: crea la red si falta, enlaza elementos nuevos, recalcula y muestra resultados."""
    ICON = "RedAire_Calculate.svg"
    MENU = "Calcular red"
    ACCEL = "R, D"
    TIP = "Calcula la ruta dibujada con sus rejillas (crea la red si no existe) y muestra los resultados."

    def Activated(self):
        """Lanza auto_calculate; avisa si no hay ruta dibujada."""
        if auto_calculate(App.ActiveDocument) is None:
            _warn("Dibuja primero la ruta con Línea o Polilínea y coloca las rejillas.")


class CmdResults(_Cmd):
    """Abre el panel de resultados de la red seleccionada (o la primera)."""
    ICON = "RedAire_Results.svg"
    ACCEL = "R, V"
    MENU = "Ver resultados"
    TIP = "Abre el panel de resultados de la red seleccionada."

    def Activated(self):
        """Muestra el panel de resultados."""
        sel = [s.Object for s in Gui.Selection.getSelectionEx()
               if objects.proxy_type(s.Object) == "RedAire_Network"]
        nets = sel or _networks(App.ActiveDocument)
        if not nets:
            _warn("Aún no hay ninguna red calculada: dibuja el conducto (Pasos o R, T) y se calcula sola.")
            return
        from .panels import show_results
        show_results(nets[0])


class CmdQuery(_Cmd):
    """Consultar: pinchas un tramo, una pieza o una rejilla y sale su cálculo."""
    ICON = "RedAire_Query.svg"
    ACCEL = "R, S"
    MENU = "Consultar (clic en un elemento)"
    TIP = ("Abre la ficha de cálculo: pincha un tramo, una pieza o una rejilla y sale su caudal, medida, "
           "velocidad y límite, pérdidas, chapa, soportes y avisos.")

    def Activated(self):
        from . import inspect_tool
        inspect_tool.start(App.ActiveDocument)


class CmdWarnings(_Cmd):
    """Mostrar/ocultar las marcas de aviso en el modelo."""
    ICON = "RedAire_Warnings.svg"
    ACCEL = "R, W"
    MENU = "Mostrar/ocultar avisos"
    TIP = "Pone (o quita) una marca roja sobre cada tramo, pieza o rejilla con avisos. Con Consultar, pincha en ella."

    def Activated(self):
        from . import inspect_tool
        doc = App.ActiveDocument
        if doc.getObject(inspect_tool.MARKS) is not None:
            inspect_tool.show_marks(doc, False)
            return
        auto_calculate(doc, show=False)
        n = inspect_tool.show_marks(doc, True)
        _mark("avisos_vistos")
        from . import ambientes
        if ambientes.current(doc) != "asbuilt_garaje":     # en el as-built, «revisar» es Comprobar la normativa
            _mark("comprobado")
        msg = (f"{n} elementos con avisos marcados en rojo: haz clic en uno con «Consultar» para ver qué "
               "le pasa y cómo arreglarlo. Pulsa de nuevo este botón para quitar las marcas."
               if n else "Sin avisos: todo cumple. Siguiente: el informe y el BC3.")
        App.Console.PrintMessage("RedAire: " + msg + "\n")
        _status(msg)


class CmdDemo(_Cmd):
    """Ejemplo: oficina (examples/oficina.json) en un documento nuevo, ya calculado."""
    ICON = "RedAire_Demo.svg"
    MENU = "Ejemplo: oficina"
    TIP = "Crea un documento nuevo con una red de ejemplo (UTA + 7 difusores) y la calcula."

    def IsActive(self):
        """Siempre activo (crea su propio documento)."""
        return True

    def Activated(self):
        """Construye y calcula el ejemplo."""
        from .demo import build_demo
        build_demo()


class CmdExtraLoss(_Cmd):
    """Pérdida de carga adicional (Pa fijos) en un punto de la ruta."""
    ICON = "RedAire_ExtraLoss.svg"
    MENU = "Pérdida adicional / compuerta"
    TIP = ("Clic en el conducto donde va y elige el tipo (compuerta de regulación o cortafuegos, batería, filtro…) "
           "con su pérdida de catálogo o SMACNA: va al cálculo, al BC3 y al BIM (IfcDamper).")

    def Activated(self):
        """Pide el punto (clic en el conducto si no hay nada pinchado), tipo, Pa, largo y descripción; crea el
        elemento y recalcula."""
        pts = _picked_on_route()
        if not pts:                              # nada útil pinchado: se pide el clic (una selección vieja no vale)
            Gui.Selection.clearSelection()
            from .route_pick import pick
            pick("pincha en el conducto donde va la pérdida adicional o la compuerta", self.place)
            return
        if len(pts) != 1:
            _warn("Pincha UN punto de la ruta donde va la pérdida adicional o la compuerta.")
            return
        self.place(pts[0])

    @_undo_place
    def place(self, pt):
        from ..core.model import EXTRA_KINDS
        pts = [pt]
        mw = Gui.getMainWindow()
        kind, ok = QtWidgets.QInputDialog.getItem(mw, "RedAire", "Tipo:", list(EXTRA_KINDS), 0, False)
        if not ok:
            return
        from ..core.model import REGULATING_DAMPERS
        from ..core.smacna_fittings import DAMPER_METHODS
        method, angle, blades, dp = "catálogo", 0.0, 0, 0.0
        if kind in REGULATING_DAMPERS:
            method, ok = QtWidgets.QInputDialog.getItem(
                mw, "RedAire", "ΔP de la compuerta: catálogo o SMACNA 1990 Tabla 14-18:",
                list(DAMPER_METHODS), 0, False)
            if not ok:
                return
        if kind == "compuerta cortafuegos":
            from . import damper_tool                  # la de catálogo, con su EI y su ΔP: con imán
            damper_tool.start(App.ActiveDocument)
            return
        if method == "catálogo":
            dp, ok = QtWidgets.QInputDialog.getDouble(mw, "RedAire", "Pérdida de carga de catálogo (Pa):",
                                                      50.0, 0.0, 5000.0, 1)
            if not ok:
                return
        else:
            angle, ok = QtWidgets.QInputDialog.getDouble(mw, "RedAire", "Ángulo de cierre (0° = abierta):",
                                                         0.0, 0.0, 80.0, 0)
            if not ok:
                return
            if method.startswith("lamas"):
                blades, ok = QtWidgets.QInputDialog.getInt(mw, "RedAire", "Nº de lamas:", 3, 1, 50)
                blades = blades if ok else 0
        length = 0.0
        if kind != "genérica":
            length, ok = QtWidgets.QInputDialog.getDouble(
                mw, "RedAire", "Largo de la compuerta según catálogo (mm, 0 = dibujo representativo):",
                0.0, 0.0, 3000.0, 0)
            length = length if ok else 0.0
        name, ok = QtWidgets.QInputDialog.getText(mw, "RedAire", "Descripción:",
                                                  text="Pérdida adicional" if kind == "genérica" else kind.capitalize())
        objects.begin(App.ActiveDocument, "Pérdida adicional")
        objects.make_extra_loss(pts[0], dp, name if ok else "", kind=kind, length=length,
                                method=method, angle=angle, blades=blades)
        objects.end(App.ActiveDocument)
        auto_calculate(App.ActiveDocument)


class CmdUpdateResults(_Cmd):
    """Actualizar resultados sin redimensionar: fija todas las medidas actuales y recalcula."""
    ICON = "RedAire_UpdateResults.svg"
    ACCEL = "R, A"
    MENU = "Actualizar resultados (sin redimensionar)"
    TIP = "Fija las medidas actuales de todos los tramos y recalcula pérdidas sin cambiar secciones."

    def Activated(self):
        """Fija medidas de todas las redes y recalcula."""
        doc = App.ActiveDocument
        if not any(n.Name in objects.RESULTS for n in _networks(doc)):
            auto_calculate(doc, show=False)          # sin resultados: se calcula antes de fijar
        nets = _networks(doc)
        if not nets:
            _warn("Aún no hay ninguna red: dibuja el conducto (Pasos o R, T) y se calcula sola.")
            return
        for n in nets:
            objects.lock_all(n)
        auto_calculate(doc)


class CmdResize(_Cmd):
    """Dimensionar todo de nuevo: libera las medidas fijadas y recalcula."""
    ICON = "RedAire_Resize.svg"
    MENU = "Dimensionar todo de nuevo"
    TIP = "Libera todas las medidas fijadas y redimensiona la red."

    def Activated(self):
        """Libera medidas de todas las redes y recalcula."""
        doc = App.ActiveDocument
        nets = _networks(doc)
        if not nets:
            _warn("Aún no hay ninguna red: dibuja el conducto (Pasos o R, T) y se calcula sola.")
            return
        for n in nets:
            objects.clear_locks(n)
        auto_calculate(doc)
        _status("Medidas liberadas: RedAire ha vuelto a dimensionar todas las redes.")


class CmdExportBC3(_Cmd):
    """Mediciones BC3: exporta la medición UNE, terminales y soportación a FIEBDC-3 (Presto)."""
    ICON = "RedAire_ExportBC3.svg"
    ACCEL = "R, X"
    MENU = "Mediciones BC3 (Presto)…"
    TIP = ("Guarda en BC3 para Presto las mediciones de todas las redes (o las seleccionadas), "
           "desglosadas por circuito: conductos UNE, rejillas y cuelgues, sin precios.")

    def Activated(self):
        """Exporta las redes seleccionadas o, sin selección, todas las del documento."""
        sel = [s.Object for s in Gui.Selection.getSelectionEx()
               if objects.proxy_type(s.Object) == "RedAire_Network"]
        nets = sel or _networks(App.ActiveDocument)
        if nets and not any(n.Name in objects.RESULTS for n in nets):
            auto_calculate(App.ActiveDocument, show=False)
        if not nets:
            _warn("Aún no hay ninguna red: dibuja el conducto (Pasos o R, T) y se calcula sola; luego el BC3.")
            return
        from .panels import export_bc3_dialog
        if export_bc3_dialog(nets):
            _mark("bc3")


#: orientación del recuperador en planta → giro (grados): hacia dónde mira la cara del lado del local (impulsión y
#: retorno); la de admisión y expulsión, al lado contrario (core/recovery_geom.py)
_REC_ORIENT = {"impulsión y retorno hacia +X (derecha en planta)": 0.0,
               "impulsión y retorno hacia +Y (arriba en planta)": 90.0,
               "impulsión y retorno hacia −X (izquierda en planta)": 180.0,
               "impulsión y retorno hacia −Y (abajo en planta)": 270.0}
_REC_SIDES = {"RedImpulsion": "impulsión", "RedAdmision": "admisión", "RedRetorno": "extracción del local",
              "RedExpulsion": "expulsión"}


class CmdRecovery(_Cmd):
    """Recuperador de calor de catálogo (Luymar UR-EC, ARFIT ECOEVO 3...)."""
    ICON = "RedAire_Recovery.svg"
    MENU = "Recuperador de calor"
    TIP = ("Coloca un recuperador (pincha un punto o nada) y lo enlaza con las redes de impulsión, "
           "admisión, retorno/extracción y expulsión. Comprueba los dos ventiladores.")

    def Activated(self):
        """Pregunta el local (zonas comunes) y pide el clic donde va; con un conducto seleccionado, ahí (salvo en
        zonas comunes: allí siempre pregunta el local, y lo que quedó seleccionado de un clic anterior no cuenta)."""
        from . import ambientes
        if ambientes.current(App.ActiveDocument) == "zonas_comunes":
            Gui.Selection.clearSelection()
        pts = _picked_on_route() if Gui.Selection.getSelectionEx() else []
        if pts:
            self.create(App.ActiveDocument, pts[0])
            return
        self.guided(App.ActiveDocument)

    def guided(self, doc):
        from . import floors as fl
        from . import zonas
        from .floors import PickPoints
        from .riser_tool import STATE, YELLOW
        room, f = None, None
        cand = zonas.recovery_rooms(doc)
        pair = [r for r in zonas.rooms(doc) if zonas.fan_pair(r)]
        if not cand and pair:                         # salas sin recuperador: su impulsor (lo pregunta el cuadro)
            App.Console.PrintMessage("RedAire: " + ", ".join(r.Label for r in pair) + " va(n) sin recuperador "
                                     "(«Recuperador» sin marcar en sus datos): coloca el impulsor.\n")
            return zonas.start_extractor(doc)
        # un cuadro antes del clic: local (zonas comunes), serie del catálogo y orientación de las bocas
        from ..core import equipment as eq
        fams = eq.fan_families("recuperador")
        prm = App.ParamGet("User parameter:BaseApp/Preferences/Mod/RedAire")
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("RedAire · Recuperador de calor")
        lay = QtWidgets.QVBoxLayout(dlg)
        info = QtWidgets.QLabel()
        info.setWordWrap(True)
        info.setStyleSheet(YELLOW)
        lay.addWidget(info)
        form = QtWidgets.QFormLayout()
        lay.addLayout(form)
        cb = None
        if cand:
            cb = QtWidgets.QComboBox()
            cb.addItems([f"{r.Label} ({ff.Label if ff is not None else 'sin planta'})" for r, ff in cand])
            form.addRow("Local al que da servicio", cb)
            cb.currentIndexChanged.connect(lambda i: info.setText(zonas.recovery_hint(doc, cand[i][0])))
            info.setText(zonas.recovery_hint(doc, cand[0][0]))
        else:
            info.setText("Recuperador de calor: elige la serie del catálogo (RedAire elige el modelo más pequeño que "
                         "cumple con el caudal y la presión de sus redes) y hacia dónde miran sus bocas; luego clic "
                         "donde va el equipo, a la altura de los conductos. Obligatorio desde 0,28 m³/s expulsados "
                         "(RITE IT 1.2.4.5.2.1), eficiencia ≥ 73 % (Reglamento (UE) 1253/2014).")
        fam = QtWidgets.QComboBox()
        fam.addItems(fams)
        last = prm.GetString("RecuperadorFamilia", "")
        if last in fams:
            fam.setCurrentIndex(fams.index(last))
        form.addRow("Serie del catálogo", fam)
        rot = QtWidgets.QComboBox()
        rot.addItems(list(_REC_ORIENT))
        lastr = prm.GetString("RecuperadorGiro", "")
        if lastr in _REC_ORIENT:
            rot.setCurrentIndex(list(_REC_ORIENT).index(lastr))
        form.addRow("Orientación de las bocas", rot)
        ver = QtWidgets.QComboBox()
        ver.setToolTip("En qué lado del equipo van las bocas: elige la que haga cruzarse menos los conductos y pídela así")

        def versiones(_i=0):
            lays = eq.families().get(fam.currentText(), {}).get("layouts", {})
            ver.clear()
            ver.addItems([f"{v}: impulsión y extracción del local, a la {'izquierda' if v.startswith('L') else 'derecha'} "
                          "con el cuadro abajo" for v in lays] or ["única"])
            ver.setEnabled(len(lays) > 1)
        fam.currentIndexChanged.connect(versiones)
        versiones()
        form.addRow("Versión de bocas", ver)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        from .whatsthis import add_help
        add_help(bb, "RedAire_Recovery")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
            return
        if cb is not None:
            room, f = cand[cb.currentIndex()]
        family, orient, version = fam.currentText(), rot.currentText(), ver.currentText().split(":")[0]
        prm.SetString("RecuperadorFamilia", family)
        prm.SetString("RecuperadorGiro", orient)
        fls = fl.floors(doc)
        if f is None and fls:                          # sin local: la planta activa
            f = fl.work_floor(doc, what="recuperador")
            if f is None:
                return
        z = (float(f.Cota) + float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0)) if f is not None else 0.0
        bar = Gui.getMainWindow().statusBar()
        where = f"en {room.Label}" if room is not None else (f"en {f.Label}" if f is not None else "")
        if f is not None:
            fl.activate(f)

        def done(p):
            STATE["pick"] = None
            self.create(doc, App.Vector(p[0][0], p[0][1], z), room, family, _REC_ORIENT.get(orient, 0.0), version)

        bar.showMessage(f"RedAire · Recuperador: clic donde va el equipo {where} (a la altura de los conductos). "
                        "Esc cancela.")
        STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                                   lambda t: bar.showMessage("RedAire · Recuperador: " + t))

    def create(self, doc, point, room=None, family: str = "", angle: float = 0.0, version: str = ""):
        """Crea el recuperador (con la serie y el giro en planta elegidos), enlaza redes por tipo, calcula y
        muestra la pestaña Equipos."""
        objects.begin(doc, "Recuperador")
        rec = objects.make_recovery(point, doc)
        if family and family in (rec.getEnumerationsOfProperty("Familia") or []):
            rec.Familia = family
            rec.Proxy.update_enums(rec)
        if version and version in (rec.getEnumerationsOfProperty("VersionBocas") if hasattr(rec, "VersionBocas") else ()):
            rec.VersionBocas = version
        if angle:
            rec.Placement = App.Placement(rec.Placement.Base, App.Rotation(App.Vector(0, 0, 1), angle))
        if room is not None:
            rec.addProperty("App::PropertyString", "Local", "Recuperador", "Local al que da servicio")
            rec.Local = room.Label
        missing = [(p, k) for p, k in objects.NET_LINKS if getattr(rec, p) is None]
        if missing:                                   # arranque en las bocas sin red, para seguir trazando
            objects.start_lines(rec, [k for _, k in missing])
        objects.end(doc)
        auto_calculate(doc)
        if missing:
            _warn("Recuperador creado" + (f" para {room.Label}" if room is not None else "") +
                  ". He dejado un arranque de 600 mm en cada boca sin red (" +
                  ", ".join(_REC_SIDES.get(p, p) for p, _ in missing) +
                  "): sigue trazando desde su punta y pon las rejillas.\n"
                  "Las bocas están en la propiedad «Bocas» del recuperador. Siguiente: «Dibujar conducto» desde "
                  "la boca de impulsión y la de extracción hasta el local.", "RedAire_Recovery")

    def IsActive(self):
        """No en un garaje (allí no hay fancoils, difusores ni recuperadores)."""
        return _not_in_garage(App.ActiveDocument)


class CmdBIM(_Cmd):
    """Generar modelo BIM: componentes con tipo IFC y propiedades de cálculo, por circuito."""
    ICON = "RedAire_BIM.svg"
    ACCEL = "R, B"
    MENU = "Generar modelo BIM"
    TIP = ("Crea (o regenera) los grupos «BIM · circuito» con un componente BIM por tramo, pieza, "
           "terminal, ventilador y recuperador, con su tipo IFC y sus datos de cálculo.")

    def Activated(self):
        """Recalcula y genera el modelo BIM; resume en un aviso."""
        doc = App.ActiveDocument
        if auto_calculate(doc, show=False) is None:
            _warn("No hay red: dibuja la ruta y coloca las rejillas.")
            return
        from .bim import make_bim
        objects.begin(doc, "Modelo BIM")
        info = make_bim(doc)
        objects.end(doc)
        msg = f"Modelo BIM: {info['elementos']} elementos en {info['redes']} circuito(s)."
        if info["avisos"]:
            msg += "\n\n" + "\n".join(info["avisos"][:15])
        _wt_message(Gui.getMainWindow(), "RedAire", msg, "")


class CmdIFC(_Cmd):
    """Exportar IFC, guiado: qué va, opciones, y calcula + modelo BIM + IFC de una vez."""
    ICON = "RedAire_IFC.svg"
    ACCEL = "R, I"
    MENU = "Exportar IFC…"
    TIP = ("Cuadro guiado: enseña lo que va a salir (tramos, montantes, pantalones, bloqueos, piezas, terminales, "
           "ventiladores, silenciadores, detección CO/NO₂, cuadros, admisión natural, zonas de garaje como "
           "IfcSpace, vigas y pilares propios), calcula, genera el modelo BIM y exporta a IFC4 con un sistema por "
           "circuito y los datos de cálculo en cada elemento (caudal, medida, clase de humos…). Si el plano es un IFC de "
           "arquitectura, sale en sus mismas coordenadas.")

    def Activated(self):
        """Cuadro guiado, exporta y resume."""
        from .export_dialog import ifc_dialog
        doc = App.ActiveDocument
        try:
            info = ifc_dialog(doc)
        except Exception as e:
            _warn(f"No se pudo exportar: {e}")
            return
        if info is None:
            return
        _mark("ifc")
        msg = (f"IFC guardado: {info['elementos']} elementos, {len(info['sistemas'])} sistema(s): "
               + ", ".join(info["sistemas"]))
        if info.get("aviso"):
            msg += "\n\n" + info["aviso"]
        if info.get("coordenadas"):
            msg += "\n\n" + info["coordenadas"]
        av = (info.get("bim") or {}).get("avisos") or []
        if av:
            msg += "\n\nAvisos:\n" + "\n".join(av[:10])
        msg += f"\nGlobalId estables: {info.get('globalid_estables', 0)} (se conservan entre entregas)."
        ids = info.get("ids") or {}
        if ids.get("ok") is True:
            msg += f"\nIDS de RedAire: cumple las {ids.get('especificaciones', 0)} especificaciones."
        elif ids.get("ok") is False:
            msg += f"\nIDS de RedAire: NO cumple: {', '.join(ids.get('fallan', []))}."
        elif ids.get("nota"):
            msg += f"\nIDS: {ids['nota']}."
        if ids.get("informe"):
            msg += f"\nInforme IDS: {ids['informe']}"
        _wt_message(Gui.getMainWindow(), "RedAire", msg, "")


class CmdHelp(_Cmd):
    """Ayuda y versión (HELP.md en un diálogo)."""
    ICON = "RedAire_Help.svg"
    MENU = "Ayuda y versión"
    TIP = "Cómo se usa RedAire, versión instalada y búsqueda de actualizaciones."

    def IsActive(self):
        """Siempre activo."""
        return True

    def Activated(self):
        """Abre el diálogo de ayuda."""
        from .help import show_help
        show_help()


class CmdRiser(_Cmd):
    """Montante entre plantas, guiado como en EasyDuct (extracción, admisión o cualquier circuito)."""
    ICON = "RedAire_Riser.svg"
    MENU = "Montante entre plantas"
    TIP = ("Vertical de una planta a otra: eliges circuito (extracción, admisión…), planta y cota de origen, "
           "planta y cota de destino y, si quieres, la sección; luego un clic en planta. Cerca de un conducto a "
           "esa cota se engancha a él (al final o con una te). Codos, cálculo y BC3 salen solos.")

    def Activated(self):
        from . import riser_tool
        riser_tool.start(App.ActiveDocument)


class CmdRoofRiser(_CmdZonas):
    """Zonas comunes: vertical desde el conducto del local hasta la boca de expulsión en cubierta."""
    ICON = "RedAire_RoofRiser.svg"
    MENU = "Vertical hasta cubierta"
    TIP = ("Eliges la planta del local y si la cubierta es transitable; RedAire te dice los forjados que cruza. Clic en "
           "el patinillo junto al conducto: sube hasta la boca de expulsión (1 m sobre la cubierta, 2 m si es "
           "transitable), avisa de tomas a menos de 3 m (HS 3, 3.2.1.4) y de la sectorización de cada forjado.")
    UNDO = ""

    def IsActive(self):
        from . import ambientes
        doc = App.ActiveDocument
        return doc is not None and (ambientes.current(doc) in ("zonas_comunes", "ventilacion_viviendas")
                                    or ambientes.is_garage(doc))

    def Activated(self):
        from . import riser_tool
        riser_tool.start_roof(App.ActiveDocument)


class CmdWhatsThis(_Cmd):
    """«?»: ayuda de cualquier herramienta sin salir de RedAire (señalar un botón, buscar o elegir en la lista)."""
    ICON = "RedAire_WhatsThis.svg"
    MENU = "? ¿Qué es esto?"
    TIP = ("Pulsa «?» y luego cualquier botón de RedAire (o un paso del panel Pasos): te dice qué hace, cómo se "
           "usa, dónde está y qué norma y criterio aplica. También tiene buscador y la lista de herramientas.")
    ACCEL = "R, 1"

    def IsActive(self):
        """Siempre activo."""
        return True

    def Activated(self):
        """Abre la ventana «?» y entra en el modo de señalar un botón."""
        from . import whatsthis
        whatsthis.show()
        whatsthis.start_pick()


class CmdCheatSheet(_Cmd):
    """Hoja de ayuda: flujo, atajos, imán, copiar zona, numeración y catálogos (ventana que no bloquea)."""
    ICON = "RedAire_CheatSheet.svg"
    MENU = "Hoja de ayuda"
    TIP = "Resumen de bolsillo: flujo de trabajo, atajos, imán, copiar zona y catálogos. Se queda abierta."
    ACCEL = "R, U"

    def IsActive(self):
        """Siempre activo."""
        return True

    def Activated(self):
        """Abre la hoja de ayuda."""
        from .help import show_sheet
        show_sheet()


class CmdAssistant(_Cmd):
    """Asistente Claude: chat con Claude sobre el proyecto abierto (y conexión con Claude Desktop por MCP)."""
    ICON = "RedAire_Assistant.svg"
    MENU = "Asistente Claude"
    ACCEL = "R, 0"
    TIP = ("Abre un chat con Claude que mira tu proyecto: te dice qué paso toca y qué botón pulsar, explica "
           "resultados y avisos, y pide permiso antes de cambiar nada. También conecta RedAire con Claude "
           "Desktop o Claude Code (MCP).")
    UNDO = ""          # el panel no toca el documento; cada herramienta que lo cambia hace su propio paso

    def IsActive(self):
        """Siempre activo (sin documento, Claude te dice cómo empezar)."""
        return True

    def Activated(self):
        from . import assistant
        assistant.start()


class CmdUpdate(_Cmd):
    """Buscar actualizaciones en GitHub e instalarlas."""
    ICON = "RedAire_Update.svg"
    MENU = "Buscar actualizaciones"
    TIP = "Comprueba si hay una versión nueva publicada en GitHub y la instala."

    def IsActive(self):
        """Siempre activo."""
        return True

    def Activated(self):
        """Comprueba la versión publicada y ofrece instalarla."""
        from .help import check_and_install
        check_and_install()


COMMANDS = {
    "RedAire_Network": CmdNetwork(),
    "RedAire_WhatsThis": CmdWhatsThis(),
    "RedAire_Riser": CmdRiser(),
    "RedAire_RoofRiser": CmdRoofRiser(),
    "RedAire_Source": CmdSource(),
    "RedAire_Route": CmdRoute(),
    "RedAire_Branch": CmdBranch(),
    "RedAire_Guide": CmdGuide(),
    "RedAire_Place": CmdPlace(),
    "RedAire_GrilleLayout": CmdGrilleLayout(),
    "RedAire_FanRoom": CmdFanRoom(),
    "RedAire_Connect": CmdConnect(),
    "RedAire_Series": CmdSeries(),
    "RedAire_Floors": CmdFloors(),
    "RedAire_AlignFloors": CmdAlignFloors(),
    "RedAire_Report": CmdReport(),
    "RedAire_Workshop": CmdWorkshop(),
    "RedAire_Labels": CmdLabels(),
    "RedAire_Sheet": CmdSheet(),
    "RedAire_Joint": CmdJoint(),
    "RedAire_CopyArea": CmdCopyArea(),
    "RedAire_Text": CmdText(),
    "RedAire_Library": CmdLibrary(),
    "RedAire_Dimension": CmdDimension(),
    "RedAire_LockSize": CmdLockSize(),
    "RedAire_Noise": CmdNoise(),
    "RedAire_Simulate": CmdSimulate(),
    "RedAire_Thermal": CmdThermal(),
    "RedAire_CutLine": CmdCutLine(),
    "RedAire_Flex": CmdFlex(),
    "RedAire_ExportView": CmdExportView(),
    "RedAire_Query": CmdQuery(),
    "RedAire_Warnings": CmdWarnings(),
    "RedAire_Terminal": CmdTerminal(),
    "RedAire_Fancoil": CmdFancoil(),
    "RedAire_Diffuser": CmdDiffuser(),
    "RedAire_Calculate": CmdCalculate(),
    "RedAire_Results": CmdResults(),
    "RedAire_Demo": CmdDemo(),
    "RedAire_ExtraLoss": CmdExtraLoss(),
    "RedAire_UpdateResults": CmdUpdateResults(),
    "RedAire_Resize": CmdResize(),
    "RedAire_ExportBC3": CmdExportBC3(),
    "RedAire_Recovery": CmdRecovery(),
    "RedAire_BIM": CmdBIM(),
    "RedAire_IFC": CmdIFC(),
    "RedAire_AllDocs": CmdAllDocs(),
    "RedAire_Help": CmdHelp(),
    "RedAire_CheatSheet": CmdCheatSheet(),
    "RedAire_Organizer": CmdOrganizer(),
    "RedAire_Components": CmdComponents(),
    "RedAire_Balance": CmdBalance(),
    "RedAire_Clash": CmdClash(),
    "RedAire_FireSectors": CmdFireSectors(),
    "RedAire_FireDampers": CmdFireDampers(),
    "RedAire_FireDamper": CmdFireDamper(),
    "RedAire_FireDuct": CmdFireDuct(),
    "RedAire_Ambiente": CmdAmbiente(),
    "RedAire_Start": CmdStart(),
    "RedAire_GarageDistribute": CmdGarageDistribute(),
    "RedAire_GarageExtractor": CmdGarageExtractor(),
    "RedAire_GarageImpulsor": CmdGarageImpulsor(),
    "RedAire_GarageNatural": CmdGarageNatural(),
    "RedAire_GarageCO": CmdGarageCO(),
    "RedAire_Silencer": CmdSilencer(),
    "RedAire_FanAccessories": CmdFanAccessories(),
    "RedAire_FanPanel": CmdFanPanel(),
    "RedAire_GarageSetup": CmdGarageSetup(),
    "RedAire_GarageZones": CmdGarageZones(),
    "RedAire_GarageCFD": CmdGarageCFD(),
    "RedAire_GarageArea": CmdGarageArea(),
    "RedAire_FloorSlope": CmdFloorSlope(),
    "RedAire_ReadPlan": CmdReadPlan(),
    "RedAire_CountParking": CmdCountParking(),
    "RedAire_Structure": CmdStructure(),
    "RedAire_FirePanel": CmdFirePanel(),
    "RedAire_GarageOutlet": CmdGarageOutlet(),
    "RedAire_FittingChoice": CmdFittingChoice(),
    "RedAire_GarageCheck": CmdGarageCheck(),
    "RedAire_AsBuiltLayers": CmdAsBuiltLayers(),
    "RedAire_AsBuiltBuild": CmdAsBuiltBuild(),
    "RedAire_AsBuiltAlign": CmdAsBuiltAlign(),
    "RedAire_AsBuiltMeasure": CmdAsBuiltMeasure(),
    "RedAire_Room": CmdRoom(),
    "RedAire_RoomSetup": CmdRoomSetup(),
    "RedAire_RoomVent": CmdRoomVent(),
    "RedAire_RoomDistribute": CmdRoomDistribute(),
    "RedAire_ClimaLocal": CmdClimaLocal(),
    "RedAire_ClimaReparto": CmdClimaReparto(),
    "RedAire_RoomCheck": CmdRoomCheck(),
    "RedAire_GymSetup": CmdGymSetup(),
    "RedAire_GymCheck": CmdGymCheck(),
    "RedAire_ArqLocales": CmdArqLocales(),
    "RedAire_TrazarLocal": CmdTrazarLocal(),
    "RedAire_DwRoom": CmdDwRoom(),
    "RedAire_DwFromPlan": CmdDwFromPlan(),
    "RedAire_DwSetup": CmdDwSetup(),
    "RedAire_DwDistribute": CmdDwDistribute(),
    "RedAire_DwCheck": CmdDwCheck(),
    "RedAire_Assistant": CmdAssistant(),
    "RedAire_Update": CmdUpdate(),
}


def register():
    """Registra todos los comandos en FreeCAD (lo llama InitGui.Initialize)."""
    for name, cmd in COMMANDS.items():
        Gui.addCommand(name, cmd)
    install_labels_observer()                         # etiquetas al día tras cada recálculo
    install_ambiente_observer()                       # barras del ambiente al cambiar de documento
