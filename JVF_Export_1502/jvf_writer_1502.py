# -*- coding: utf-8 -*-
"""
Zapis souboru JVF DTM 1.5.0.2 (zmenove vety, ZaznamObjektuIns).

Modul nezavisi na QGIS - pracuje jen s cistymi daty (hodnoty atributu
a seznamy souradnic), takze ho lze testovat proti XSD mimo QGIS.
Kompatibilni s Pythonem 3.6 (QGIS 3.2).
"""

import re
import xml.etree.ElementTree as ET
from datetime import datetime

from .dtm_model_1502 import JVF_VERSION, OBJECTS, GROUPS, ATTRS


NS_OBJTYP = "objtyp"
NS_CMN = "cmn"
NS_ATR = "atr"
NS_GML = "http://www.opengis.net/gml/3.2"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"

for _p, _u in (("objtyp", NS_OBJTYP), ("cmn", NS_CMN), ("atr", NS_ATR),
               ("gml", NS_GML), ("xsi", NS_XSI)):
    ET.register_namespace(_p, _u)

# Hodnota "nevyplneno" zapisovana jako xsi:nil="true" (jen u nillable atributu)
NIL = "__XSI_NIL__"

GEOM_CODE = {"bod": "01", "linie": "02", "plocha": "03"}

TYP_ZAPISU = "změnové věty"


def q(ns, name):
    return "{%s}%s" % (ns, name)


# ---------------------------------------------------------------------------
# Hodnoty atributu
# ---------------------------------------------------------------------------

def is_empty(value):
    """True pro None, prazdny retezec a NULL z QGIS (QVariant/QDate isNull)."""
    if value is None:
        return True
    if hasattr(value, "isNull"):
        try:
            if value.isNull():
                return True
        except Exception:
            pass
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def normalize(attr, value):
    """Prevede hodnotu (z formulare nebo z pole vrstvy) na retezec pro XML.
    Vraci None, pokud je hodnota prazdna."""
    if value == NIL:
        return NIL
    if is_empty(value):
        return None
    d = ATTRS[attr]
    b = d.get("b")
    # QDate / QDateTime z QGIS
    if hasattr(value, "toString") and hasattr(value, "isValid") and not isinstance(value, str):
        try:
            if b == "dt":
                return value.toString("yyyy-MM-ddThh:mm:ss")
            return value.toString("yyyy-MM-dd")
        except Exception:
            value = str(value)
    if b == "bool":
        if isinstance(value, bool):
            return "true" if value else "false"
        s = str(value).strip().lower()
        if s in ("true", "1", "ano", "a", "yes", "y", "t"):
            return "true"
        if s in ("false", "0", "ne", "n", "no", "f"):
            return "false"
        return str(value).strip()
    if b == "int":
        if isinstance(value, bool):
            return "1" if value else "0"
        if isinstance(value, float) and value == int(value):
            return str(int(value))
        s = str(value).strip()
        if re.match(r"^[+-]?\d+\.0+$", s):
            s = s.split(".")[0]
        return s
    if b == "dec":
        s = str(value).strip().replace(",", ".")
        return s
    return str(value).strip()


def check(attr, value):
    """Zkontroluje normalizovanou hodnotu proti modelu.
    Vraci prazdny retezec, nebo popis chyby."""
    d = ATTRS[attr]
    if value == NIL:
        return "" if d.get("nil") else "hodnota je povinná (nelze nechat nevyplněnou)"
    if value is None:
        return ""
    b = d.get("b")
    en = d.get("enum")
    if b == "int":
        if not re.match(r"^[+-]?\d+$", value):
            return "„{}“ není celé číslo".format(value)
        n = int(value)
        if en and n not in [int(v) for v, _ in en]:
            return "„{}“ není v číselníku".format(value)
        if "min" in d and n < d["min"]:
            return "„{}“ je menší než {}".format(value, d["min"])
        if "max" in d and n > d["max"]:
            return "„{}“ je větší než {}".format(value, d["max"])
        return ""
    if b == "dec":
        if not re.match(r"^[+-]?(\d+(\.\d*)?|\.\d+)$", value):
            return "„{}“ není číslo".format(value)
        if "fd" in d and len(value.split(".")[1] if "." in value else "") > d["fd"]:
            return "„{}“ má více než {} desetinných míst".format(value, d["fd"])
        return ""
    if b == "bool":
        return "" if value in ("true", "false") else "„{}“ není true/false".format(value)
    if b in ("date", "dt"):
        fmt = "%Y-%m-%d" if b == "date" else "%Y-%m-%dT%H:%M:%S"
        try:
            datetime.strptime(value, fmt)
            return ""
        except ValueError:
            return "„{}“ není platné datum {}".format(value, "RRRR-MM-DD" if b == "date" else "RRRR-MM-DDThh:mm:ss")
    # text
    if en and value not in [v for v, _ in en]:
        return "„{}“ není v číselníku".format(value)
    if "maxlen" in d and len(value) > d["maxlen"]:
        return "je delší než {} znaků".format(d["maxlen"])
    if "minlen" in d and len(value) < d["minlen"]:
        return "je kratší než {} znaků".format(d["minlen"])
    if d.get("pattern") and not re.match("^(?:%s)$" % d["pattern"], value):
        return "„{}“ neodpovídá povolenému tvaru".format(value)
    return ""


