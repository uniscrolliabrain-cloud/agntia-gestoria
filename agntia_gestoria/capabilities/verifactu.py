"""VeriFactu (RD 1007/2023, Orden HAC/1177/2024): funciones deterministas.

Calcula huellas SHA-256 encadenadas, registros de alta y anulacion, URL y
etiquetas del QR tributario, XML borrador y validacion de cadenas. No firma
XAdES, no envia a la AEAT, no emite facturas ni sustituye a un SIF homologado.
Los ejemplos de prueba son los publicados por la AEAT (especificaciones
tecnicas de huella y QR).
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

D = Decimal
VERIFACTU_VERSION = "1.0"
QR_BASE_PRODUCCION = "https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR"
QR_BASE_PRUEBAS = "https://prewww2.aeat.es/wlpl/TIKE-CONT/ValidarQR"
TIPOS_ALTA = ("F1", "F2", "F3", "F4", "F5", "R1", "R2", "R3", "R4", "R5")
TIPOS_RECTIFICATIVA = ("I", "S")
NIF_RE = re.compile(r"^[A-Z0-9]{9}$")
FECHA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FECHA_DMY_RE = re.compile(r"^\d{2}-\d{2}-\d{4}$")
TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

AVISO = (
    "Preparacion tecnica local: no firma XAdES, no presenta en la AEAT y no acredita "
    "cumplimiento de un SIF. La huella y el QR siguen las especificaciones AEAT; "
    "la validacion oficial corresponde a la AEAT y al software homologado."
)


def _texto(valor, campo, maximo=200, minimo=1):
    if not isinstance(valor, str):
        raise ValueError(f"{campo}: texto obligatorio")
    limpio = valor.strip()
    if len(limpio) < minimo or len(limpio) > maximo:
        raise ValueError(f"{campo}: longitud fuera de rango ({minimo}-{maximo})")
    if CONTROL_RE.search(limpio):
        raise ValueError(f"{campo}: contiene caracteres de control")
    return limpio


def _nif(valor, campo):
    limpio = _texto(valor, campo, 20)
    if not NIF_RE.fullmatch(limpio.upper()):
        raise ValueError(f"{campo}: NIF/NIF-IVA invalido (9 letras o digitos, sin espacios)")
    return limpio.upper()


def _serie(valor, campo="num_serie"):
    return _texto(valor, campo, 60)


def _fecha(valor, campo="fecha"):
    if not isinstance(valor, str):
        raise ValueError(f"{campo}: fecha obligatoria (dd-mm-aaaa o aaaa-mm-dd)")
    limpio = valor.strip()
    if FECHA_DMY_RE.fullmatch(limpio):
        dd, mm, aaaa = limpio.split("-")
        return f"{dd}-{mm}-{aaaa}"
    if FECHA_ISO_RE.fullmatch(limpio):
        aaaa, mm, dd = limpio.split("-")
        return f"{dd}-{mm}-{aaaa}"
    raise ValueError(f"{campo}: formato de fecha invalido (dd-mm-aaaa o aaaa-mm-dd)")


def _importe(valor, campo, permitir_negativo=False, obligatorio=True):
    if valor is None and not obligatorio:
        return None
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f"{campo}: importe decimal obligatorio")
    try:
        numero = D(str(valor))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{campo}: importe decimal invalido") from None
    if not numero.is_finite():
        raise ValueError(f"{campo}: importe no finito")
    if not permitir_negativo and numero < 0:
        raise ValueError(f"{campo}: no admite importes negativos")
    if abs(numero) >= D("1000000000000"):
        raise ValueError(f"{campo}: importe fuera de rango")
    return numero.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def _timestamp(valor, campo="fecha_hora"):
    limpio = _texto(valor, campo, 40)
    if not TIMESTAMP_RE.fullmatch(limpio):
        raise ValueError(f"{campo}: usa ISO 8601 con huso, por ejemplo 2024-01-01T19:20:30+01:00")
    if limpio.endswith("Z"):
        limpio = limpio[:-1] + "+00:00"
    # Sin fracciones de segundo: el ejemplo AEAT y el XSD usan segundos.
    return re.sub(r"\.\d{1,6}(?=[+-])", "", limpio)


def _formato_importe(numero):
    return format(numero.quantize(D("0.01"), rounding=ROUND_HALF_UP), "f")


def huella_alta(nif_emisor, num_serie, fecha, tipo_factura, cuota_total, importe_total,
                huella_anterior, fecha_hora):
    """Huella SHA-256 de un RegistroAlta segun la especificacion AEAT."""
    nif = _nif(nif_emisor, "nif_emisor")
    serie = _serie(num_serie)
    fecha_txt = _fecha(fecha, "fecha_expedicion")
    tipo = _texto(tipo_factura, "tipo_factura", 2).upper()
    if tipo not in TIPOS_ALTA:
        raise ValueError("tipo_factura: valores admitidos F1, F2, F3, F4, F5, R1, R2, R3, R4 o R5")
    cuota = _importe(cuota_total, "cuota_total", permitir_negativo=True)
    total = _importe(importe_total, "importe_total", permitir_negativo=True)
    anterior = "" if huella_anterior in (None, "") else _texto(huella_anterior, "huella_anterior", 64).upper()
    if anterior and not re.fullmatch(r"[0-9A-F]{64}", anterior):
        raise ValueError("huella_anterior: debe ser SHA-256 hexadecimal de 64 caracteres")
    sello = _timestamp(fecha_hora, "fecha_hora_huso")
    cadena = "&".join([
        f"IDEmisorFactura={nif}",
        f"NumSerieFactura={serie}",
        f"FechaExpedicionFactura={fecha_txt}",
        f"TipoFactura={tipo}",
        f"CuotaTotal={_formato_importe(cuota)}",
        f"ImporteTotal={_formato_importe(total)}",
        f"Huella={anterior}",
        f"FechaHoraHusoGenRegistro={sello}",
    ])
    return hashlib.sha256(cadena.encode("utf-8")).hexdigest().upper()


def huella_anulacion(nif_emisor, num_serie, fecha, huella_anterior, fecha_hora):
    """Huella SHA-256 de un RegistroAnulacion segun la especificacion AEAT."""
    nif = _nif(nif_emisor, "nif_emisor")
    serie = _serie(num_serie)
    fecha_txt = _fecha(fecha, "fecha_expedicion")
    anterior = "" if huella_anterior in (None, "") else _texto(huella_anterior, "huella_anterior", 64).upper()
    if anterior and not re.fullmatch(r"[0-9A-F]{64}", anterior):
        raise ValueError("huella_anterior: debe ser SHA-256 hexadecimal de 64 caracteres")
    sello = _timestamp(fecha_hora, "fecha_hora_huso")
    cadena = "&".join([
        f"IDEmisorFacturaAnulada={nif}",
        f"NumSerieFacturaAnulada={serie}",
        f"FechaExpedicionFacturaAnulada={fecha_txt}",
        f"Huella={anterior}",
        f"FechaHoraHusoGenRegistro={sello}",
    ])
    return hashlib.sha256(cadena.encode("utf-8")).hexdigest().upper()


def registro_alta(data):
    """Construye un RegistroAlta completo con huella encadenada."""
    datos = data or {}
    nif = _nif(datos.get("nif_emisor"), "nif_emisor")
    nombre = _texto(datos.get("nombre_emisor", ""), "nombre_emisor", 120, minimo=0) if datos.get("nombre_emisor") else ""
    serie = _serie(datos.get("num_serie"))
    fecha = _fecha(datos.get("fecha_expedicion", datos.get("fecha")), "fecha_expedicion")
    tipo = _texto(datos.get("tipo_factura", "F1"), "tipo_factura", 2).upper()
    if tipo not in TIPOS_ALTA:
        raise ValueError("tipo_factura: valores admitidos F1, F2, F3, F4, F5, R1, R2, R3, R4 o R5")
    cuota = _importe(datos.get("cuota_total"), "cuota_total", permitir_negativo=True)
    total = _importe(datos.get("importe_total"), "importe_total", permitir_negativo=True)
    anterior = "" if datos.get("huella_anterior") in (None, "") else _texto(datos.get("huella_anterior"), "huella_anterior", 64).upper()
    sello = _timestamp(datos.get("fecha_hora_huso", datos.get("fecha_hora")), "fecha_hora_huso")
    rectificativa = None
    if tipo.startswith("R"):
        tipo_rect = _texto(datos.get("tipo_rectificativa", ""), "tipo_rectificativa", 1).upper()
        if tipo_rect not in TIPOS_RECTIFICATIVA:
            raise ValueError("tipo_rectificativa: obligatoria I (incremental) o S (sustitutiva) en facturas R")
        rectificadas = datos.get("facturas_rectificadas")
        if not isinstance(rectificadas, list) or not rectificadas or len(rectificadas) > 100:
            raise ValueError("facturas_rectificadas: lista obligatoria con al menos una factura rectificada")
        rectificativa = {
            "tipo_rectificativa": tipo_rect,
            "facturas_rectificadas": [
                {
                    "id_emisor_factura": _nif(item.get("nif_emisor"), "facturas_rectificadas.nif_emisor"),
                    "num_serie_factura": _serie(item.get("num_serie"), "facturas_rectificadas.num_serie"),
                    "fecha_expedicion_factura": _fecha(item.get("fecha_expedicion", item.get("fecha")), "facturas_rectificadas.fecha_expedicion"),
                }
                for item in rectificadas
            ],
        }
    huella = huella_alta(nif, serie, fecha, tipo, cuota, total, anterior, sello)
    registro = {
        "IDVersion": VERIFACTU_VERSION,
        "IDFactura": {
            "IDEmisorFactura": nif,
            "NumSerieFactura": serie,
            "FechaExpedicionFactura": fecha,
        },
        **({"NombreRazonEmisor": nombre} if nombre else {}),
        "TipoFactura": tipo,
        **({"TipoRectificativa": rectificativa["tipo_rectificativa"],
            "FacturasRectificadas": rectificativa["facturas_rectificadas"]} if rectificativa else {}),
        "CuotaTotal": _formato_importe(cuota),
        "ImporteTotal": _formato_importe(total),
        "Encadenamiento": (
            {"PrimerRegistro": "S"} if not anterior else
            {"RegistroAnterior": {"Huella": anterior}}
        ),
        "SistemaInformatico": {
            "NombreRazon": "Agntia Gestoria",
            "NIF": nif,
            "IdSistemaInformatico": "AGNTIA-GESTORIA",
            "Version": "0.1.0",
        },
        "FechaHoraHusoGenRegistro": sello,
        "TipoHuella": "01",
        "Huella": huella,
    }
    return {
        "tipo": "alta",
        "registro": registro,
        "huella": huella,
        "huella_anterior": anterior,
        "cadena_huella": _cadena_alta(nif, serie, fecha, tipo, cuota, total, anterior, sello),
        "es_primer_registro": not anterior,
    }


def registro_anulacion(data):
    """Construye un RegistroAnulacion completo con huella encadenada."""
    datos = data or {}
    nif = _nif(datos.get("nif_emisor"), "nif_emisor")
    serie = _serie(datos.get("num_serie"))
    fecha = _fecha(datos.get("fecha_expedicion", datos.get("fecha")), "fecha_expedicion")
    anterior = "" if datos.get("huella_anterior") in (None, "") else _texto(datos.get("huella_anterior"), "huella_anterior", 64).upper()
    sello = _timestamp(datos.get("fecha_hora_huso", datos.get("fecha_hora")), "fecha_hora_huso")
    huella = huella_anulacion(nif, serie, fecha, anterior, sello)
    registro = {
        "IDVersion": VERIFACTU_VERSION,
        "IDFactura": {
            "IDEmisorFacturaAnulada": nif,
            "NumSerieFacturaAnulada": serie,
            "FechaExpedicionFacturaAnulada": fecha,
        },
        **({"NombreRazonEmisor": _texto(datos["nombre_emisor"], "nombre_emisor", 120)} if datos.get("nombre_emisor") else {}),
        "Encadenamiento": (
            {"PrimerRegistro": "S"} if not anterior else
            {"RegistroAnterior": {"Huella": anterior}}
        ),
        "SistemaInformatico": {
            "NombreRazon": "Agntia Gestoria",
            "NIF": nif,
            "IdSistemaInformatico": "AGNTIA-GESTORIA",
            "Version": "0.1.0",
        },
        "FechaHoraHusoGenRegistro": sello,
        "TipoHuella": "01",
        "Huella": huella,
    }
    return {
        "tipo": "anulacion",
        "registro": registro,
        "huella": huella,
        "huella_anterior": anterior,
        "cadena_huella": _cadena_anulacion(nif, serie, fecha, anterior, sello),
        "es_primer_registro": not anterior,
    }


def _cadena_alta(nif, serie, fecha, tipo, cuota, total, anterior, sello):
    return "&".join([
        f"IDEmisorFactura={nif}", f"NumSerieFactura={serie}", f"FechaExpedicionFactura={fecha}",
        f"TipoFactura={tipo}", f"CuotaTotal={_formato_importe(cuota)}",
        f"ImporteTotal={_formato_importe(total)}", f"Huella={anterior}", f"FechaHoraHusoGenRegistro={sello}",
    ])


def _cadena_anulacion(nif, serie, fecha, anterior, sello):
    return "&".join([
        f"IDEmisorFacturaAnulada={nif}", f"NumSerieFacturaAnulada={serie}",
        f"FechaExpedicionFacturaAnulada={fecha}", f"Huella={anterior}", f"FechaHoraHusoGenRegistro={sello}",
    ])


def qr_url(data):
    """URL del servicio de cotejo para el QR tributario (nivel M, 30-40 mm)."""
    datos = data or {}
    nif = _nif(datos.get("nif_emisor", datos.get("nif")), "nif")
    serie = _serie(datos.get("num_serie"), "num_serie")
    fecha = _fecha(datos.get("fecha_expedicion", datos.get("fecha")), "fecha")
    total = _importe(datos.get("importe_total", datos.get("importe")), "importe_total")
    entorno = str(datos.get("entorno", "pruebas")).lower()
    if entorno not in ("pruebas", "produccion"):
        raise ValueError("entorno: usa 'pruebas' o 'produccion'")
    base = QR_BASE_PRODUCCION if entorno == "produccion" else QR_BASE_PRUEBAS
    parametros = urlencode({"nif": nif, "numserie": serie, "fecha": fecha, "importe": _formato_importe(total)})
    url = f"{base}?{parametros}"
    return {
        "url": url,
        "entorno": entorno,
        "parametros": {"nif": nif, "numserie": serie, "fecha": fecha, "importe": _formato_importe(total)},
        "etiqueta": "QR tributario:",
        "leyenda": "VERI*FACTU",
        "qr": {"nivel_correccion": "M", "tamano_min_mm": 30, "tamano_max_mm": 40},
        "contenido_para_qr": url,
    }


def qr_contenido(data):
    """Etiquetas y contenido que debe llevar una factura con QR tributario."""
    qr = qr_url(data)
    return {
        "etiqueta": "QR tributario:",
        "leyenda": "VERI*FACTU",
        "url": qr["url"],
        "qr": qr["qr"],
        "nota": "Etiqueta literal 'QR tributario:' junto al codigo y leyenda 'VERI*FACTU'; "
                "el codigo se genera con el contenido_para_qr.",
        "contenido_para_qr": qr["contenido_para_qr"],
    }


def _campos_registro(registro):
    r = registro if "registro" not in registro else registro["registro"]
    if not isinstance(r, dict):
        raise ValueError("registro: objeto obligatorio")
    return r


def xml_registro(data, tipo="alta"):
    """XML borrador (sin firma XAdES) del RegistroAlta o RegistroAnulacion."""
    datos = data or {}
    tipo_norm = str(tipo or datos.get("tipo", "alta")).lower()
    if tipo_norm not in ("alta", "anulacion"):
        raise ValueError("tipo: usa 'alta' o 'anulacion'")
    construido = registro_anulacion(datos) if tipo_norm == "anulacion" else registro_alta(datos)
    registro = construido["registro"]
    ns = "https://www2.agenciatributaria.gob.es/static_files/common/internet/dep/aplicaciones/es/aeat/tike/cont/ws/RegistroFacturacion.xsd"
    root = ET.Element("RegistroFacturacion", {"xmlns": ns, "xmlns:sum": "https://www2.agenciatributaria.gob.es/static_files/common/internet/dep/aplicaciones/es/aeat/tike/cont/ws/SuministroLR.xsd"})
    etiqueta = "RegistroAnulacion" if tipo_norm == "anulacion" else "RegistroAlta"
    cuerpo = ET.SubElement(root, etiqueta)
    ET.SubElement(cuerpo, "IDVersion").text = registro["IDVersion"]
    idf = ET.SubElement(cuerpo, "IDFactura")
    for clave, valor in registro["IDFactura"].items():
        ET.SubElement(idf, clave).text = valor
    if registro.get("NombreRazonEmisor"):
        ET.SubElement(cuerpo, "NombreRazonEmisor").text = registro["NombreRazonEmisor"]
    for clave in ("TipoFactura", "TipoRectificativa", "CuotaTotal", "ImporteTotal"):
        if clave in registro:
            ET.SubElement(cuerpo, clave).text = str(registro[clave])
    if "FacturasRectificadas" in registro:
        bloque = ET.SubElement(cuerpo, "FacturasRectificadas")
        for item in registro["FacturasRectificadas"]:
            nodo = ET.SubElement(bloque, "FacturaRectificada")
            ET.SubElement(nodo, "IDEmisorFactura").text = item["id_emisor_factura"]
            ET.SubElement(nodo, "NumSerieFactura").text = item["num_serie_factura"]
            ET.SubElement(nodo, "FechaExpedicionFactura").text = item["fecha_expedicion_factura"]
    enc = ET.SubElement(cuerpo, "Encadenamiento")
    anterior = registro["Encadenamiento"].get("RegistroAnterior")
    if anterior:
        nodo = ET.SubElement(enc, "RegistroAnterior")
        ET.SubElement(nodo, "Huella").text = anterior["Huella"]
    else:
        ET.SubElement(enc, "PrimerRegistro").text = "S"
    si = ET.SubElement(cuerpo, "SistemaInformatico")
    for clave, valor in registro["SistemaInformatico"].items():
        ET.SubElement(si, clave).text = valor
    ET.SubElement(cuerpo, "FechaHoraHusoGenRegistro").text = registro["FechaHoraHusoGenRegistro"]
    ET.SubElement(cuerpo, "TipoHuella").text = registro["TipoHuella"]
    ET.SubElement(cuerpo, "Huella").text = registro["Huella"]
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    return {
        "tipo": tipo_norm,
        "xml": xml,
        "huella": construido["huella"],
        "firmado": False,
        "xsd_validado": False,
        "aviso": "XML borrador de campos; no incluye firma XAdES ni se ha validado contra el esquema XSD oficial. " + AVISO,
    }


def _recalcular(registro):
    tipo = str(registro.get("tipo", "alta")).lower()
    if tipo == "anulacion":
        return registro_anulacion(registro)
    return registro_alta(registro)


def validar_cadena(data):
    """Recalcula huellas y comprueba encadenamiento, orden y duplicados."""
    datos = data or {}
    registros = datos.get("registros")
    if not isinstance(registros, list) or not registros or len(registros) > 10000:
        raise ValueError("registros: lista obligatoria de 1 a 10000 elementos")
    incidencias = []
    eslabones = []
    anterior_esperada = ""
    vistos = set()
    for indice, item in enumerate(registros):
        if not isinstance(item, dict):
            incidencias.append({"indice": indice, "codigo": "registro_invalido", "detalle": "No es un objeto"})
            continue
        try:
            construido = _recalcular(item)
        except ValueError as exc:
            incidencias.append({"indice": indice, "codigo": "datos_invalidos", "detalle": str(exc)})
            continue
        r = construido["registro"]
        idf = r["IDFactura"]
        clave = (
            idf.get("IDEmisorFactura", idf.get("IDEmisorFacturaAnulada")),
            idf.get("NumSerieFactura", idf.get("NumSerieFacturaAnulada")),
            idf.get("FechaExpedicionFactura", idf.get("FechaExpedicionFacturaAnulada")),
            "anulacion" if construido["tipo"] == "anulacion" else r.get("TipoFactura"),
        )
        if clave in vistos:
            incidencias.append({"indice": indice, "codigo": "duplicado", "detalle": "Registro duplicado en la cadena"})
        vistos.add(clave)
        if "huella" in item and str(item["huella"]).upper() != construido["huella"]:
            incidencias.append({
                "indice": indice, "codigo": "huella_no_coincide",
                "detalle": "La huella declarada no coincide con el recalculo AEAT",
                "esperada": construido["huella"], "declarada": str(item["huella"]).upper(),
            })
        anterior_declarada = item.get("huella_anterior")
        if anterior_declarada not in (None, ""):
            if str(anterior_declarada).upper() != anterior_esperada:
                incidencias.append({
                    "indice": indice, "codigo": "cadena_rota",
                    "detalle": "La huella anterior no coincide con el registro previo de la cadena",
                })
        elif anterior_esperada:
            incidencias.append({
                "indice": indice, "codigo": "cadena_rota",
                "detalle": "Falta la huella anterior en un registro que no es el primero",
            })
        eslabones.append({
            "indice": indice, "tipo": construido["tipo"], "huella": construido["huella"],
            "huella_anterior": anterior_esperada, "fecha_hora_huso": construido["registro"]["FechaHoraHusoGenRegistro"],
        })
        anterior_esperada = construido["huella"]
    return {
        "valida": not incidencias,
        "total": len(registros),
        "incidencias": incidencias,
        "eslabones": eslabones,
        "ultima_huella": anterior_esperada or None,
        "nota": "Validacion local de huellas y encadenamiento; no sustituye la validacion de la AEAT.",
    }


def construir_lote(data):
    """Construye un lote de remision con registros encadenados en orden."""
    datos = data or {}
    registros = datos.get("registros")
    if not isinstance(registros, list) or not registros or len(registros) > 1000:
        raise ValueError("registros: lista obligatoria de 1 a 1000 elementos")
    anterior = datos.get("huella_anterior") or ""
    if anterior:
        anterior = _texto(anterior, "huella_anterior", 64).upper()
        if not re.fullmatch(r"[0-9A-F]{64}", anterior):
            raise ValueError("huella_anterior: debe ser SHA-256 hexadecimal de 64 caracteres")
    lote = []
    resumen = {"altas": 0, "anulaciones": 0, "importe_total_altas": D("0"), "cuota_total_altas": D("0")}
    for item in registros:
        if not isinstance(item, dict):
            raise ValueError("registros: cada elemento debe ser un objeto")
        entrada = {**item, "huella_anterior": anterior or None}
        construido = _recalcular(entrada)
        lote.append(construido["registro"])
        if construido["tipo"] == "anulacion":
            resumen["anulaciones"] += 1
        else:
            resumen["altas"] += 1
            resumen["importe_total_altas"] += D(construido["registro"]["ImporteTotal"])
            resumen["cuota_total_altas"] += D(construido["registro"]["CuotaTotal"])
        anterior = construido["huella"]
    salida_resumen = {
        "registros": len(lote),
        "altas": resumen["altas"],
        "anulaciones": resumen["anulaciones"],
        "importe_total_altas": _formato_importe(resumen["importe_total_altas"]),
        "cuota_total_altas": _formato_importe(resumen["cuota_total_altas"]),
        "primera_huella": lote[0]["Huella"],
        "ultima_huella": lote[-1]["Huella"],
    }
    return {
        "lote": {"RegistroFacturacion": lote},
        "resumen": salida_resumen,
        "firmado": False,
        "enviado": False,
        "aviso": "Lote local sin firma XAdES y sin envio a la AEAT. " + AVISO,
    }


def resumen_lote(data):
    """Resumen verificable de un lote ya construido o de sus registros."""
    datos = data or {}
    if isinstance(datos.get("lote"), dict) and isinstance(datos["lote"].get("RegistroFacturacion"), list):
        registros = datos["lote"]["RegistroFacturacion"]
    else:
        registros = datos.get("registros")
    if not isinstance(registros, list) or not registros:
        raise ValueError("lote.RegistroFacturacion o registros: lista obligatoria")
    altas = 0; anulaciones = 0; total = D("0"); cuota = D("0"); huellas = []
    for r in registros:
        if not isinstance(r, dict):
            raise ValueError("registros: elemento invalido")
        es_anulacion = "IDEmisorFacturaAnulada" in (r.get("IDFactura") or {})
        if es_anulacion:
            anulaciones += 1
        else:
            altas += 1
            try:
                total += D(str(r.get("ImporteTotal", "0")))
                cuota += D(str(r.get("CuotaTotal", "0")))
            except InvalidOperation:
                raise ValueError("ImporteTotal/CuotaTotal invalidos en el lote") from None
        huellas.append(r.get("Huella"))
    return {
        "registros": len(registros), "altas": altas, "anulaciones": anulaciones,
        "importe_total_altas": _formato_importe(total), "cuota_total_altas": _formato_importe(cuota),
        "primera_huella": huellas[0], "ultima_huella": huellas[-1],
        "todas_huellas_sha256": all(isinstance(h, str) and bool(re.fullmatch(r"[0-9A-F]{64}", h)) for h in huellas),
        "nota": "Resumen aritmetico del lote; no acredita remision a la AEAT.",
    }


def simular_remision(data):
    """Simula la respuesta AEAT sobre un lote local; nunca envia nada."""
    datos = data or {}
    registros = datos.get("registros")
    if not isinstance(registros, list) or not registros or len(registros) > 1000:
        raise ValueError("registros: lista obligatoria de 1 a 1000 elementos")
    validacion = validar_cadena({"registros": registros})
    por_indice = {}
    for incidencia in validacion["incidencias"]:
        por_indice.setdefault(incidencia["indice"], []).append(incidencia)
    respuestas = []
    for indice, item in enumerate(registros):
        errores = por_indice.get(indice, [])
        estado = "aceptado" if not errores else "rechazado"
        respuestas.append({
            "indice": indice,
            "tipo": str(item.get("tipo", "alta")).lower(),
            "estado": estado,
            "codigos_error": [e["codigo"] for e in errores],
        })
    return {
        "simulacion": True, "enviado_a_aeat": False,
        "aceptados": sum(1 for r in respuestas if r["estado"] == "aceptado"),
        "rechazados": sum(1 for r in respuestas if r["estado"] == "rechazado"),
        "respuestas": respuestas,
        "aviso": "Simulacion local; no es una respuesta de la AEAT ni acredita presentacion.",
    }


def validar_numeracion(data):
    """Detecta duplicados y huecos basicos en una serie de numeros declarada."""
    datos = data or {}
    serie = _serie(datos.get("serie", "default"), "serie")
    numeros = datos.get("numeros")
    if not isinstance(numeros, list) or not numeros or len(numeros) > 5000:
        raise ValueError("numeros: lista obligatoria de 1 a 5000 elementos")
    vistos = set(); duplicados = []; validos = []
    for numero in numeros:
        texto = _texto(numero, "numero", 60)
        if texto in vistos:
            duplicados.append(texto)
        else:
            vistos.add(texto); validos.append(texto)
    patron = re.compile(r"^(.*?)(\d+)$")
    analizados = [patron.fullmatch(n) for n in validos]
    con_numero = [m for m in analizados if m]
    huecos = []
    if con_numero and len(con_numero) == len(validos):
        prefijos = {m.group(1) for m in con_numero}
        if len(prefijos) == 1:
            valores = sorted(int(m.group(2)) for m in con_numero)
            ancho = max(len(m.group(2)) for m in con_numero)
            prefijo = next(iter(prefijos))
            unicos = sorted(set(valores))
            for a, b in zip(unicos, unicos[1:]):
                for faltante in range(a + 1, b):
                    huecos.append(f"{prefijo}{str(faltante).zfill(ancho)}")
    return {
        "serie": serie, "declarados": len(numeros), "unicos": len(validos),
        "duplicados": sorted(set(duplicados)), "huecos": huecos,
        "valida": not duplicados,
        "nota": "La serie no debe tener duplicados. Los huecos pueden ser justificados (anuladas, borradores); revisar antes de afirmar un error.",
    }


def preparar_rectificativa(data):
    """Prepara un registro rectificativo R1-R5 a partir de la factura original."""
    datos = data or {}
    tipo_rect = _texto(datos.get("tipo_rectificativa", ""), "tipo_rectificativa", 1).upper()
    if tipo_rect not in TIPOS_RECTIFICATIVA:
        raise ValueError("tipo_rectificativa: usa I (incremental) o S (sustitutiva)")
    codigo = _texto(datos.get("tipo_factura", ""), "tipo_factura", 2).upper()
    if codigo not in ("R1", "R2", "R3", "R4", "R5"):
        raise ValueError("tipo_factura: para rectificativas usa R1, R2, R3, R4 o R5")
    original = datos.get("original") if isinstance(datos.get("original"), dict) else {}
    if not original:
        raise ValueError("original: datos de la factura rectificada obligatorios")
    base = D(str(datos.get("base_rectificada", "0")))
    if base < 0:
        raise ValueError("base_rectificada: no puede ser negativa")
    return {
        "tipo_factura": codigo,
        "tipo_rectificativa": tipo_rect,
        "facturas_rectificadas": [{
            "nif_emisor": _nif(original.get("nif_emisor"), "original.nif_emisor"),
            "num_serie": _serie(original.get("num_serie"), "original.num_serie"),
            "fecha_expedicion": _fecha(original.get("fecha_expedicion", original.get("fecha")), "original.fecha_expedicion"),
        }],
        "importe_rectificacion": _formato_importe(_importe(datos.get("importe_rectificacion"), "importe_rectificacion", permitir_negativo=True)),
        "motivo": _texto(datos.get("motivo", ""), "motivo", 500, minimo=0) if datos.get("motivo") else "",
        "nota": "Estructura preparada; la huella se calcula al construir el RegistroAlta con tipo_factura R y tipo_rectificativa. No emite ni anula facturas.",
    }


def ejemplo_oficial():
    """Tres registros oficiales AEAT para comprobar la implementacion."""
    r1 = registro_alta({
        "nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "01-01-2024",
        "tipo_factura": "F1", "cuota_total": "12.35", "importe_total": "123.45",
        "fecha_hora_huso": "2024-01-01T19:20:30+01:00",
    })
    r2 = registro_alta({
        "nif_emisor": "89890001K", "num_serie": "12345679/G34", "fecha_expedicion": "01-01-2024",
        "tipo_factura": "F1", "cuota_total": "12.35", "importe_total": "123.45",
        "huella_anterior": r1["huella"], "fecha_hora_huso": "2024-01-01T19:20:35+01:00",
    })
    r3 = registro_anulacion({
        "nif_emisor": "89890001K", "num_serie": "12345679/G34", "fecha_expedicion": "01-01-2024",
        "huella_anterior": r2["huella"], "fecha_hora_huso": "2024-01-01T19:20:40+01:00",
    })
    return [r1, r2, r3]
