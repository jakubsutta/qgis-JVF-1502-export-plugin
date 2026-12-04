# -*- coding: utf-8 -*-
"""
Dialogy pluginu JVF Export 1.5.0.2:
  - ObjectTypeDialog  - vyber typu objektu (filtrovatelny seznam)
  - AttributesDialog  - formular atributu generovany z modelu 1.5.0.2

Kompatibilni s QGIS 3.2 (PyQt5, Python 3.6).
"""

from qgis.PyQt.QtCore import Qt, QSettings, QRegExp
from qgis.PyQt.QtGui import QRegExpValidator
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QLabel,
    QLineEdit, QComboBox, QListWidget, QListWidgetItem, QDialogButtonBox,
    QMessageBox, QScrollArea, QWidget
)

from .dtm_model_1502 import OBJECTS, ATTRS, GROUPS, JVF_VERSION
from . import jvf_writer_1502 as W

SETTINGS_PREFIX = "JVFExport1502/"
EMPTY_OPT = "__EMPTY__"   # polozka "(nevyplnovat)" / "— vyberte —"

GROUP_TITLES = {
    "SpolecneAtributyVsechObjektu": "Společné atributy všech objektů",
    "SpolecneAtributyObjektuTI": "Společné atributy objektu TI",
    "SpolecneAtributyObjektuDI": "Společné atributy objektu DI",
    "SpolecneAtributyObjektuPasemTI": "Společné atributy ochranného pásma TI",
    "SpolecneAtributyObjektuPasemDI": "Společné atributy ochranného pásma DI",
}

GEOM_LABEL = {"bod": "bod", "linie": "linie", "plocha": "plocha"}


def settings():
    return QSettings()


def object_label(key):
    o = OBJECTS[key]
    return "{}  ({}, {} {}D)".format(o["nazev"], o["cast"], GEOM_LABEL[o["geom"]], o["gdim"])


# ---------------------------------------------------------------------------
# Vyber typu objektu
# ---------------------------------------------------------------------------