def record_attrs(obj_key):
    """Seznam (atribut, povinny, skupina|None) v poradi zapisu pro dany objekt."""
    o = OBJECTS[obj_key]
    out = []
    for gname, gtype, greq in o["groups"]:
        for a, req in GROUPS[gtype]:
            out.append((a, req and greq, gname))
    for a, req in o["attrs"]:
        out.append((a, req, None))
    return out


def missing_required(obj_key, values):
    """Povinne atributy bez hodnoty (NIL se pocita jako vyplneno)."""
    return [a for a, req, _ in record_attrs(obj_key) if req and values.get(a) is None]


# ---------------------------------------------------------------------------
# Geometrie
# ---------------------------------------------------------------------------

def _fmt_pos(pt, dim):
    if dim == 3:
        z = pt[2] if len(pt) > 2 and pt[2] is not None and pt[2] == pt[2] else 0.0
        return "%.2f %.2f %.2f" % (pt[0], pt[1], z)
    return "%.2f %.2f" % (pt[0], pt[1])


def _xy_key(pt):
    return "%.2f %.2f" % (pt[0], pt[1])


def _dedupe(points):
    """Odstrani po sobe jdouci body, ktere po zaokrouhleni na 2 des. mista splynou
    (jinak DMVS hlasi "nulová úsečka linie")."""
    out = []
    for p in points:
        if not out or _xy_key(out[-1]) != _xy_key(p):
            out.append(p)
    return out


def _close_ring(ring):
    ring = _dedupe(ring)
    if len(ring) > 1 and _xy_key(ring[0]) == _xy_key(ring[-1]):
        ring = ring[:-1]
    return list(ring) + [ring[0]] if ring else []


def check_geometry(kind, geom):
    """Vrati prazdny retezec, nebo popis, proc geometrii nelze zapsat."""
    if not geom:
        return "prázdná geometrie"
    if kind == "bod":
        return "" if len(geom) >= 1 else "bod bez souřadnic"
    if kind == "linie":
        return "" if len(_dedupe(geom)) >= 2 else "linie má méně než 2 různé body"
    for i, ring in enumerate(geom):
        if len(_close_ring(ring)) < 4:
            return "{} plochy má méně než 4 body".format("vnější hranice" if i == 0 else "otvor")
    return ""


def _write_geometry(parent, obj, geom, gml_id):
    dim = obj["gdim"]
    wrapper = ET.SubElement(parent, q(NS_CMN, obj["wrapper"]))
    att = {q(NS_GML, "id"): gml_id, "srsName": "EPSG:5514", "srsDimension": str(dim)}
    kind = obj["geom"]
    if kind == "bod":
        prop = ET.SubElement(wrapper, q(NS_GML, "pointProperty"))
        g = ET.SubElement(prop, q(NS_GML, "Point"), att)
        ET.SubElement(g, q(NS_GML, "pos")).text = _fmt_pos(geom[0], dim)
    elif kind == "linie":
        prop = ET.SubElement(wrapper, q(NS_GML, "curveProperty"))
        g = ET.SubElement(prop, q(NS_GML, "LineString"), att)
        ET.SubElement(g, q(NS_GML, "posList")).text = " ".join(_fmt_pos(p, dim) for p in _dedupe(geom))
    else:
        prop = ET.SubElement(wrapper, q(NS_GML, "surfaceProperty"))
        g = ET.SubElement(prop, q(NS_GML, "Polygon"), att)
        for i, ring in enumerate(geom):
            b = ET.SubElement(g, q(NS_GML, "exterior" if i == 0 else "interior"))
            lr = ET.SubElement(b, q(NS_GML, "LinearRing"))
            ET.SubElement(lr, q(NS_GML, "posList")).text = " ".join(_fmt_pos(p, dim) for p in _close_ring(ring))


