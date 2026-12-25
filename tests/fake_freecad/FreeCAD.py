# SPDX-License-Identifier: GPL-3.0-or-later
"""Sustituto mínimo de FreeCAD para probar la lógica de la GUI sin FreeCAD.

Solo implementa lo que usa RedAire. NO valida la geometría real de OpenCascade.
"""
import math
import tempfile

GuiUp = False


class Vector:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        if not isinstance(x, (int, float)):
            x, y, z = tuple(x)
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __iter__(self):
        return iter((self.x, self.y, self.z))

    def __sub__(self, o):
        return Vector(self.x - o.x, self.y - o.y, self.z - o.z)

    def __add__(self, o):
        return Vector(self.x + o.x, self.y + o.y, self.z + o.z)

    def __mul__(self, k):
        return Vector(self.x * k, self.y * k, self.z * k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def normalize(self):
        n = self.Length or 1.0
        self.x, self.y, self.z = self.x / n, self.y / n, self.z / n
        return self

    @property
    def Length(self):
        return math.sqrt(self.x ** 2 + self.y ** 2 + self.z ** 2)


class Rotation:
    """Giro (eje, grados) como el de FreeCAD; Angle en radianes."""

    def __init__(self, axis=None, angle=0.0):
        import math
        self.Axis = axis if isinstance(axis, Vector) else Vector(0, 0, 1)
        self.Angle = math.radians(float(angle or 0.0))


class Matrix:
    def __init__(self, *a):
        self.a = a
        assert len(a) == 16


class Placement:
    def __init__(self, base=None, rot=None):
        self.Base = base if isinstance(base, Vector) else Vector()
        self.Rotation = rot if isinstance(rot, Rotation) else Rotation()


class _Console:
    def PrintMessage(self, m):
        print(m, end="")

    PrintWarning = PrintError = PrintMessage


Console = _Console()


def getUserAppDataDir():
    return tempfile.gettempdir()


class _Obj:
    def __init__(self, doc, typ, name):
        object.__setattr__(self, "_enums", {})
        object.__setattr__(self, "_props", set())
        self.Document, self.TypeId, self.Name, self.Label = doc, typ, name, name
        self.Placement = Placement()
        self.Shape = None

    def __setattr__(self, k, v):
        enums = self.__dict__.get("_enums", {})
        if k in enums:
            if isinstance(v, list):
                enums[k] = v
                v = v[0]
            elif v not in enums[k]:
                raise ValueError(f"{v} no es válido para {k}")
        object.__setattr__(self, k, v)
        proxy = self.__dict__.get("Proxy")
        if k in self.__dict__.get("_props", ()) and hasattr(proxy, "onChanged"):
            proxy.onChanged(self, k)   # como FreeCAD al cambiar una propiedad

    def addProperty(self, typ, name, group="", doc=""):
        self._props.add(name)
        self.__dict__.setdefault("_groups", {})[name] = group
        defaults = {"App::PropertyFloat": 0.0, "App::PropertyString": "", "App::PropertyBool": False,
                    "App::PropertyFloatList": [], "App::PropertyLinkList": [],
                    "App::PropertyStringList": []}
        if typ == "App::PropertyEnumeration":
            self._enums[name] = []
            object.__setattr__(self, name, None)
        else:
            object.__setattr__(self, name, defaults.get(typ))
        return self

    def getEnumerationsOfProperty(self, name):
        return list(self._enums[name]) if name in self._enums else None

    @property
    def PropertiesList(self):
        return sorted(self._props)

    def getGroupOfProperty(self, name):
        return getattr(self, "_groups", {}).get(name, "")

    def setEditorMode(self, *a):
        pass

    def touch(self):
        pass


class Document:
    def __init__(self, name):
        self.Name = name
        self.Label = name
        self.Objects = []

    def addObject(self, typ, name):
        if self._tx is None:
            self.loose += 1
        n = name
        i = 1
        while any(o.Name == n for o in self.Objects):
            n = f"{name}{i:03d}"
            i += 1
        o = _Obj(self, typ, n)
        if typ == "App::DocumentObjectGroup":
            o.Group = []
            o.addObject = lambda x, g=o: g.Group.append(x)
        self.Objects.append(o)
        return o

    def getObject(self, name):
        return next((o for o in self.Objects if o.Name == name), None)

    def removeObject(self, name):
        if self._tx is None:
            self.loose += 1
        self.Objects = [o for o in self.Objects if o.Name != name]

    def recompute(self):
        order = {"RedAire_Network": 1, "RedAire_Recovery": 2}   # como el grafo de dependencias
        for o in sorted(self.Objects, key=lambda o: order.get(getattr(getattr(o, "Proxy", None), "Type", ""), 0)):
            p = getattr(o, "Proxy", None)
            if p is not None:
                p.execute(o)

    # Deshacer: como FreeCAD, abrir una transacción con otra abierta cierra la anterior. ``undo`` guarda los pasos
    # cerrados y ``loose`` cuenta los objetos creados o borrados fuera de una transacción (no se podrían deshacer).
    _tx = None
    loose = 0

    def openTransaction(self, name=""):
        if self._tx is not None:
            self.commitTransaction()
        self._tx = name or "?"

    def commitTransaction(self):
        if self._tx is not None:
            self.__dict__.setdefault("undo", []).append(self._tx)
        self._tx = None

    def abortTransaction(self):
        self._tx = None

    @property
    def HasPendingTransaction(self):
        return self._tx is not None


ActiveDocument = None


def newDocument(name):
    global ActiveDocument
    ActiveDocument = Document(name)
    return ActiveDocument
