# -*- coding: utf-8 -*-
"""
JVF Export 1.5.0.2 - export vrstvy QGIS do formatu JVF DTM 1.5.0.2.

Zapisuje zmenove vety (TypZapisu "změnové věty") se zaznamy ZaznamObjektuIns,
tj. vkladani novych objektu. Kompatibilni s QGIS 3.2 (Python 3.6).
"""

import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QFileDialog, QMessageBox
from qgis.core import QgsWkbTypes, QgsMapLayer

from .dtm_model_1502 import OBJECTS, ATTRS, JVF_VERSION
from .jvf_dialog_1502 import ObjectTypeDialog, AttributesDialog, settings, SETTINGS_PREFIX
from . import jvf_writer_1502 as W

TITLE = "JVF Export {}".format(JVF_VERSION)
QGIS_GEOM = {0: "bod", 1: "linie", 2: "plocha"}   # QgsWkbTypes.Point/Line/PolygonGeometry


# ---------------------------------------------------------------------------
# Geometrie QGIS -> souradnice
# ---------------------------------------------------------------------------

def _z(v, has_z):
    if not has_z:
        return 0.0
    z = v.z()
    return z if z == z else 0.0          # NaN -> 0


def extract_parts(geom, kind, has_z):
    """Prevede QgsGeometry na seznam casti ve tvaru pro jvf_writer_1502.
    Vicedilna geometrie -> kazda cast samostatne. Pouziva jen API dostupne v QGIS 3.2."""
    if geom is None or geom.isEmpty():
        return []
    parts = geom.asGeometryCollection() if geom.isMultipart() else [geom]
    out = []
    for p in parts:
        if p is None or p.isEmpty():
            continue
        verts = list(p.vertices())
        if not verts:
            continue
        pt = lambda v: (v.x(), v.y(), _z(v, has_z))
        if kind == "bod":
            out.append([pt(verts[0])])
        elif kind == "linie":
            out.append([pt(v) for v in verts])
        else:
            rings2d = p.asPolygon()
            if sum(len(r) for r in rings2d) == len(verts):
                rings, k = [], 0
                for r in rings2d:
                    rings.append([pt(v) for v in verts[k:k + len(r)]])
                    k += len(r)
            else:                         # nemelo by nastat; bez vysek
                rings = [[(v.x(), v.y(), 0.0) for v in r] for r in rings2d]
            out.append(rings)
    return out


# ---------------------------------------------------------------------------
# Plugin
# ---------------------------------------------------------------------------