# ---------------------------------------------------------------------------
# Dokument
# ---------------------------------------------------------------------------

def _indent(elem, level=0):
    pad = "\n" + level * "  "
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = pad + "  "
        if not elem.tail or not elem.tail.strip():
            elem.tail = pad
        child = None
        for child in elem:
            _indent(child, level + 1)
        if child is not None and (not child.tail or not child.tail.strip()):
            child.tail = pad
    else:
        if level and (not elem.tail or not elem.tail.strip()):
            elem.tail = pad


def _set_value(parent, attr, value):
    el = ET.SubElement(parent, q(NS_ATR, attr))
    if value == NIL:
        el.set(q(NS_XSI, "nil"), "true")
    else:
        el.text = value


def build_document(obj_key, records, now=None):
    """
    Sestavi ElementTree dokumentu JVF DTM 1.5.0.2.

    obj_key  - klic objektu v OBJECTS (nazev elementu bloku, napr. "TechnickyKanal")
    records  - seznam (values, geom):
               values = {atribut: normalizovany retezec | NIL | None}
               geom   = bod: [(x, y, z)], linie: [(x, y, z), ...],
                        plocha: [vnejsi_prstenec, otvor1, ...] (prstenec = [(x, y, z), ...])
    """
    obj = OBJECTS[obj_key]
    ns = obj["ns"]
    ET.register_namespace(ns, ns)
    now = now or datetime.now()

    root = ET.Element(q(NS_OBJTYP, "JVFDTM"))
    dj = ET.SubElement(root, q(NS_OBJTYP, "DataJVFDTM"))
    ET.SubElement(dj, q(NS_CMN, "VerzeJVFDTM")).text = JVF_VERSION
    ET.SubElement(dj, q(NS_CMN, "DatumZapisu")).text = now.strftime("%Y-%m-%dT%H:%M:%S")
    ET.SubElement(dj, q(NS_CMN, "TypZapisu")).text = TYP_ZAPISU
    data = ET.SubElement(dj, q(NS_OBJTYP, "Data"))

    blok = ET.SubElement(data, q(NS_OBJTYP, obj_key))
    ET.SubElement(blok, q(ns, "ObjektovyTypNazev"),
                  {"code_base": obj["code_base"], "code_suffix": obj["code_suffix"]}).text = obj["nazev"]
    ET.SubElement(blok, q(ns, "KategorieObjektu")).text = obj["kategorie"]
    ET.SubElement(blok, q(ns, "SkupinaObjektu")).text = obj["skupina"]
    ET.SubElement(blok, q(ns, "ObsahovaCast")).text = obj["cast"]
    zaznamy = ET.SubElement(blok, q(ns, "ZaznamyObjektu"))

    code = GEOM_CODE[obj["geom"]]
    for n, (values, geom) in enumerate(records, start=1):
        miss = missing_required(obj_key, values)
        if miss:
            raise ValueError("Záznam {}: chybí povinné atributy {}".format(n, ", ".join(miss)))
        zaz = ET.SubElement(zaznamy, q(ns, "ZaznamObjektuIns"))
        ao = ET.SubElement(zaz, q(ns, "AtributyObjektu"))
        for gname, gtype, greq in obj["groups"]:
            items = [(a, values.get(a)) for a, _ in GROUPS[gtype]]
            if not greq and all(v is None for _, v in items):
                continue
            g = ET.SubElement(ao, q(ns, gname))
            for a, v in items:
                if v is not None:
                    _set_value(g, a, v)
        for a, _ in obj["attrs"]:
            v = values.get(a)
            if v is not None:
                _set_value(ao, a, v)
        go = ET.SubElement(zaz, q(ns, "GeometrieObjektu"))
        _write_geometry(go, obj, geom, "ID{:010d}_{}".format(n, code))

    _indent(root)
    return ET.ElementTree(root)


def write_file(filename, obj_key, records, now=None):
    tree = build_document(obj_key, records, now)
    tree.write(filename, encoding="utf-8", xml_declaration=True)
    return len(records)