class ObjectTypeDialog(QDialog):

    def __init__(self, parent=None, layer_geom=None):
        super(ObjectTypeDialog, self).__init__(parent)
        self.setWindowTitle("JVF Export {} – typ objektu".format(JVF_VERSION))
        self.resize(560, 520)
        self._key = None

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Vyberte typ objektu, do kterého se data vyexportují:"))

        row = QHBoxLayout()
        self.c_cast = QComboBox()
        for t, d in (("Vše (TI i DI)", ""), ("TI – technická infrastruktura", "TI"), ("DI – dopravní infrastruktura", "DI")):
            self.c_cast.addItem(t, d)
        self.c_druh = QComboBox()
        for t, d in (("Objekty i pásma", ""), ("Jen objekty", "obj"), ("Jen ochranná pásma", "pasmo")):
            self.c_druh.addItem(t, d)
        self.c_geom = QComboBox()
        for t, d in (("Všechny geometrie", ""), ("Bod", "bod"), ("Linie", "linie"), ("Plocha", "plocha")):
            self.c_geom.addItem(t, d)
        if layer_geom:
            i = self.c_geom.findData(layer_geom)
            if i >= 0:
                self.c_geom.setCurrentIndex(i)
        for c in (self.c_cast, self.c_druh, self.c_geom):
            row.addWidget(c)
            c.currentIndexChanged.connect(self._fill)
        lay.addLayout(row)

        self.e_find = QLineEdit()
        self.e_find.setPlaceholderText("Hledat podle názvu…")
        self.e_find.textChanged.connect(self._fill)
        lay.addWidget(self.e_find)

        self.lst = QListWidget()
        self.lst.itemDoubleClicked.connect(lambda _i: self._accept())
        self.lst.currentItemChanged.connect(self._info)
        lay.addWidget(self.lst, 1)

        self.l_info = QLabel("")
        self.l_info.setWordWrap(True)
        self.l_info.setStyleSheet("color:#666;")
        lay.addWidget(self.l_info)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self._fill()
        last = settings().value(SETTINGS_PREFIX + "posledni_objekt", "")
        for i in range(self.lst.count()):
            if self.lst.item(i).data(Qt.UserRole) == last:
                self.lst.setCurrentRow(i)
                break
        else:
            if self.lst.count():
                self.lst.setCurrentRow(0)

    def _fill(self):
        cur = self.lst.currentItem().data(Qt.UserRole) if self.lst.currentItem() else None
        cast, druh, geom = self.c_cast.currentData(), self.c_druh.currentData(), self.c_geom.currentData()
        txt = self.e_find.text().strip().lower()
        self.lst.clear()
        keys = sorted(OBJECTS, key=lambda k: (OBJECTS[k]["nazev"], OBJECTS[k]["geom"]))
        for k in keys:
            o = OBJECTS[k]
            if cast and o["cast"] != cast:
                continue
            if druh == "obj" and o["pasmo"] or druh == "pasmo" and not o["pasmo"]:
                continue
            if geom and o["geom"] != geom:
                continue
            if txt and txt not in o["nazev"].lower():
                continue
            it = QListWidgetItem(object_label(k))
            it.setData(Qt.UserRole, k)
            self.lst.addItem(it)
            if k == cur:
                self.lst.setCurrentItem(it)
        if not self.lst.currentItem() and self.lst.count():
            self.lst.setCurrentRow(0)
        self._info()

    def _info(self, *_a):
        it = self.lst.currentItem()
        if not it:
            self.l_info.setText("Filtru neodpovídá žádný typ objektu.")
            return
        o = OBJECTS[it.data(Qt.UserRole)]
        self.l_info.setText("{} · {} · kód {}/{} · element {}".format(
            o["kategorie"], o["skupina"], o["code_base"], o["code_suffix"], it.data(Qt.UserRole)))

    def _accept(self):
        it = self.lst.currentItem()
        if not it:
            QMessageBox.warning(self, "JVF Export", "Vyberte typ objektu.")
            return
        self._key = it.data(Qt.UserRole)
        settings().setValue(SETTINGS_PREFIX + "posledni_objekt", self._key)
        self.accept()

    def selected_key(self):
        return self._key


# ---------------------------------------------------------------------------
# Formular atributu
# ---------------------------------------------------------------------------

