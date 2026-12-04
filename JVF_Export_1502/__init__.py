# -*- coding: utf-8 -*-


def classFactory(iface):
    from .jvf_export_1502 import JVFExport1502
    return JVFExport1502(iface)
