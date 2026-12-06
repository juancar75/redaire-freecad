# SPDX-License-Identifier: GPL-3.0-or-later
"""Sustituto mínimo del módulo Part (sin OpenCascade)."""
from FreeCAD import Placement, Vector


class Line:
    pass


class _Vertex:
    def __init__(self, p):
        self.Point = Vector(p)


class Shape:
    def __init__(self, kind="null", children=None, edges=None):
        self.kind = kind
        self.children = children or []
        self.Edges = edges or []
        self.Placement = Placement()

    def isNull(self):
        return self.kind == "null"

    @property
    def Faces(self):
        """Una «cara» por sólido (bastan para contar caras de cada elemento)."""
        if self.kind == "compound":
            return [f for c in self.children for f in c.Faces]
        return [self] if self.kind in ("solid", "face", "shell") else []

    def extrude(self, v):
        return Shape("solid")

    def cut(self, other):
        return Shape("solid")

    def revolve(self, base, axis, angle):
        return Shape("solid")

    def copy(self):
        return Shape(self.kind, list(self.children), list(self.Edges))

    def transformShape(self, m):
        pass

    def rotate(self, base, axis, angle):
        pass

    def scale(self, factor, base=None):
        pass

    def isValid(self):
        return True

    @property
    def Volume(self):
        return 1.0

    @property
    def OuterWire(self):
        return Shape("wire")


class _Edge(Shape):
    def __init__(self, a, b):
        super().__init__("edge")
        self.Curve = Line()
        self.Vertexes = [_Vertex(a), _Vertex(b)]
        self.Edges = [self]


class LineSegment:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def toShape(self):
        return _Edge(self.a, self.b)


class Arc(LineSegment):
    def __init__(self, a, m, b):
        super().__init__(a, b)

    def toShape(self):
        return Shape("arc")


def makeBox(*a):
    return Shape("solid")


def makeCylinder(*a):
    return Shape("solid")


def makeTorus(*a):
    return Shape("solid")


def makeLine(*a):
    return Shape("edge")


def makePolygon(pts=None, *a):
    """Polilínea con sus aristas rectas y vértices en orden (como OpenCascade)."""
    pts = [Vector(p) for p in (pts or [])]
    w = Shape("wire", edges=[_Edge(a, b) for a, b in zip(pts, pts[1:])])
    w.Vertexes = [_Vertex(p) for p in pts]
    return w


def makeSphere(*a):
    return Shape("solid")


def makePlane(*a):
    return Shape("face")


def makeCircle(*a):
    return Shape("edge")


def Wire(edges):
    return Shape("wire")


def Face(wire):
    return Shape("face")


def Vertex(p):
    return _Vertex(p)


def makeCompound(shapes):
    return Shape("compound", children=list(shapes))


def makeLoft(wires, solid=False, ruled=False):
    return Shape("solid")