class AttributesDialog(QDialog):
    """Formular vsech atributu zaznamu ZaznamObjektuIns pro zvoleny typ.

    Pokud ma vrstva pole se stejnym nazvem jako atribut (bez ohledu na velikost
    pismen), bere se hodnota z pole; formular slouzi jako vychozi hodnota pro
    prvky, kde je pole prazdne."""

    def __init__(self, obj_key, field_names=(), parent=None):
        super(AttributesDialog, self).__init__(parent)
        self.obj_key = obj_key
        self.obj = OBJECTS[obj_key]
        self.setWindowTitle("JVF Export {} – {}".format(JVF_VERSION, self.obj["nazev"]))
        self.resize(560, 680)
        low = {f.lower(): f for f in field_names}
        self.items = W.record_attrs(obj_key)                      # (attr, req, group)
        self.field_map = {a: low[a.lower()] for a, _r, _g in self.items if a.lower() in low}
        self.widgets = {}

        outer = QVBoxLayout(self)
        head = QLabel("<b>{}</b> · {} · {} {}D<br><span style='color:#666'>Povinné atributy jsou označené *. "
                      "Hodnoty se pamatují pro příští export.</span>".format(
                          self.obj["nazev"], self.obj["cast"], GEOM_LABEL[self.obj["geom"]], self.obj["gdim"]))
        head.setWordWrap(True)
        outer.addWidget(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        box = QWidget()
        vl = QVBoxLayout(box)

        sections = []
        for gname, _gt, _greq in self.obj["groups"]:
            sections.append((GROUP_TITLES.get(gname, gname), gname))
        sections.append(("Atributy objektu: {}".format(self.obj["nazev"]), None))
        for title, gname in sections:
            rows = [(a, r) for a, r, g in self.items if g == gname]
            if not rows:
                continue
            gb = QGroupBox(title)
            fl = QFormLayout(gb)
            fl.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
            for a, req in rows:
                self._add_row(fl, a, req)
            vl.addWidget(gb)
        vl.addStretch(1)
        scroll.setWidget(box)
        outer.addWidget(scroll, 1)

        if self.field_map:
            note = QLabel("Z polí vrstvy se převezme: " + ", ".join(
                "{} ← {}".format(a, f) for a, f in sorted(self.field_map.items())))
            note.setWordWrap(True)
            note.setStyleSheet("color:#2e7d32;")
            outer.addWidget(note)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Exportovat")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)

    # -- widgety -----------------------------------------------------------

    def _add_row(self, fl, a, req):
        d = ATTRS[a]
        nil = bool(d.get("nil"))
        stored = settings().value(SETTINGS_PREFIX + "hodnoty/" + a, None)
        if d.get("enum") or d["b"] == "bool":
            w = QComboBox()
            if not req:
                w.addItem("(nevyplňovat)", EMPTY_OPT)
            else:
                w.addItem("— vyberte —", EMPTY_OPT)
                if nil:
                    w.addItem("(nevyplněno – xsi:nil)", W.NIL)
            opts = d.get("enum") or [("true", "ano"), ("false", "ne")]
            for v, lbl in opts:
                w.addItem("{} – {}".format(v, lbl) if lbl else v, v)
            if stored is not None:
                i = w.findData(stored)
                if i >= 0:
                    w.setCurrentIndex(i)
        else:
            w = QLineEdit()
            if d["b"] == "int":
                w.setValidator(QRegExpValidator(QRegExp(r"[+-]?\d*"), w))
            elif d["b"] == "dec":
                w.setValidator(QRegExpValidator(QRegExp(r"[+-]?\d*([.,]\d*)?"), w))
            elif d["b"] == "date":
                w.setPlaceholderText("RRRR-MM-DD")
            if d.get("maxlen"):
                w.setMaxLength(int(d["maxlen"]))
            if req and nil:
                w.setPlaceholderText("prázdné = nevyplněno (xsi:nil)")
            if stored is not None and stored != W.NIL:
                w.setText(str(stored))
        tip = "{}\nTyp: {}{}{}".format(a, d["b"], " · povinný" if req else " · nepovinný",
                                       " · lze nevyplnit (xsi:nil)" if nil else "")
        w.setToolTip(tip)
        label = d.get("label") or a
        if req:
            label += " *"
        if a in self.field_map:
            label += "  [pole: {}]".format(self.field_map[a])
        lab = QLabel(label)
        lab.setToolTip(tip)
        lab.setWordWrap(True)
        fl.addRow(lab, w)
        self.widgets[a] = w

    def _raw(self, a):
        w = self.widgets[a]
        if isinstance(w, QComboBox):
            v = w.currentData()
            return None if v == EMPTY_OPT else v
        t = w.text().strip()
        if not t:
            d = ATTRS[a]
            req = [r for x, r, _g in self.items if x == a][0]
            if req and d.get("nil"):
                return W.NIL
            return None
        return t

    def values(self):
        """{atribut: normalizovana hodnota | NIL | None} z formulare."""
        return {a: W.normalize(a, self._raw(a)) for a, _r, _g in self.items}

    def _accept(self):
        vals = self.values()
        errs = []
        for a, req, _g in self.items:
            label = ATTRS[a].get("label") or a
            v = vals.get(a)
            if v is None:
                if req and a not in self.field_map:
                    errs.append("{} – povinné, vyplňte".format(label))
                continue
            e = W.check(a, v)
            if e:
                errs.append("{} – {}".format(label, e))
        if errs:
            QMessageBox.warning(self, "JVF Export", "Opravte prosím:\n\n" + "\n".join(errs[:25]))
            return
        st = settings()
        for a, _r, _g in self.items:
            raw = self._raw(a)
            st.setValue(SETTINGS_PREFIX + "hodnoty/" + a, raw)
        self.accept()