class JVFExport1502(object):

    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.action = None

    def initGui(self):
        self.action = QAction(QIcon(os.path.join(self.plugin_dir, "icon.png")),
                              "Export do JVF {}".format(JVF_VERSION), self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&JVF DTM", self.action)

    def unload(self):
        self.iface.removePluginMenu("&JVF DTM", self.action)
        self.iface.removeToolBarIcon(self.action)

    # ---------------------------------------------------------------------

    def _ask(self, text):
        return QMessageBox.question(self.iface.mainWindow(), TITLE, text,
                                    QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes

    def run(self):
        win = self.iface.mainWindow()
        layer = self.iface.activeLayer()
        if layer is None or layer.type() != QgsMapLayer.VectorLayer:
            QMessageBox.warning(win, TITLE, "Vyberte v panelu vrstev vektorovou vrstvu.")
            return

        # --- prvky k exportu
        if layer.selectedFeatureCount() > 0:
            features = list(layer.selectedFeatures())
        else:
            features = list(layer.getFeatures())
            if not features:
                QMessageBox.warning(win, TITLE, "Vrstva neobsahuje žádné prvky.")
                return
            if not self._ask("Nejsou vybrány žádné prvky. Exportovat všech {} prvků vrstvy?".format(len(features))):
                return

        # --- typ objektu
        layer_geom = QGIS_GEOM.get(layer.geometryType())
        dlg = ObjectTypeDialog(win, layer_geom)
        if dlg.exec_() != ObjectTypeDialog.Accepted:
            return
        key = dlg.selected_key()
        obj = OBJECTS[key]

        if layer_geom and layer_geom != obj["geom"]:
            if not self._ask("Vrstva má geometrii „{}“, ale objekt „{}“ vyžaduje „{}“.\nPřesto pokračovat?".format(
                    layer_geom, obj["nazev"], obj["geom"])):
                return
        crs = layer.crs().authid() if layer.crs().isValid() else ""
        if crs != "EPSG:5514":
            if not self._ask("Vrstva je v souřadnicovém systému „{}“, JVF DTM vyžaduje S-JTSK (EPSG:5514).\n"
                             "Souřadnice se zapíšou bez transformace. Pokračovat?".format(crs or "neznámý")):
                return
        has_z = QgsWkbTypes.hasZ(layer.wkbType())
        if obj["gdim"] == 3 and not has_z:
            if not self._ask("Objekt „{}“ se zapisuje ve 3D, ale vrstva nemá výšky (Z).\n"
                             "Výšky se zapíšou jako 0.00. Pokračovat?".format(obj["nazev"])):
                return

        # --- atributy
        field_names = [f.name() for f in layer.fields()]
        adlg = AttributesDialog(key, field_names, win)
        if adlg.exec_() != AttributesDialog.Accepted:
            return
        form = adlg.values()
        fmap = adlg.field_map

        # --- zaznamy
        records, errors, skipped = [], [], []
        for f in features:
            vals = dict(form)
            for a, fld in fmap.items():
                v = W.normalize(a, f[fld])
                if v is not None:
                    e = W.check(a, v)
                    if e:
                        errors.append("prvek {}: {} – {}".format(f.id(), a, e))
                        continue
                    vals[a] = v
            miss = W.missing_required(key, vals)
            if miss:
                errors.append("prvek {}: chybí povinné {}".format(f.id(), ", ".join(miss)))
                continue
            parts = extract_parts(f.geometry(), obj["geom"], has_z)
            if not parts:
                skipped.append("prvek {}: prázdná geometrie".format(f.id()))
            for i, g in enumerate(parts, start=1):
                e = W.check_geometry(obj["geom"], g)
                if e:
                    skipped.append("prvek {} (část {}): {}".format(f.id(), i, e))
                    continue
                records.append((vals, g))

        if errors:
            QMessageBox.warning(win, TITLE, "Export se nespustil – hodnoty v polích vrstvy neodpovídají JVF {}:\n\n{}{}".format(
                JVF_VERSION, "\n".join(errors[:20]), "\n…a další ({})".format(len(errors) - 20) if len(errors) > 20 else ""))
            return
        if not records:
            QMessageBox.warning(win, TITLE, "Nevznikl žádný záznam k zápisu.\n\n" + "\n".join(skipped[:20]))
            return

        # --- soubor
        last_dir = settings().value(SETTINGS_PREFIX + "slozka", "")
        fn, _flt = QFileDialog.getSaveFileName(win, "Uložit JVF DTM {}".format(JVF_VERSION),
                                               os.path.join(last_dir or "", key + ".jvf.xml"), "JVF DTM (*.jvf.xml *.xml)")
        if not fn:
            return
        if not fn.lower().endswith(".xml"):
            fn += ".jvf.xml"
        settings().setValue(SETTINGS_PREFIX + "slozka", os.path.dirname(fn))

        try:
            n = W.write_file(fn, key, records)
        except Exception as ex:                       # zapis/IO
            QMessageBox.critical(win, TITLE, "Zápis se nezdařil:\n{}".format(ex))
            return

        msg = "Uloženo {} záznamů ({} prvků) typu „{}“ do:\n{}".format(n, len(features), obj["nazev"], fn)
        if n > len(features):
            msg += "\n\nVícedílné prvky byly rozděleny na samostatné záznamy."
        if skipped:
            msg += "\n\nPřeskočeno ({}):\n{}".format(len(skipped), "\n".join(skipped[:15]))
        QMessageBox.information(win, TITLE, msg)
