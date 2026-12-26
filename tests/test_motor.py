"""Escenarios funcionales de la Tabla 18 (E1 a E6 y E10) y reglas de integración.

Se usa DetectorListaNombres en lugar del modelo real, para que las pruebas no dependan de descargar pesos.
"""
from promptguard.enmascaramiento import posicion_utf16, vista_parcial
from promptguard.integracion import combinar, integrar
from promptguard.modelos import Hallazgo
from promptguard.motor import ErrorEntrada, analizar
from promptguard.ner import DetectorListaNombres, EntidadNER, entidades_a_hallazgos

NOMBRES = DetectorListaNombres(["Juan Pérez", "María López", "Ana Torres", "Luis"])


def cats(resultado):
    return [(h["categoria"], h["marcador"]) for h in resultado.hallazgos if h["enmascarado"]]


# ---------- Escenarios de la Tabla 18 ----------

def test_e1_nombre_correo_y_cedula_nivel_alto_por_combinacion():
    r = analizar("Juan Pérez, correo juan.perez@mail.com, cédula 0102345675", detector_ner=NOMBRES)
    assert r.texto_protegido == "[NOMBRE], correo [CORREO], cédula [CEDULA]"
    assert r.nivel_global == "ALTO"
    nombre = next(h for h in r.hallazgos if h["categoria"] == "NOMBRE")
    assert "agravante_combinacion" in nombre["senales"]


def test_e2_dos_nombres_y_repeticion_conserva_marcador():
    r = analizar("Juan Pérez le envió el informe a María López. Después Juan Pérez lo revisó.", detector_ner=NOMBRES)
    assert r.texto_protegido == "[NOMBRE_1] le envió el informe a [NOMBRE_2]. Después [NOMBRE_1] lo revisó."


def test_e2_un_solo_nombre_va_sin_numero():
    r = analizar("Juan Pérez necesita el informe", detector_ner=NOMBRES)
    assert r.texto_protegido == "[NOMBRE] necesita el informe"


def test_e3_sin_datos_sensibles_el_texto_queda_igual():
    texto = "Redacta un correo formal para pedir una reunión el lunes."
    r = analizar(texto, detector_ner=NOMBRES)
    assert r.texto_protegido == texto
    assert r.hallazgos == [] and r.nivel_global == "SIN_RIESGO"


def test_e4_numero_que_no_valida_sin_contexto_no_se_enmascara():
    texto = "El pedido 0102345678 llegó hoy"
    assert analizar(texto, detector_ner=NOMBRES).texto_protegido == texto


def test_e5_movil_con_593_y_con_09_es_el_mismo_contacto():
    r = analizar("Mi celular es +593 99 123 4567, o escribe al celular 0991234567", detector_ner=NOMBRES)
    assert r.texto_protegido == "Mi celular es [CONTACTO], o escribe al celular [CONTACTO]"


def test_e6_solo_la_contrasena_se_reemplaza_y_no_el_hash():
    texto = "contraseña: Qx7!pLm29zT y el hash es 5d41402abc4b2a76b9719d911017c592"
    r = analizar(texto, detector_ner=NOMBRES)
    assert r.texto_protegido == "contraseña: [CREDENCIAL] y el hash es 5d41402abc4b2a76b9719d911017c592"


def test_e10_posiciones_correctas_con_emojis_y_tildes():
    texto = "😀 Ñandú: mi cédula es 0102345675"
    r = analizar(texto, modo="reglas")
    h = r.hallazgos[0]
    assert texto[h["inicio"]:h["fin"]] == "0102345675"
    assert h["inicio_utf16"] == h["inicio"] + 1          # el emoji ocupa dos unidades en UTF-16
    assert posicion_utf16("😀", 1) == 2


# ---------- Modos, entradas y privacidad de la respuesta ----------

def test_modo_reglas_no_detecta_nombres():
    r = analizar("Juan Pérez, cédula 0102345675", modo="reglas")
    assert r.texto_protegido == "Juan Pérez, cédula [CEDULA]"


def test_modo_ner_sin_modelo_da_error_claro():
    try:
        analizar("Hola Juan", modo="ner")
    except ErrorEntrada as error:
        assert "NER" in str(error)
    else:
        raise AssertionError("Debía fallar")


def test_texto_vacio_o_muy_largo_da_error():
    for texto in ("   ", "a" * 20_001):
        try:
            analizar(texto, modo="reglas")
        except ErrorEntrada:
            continue
        raise AssertionError("Debía fallar")


def test_la_respuesta_no_incluye_el_valor_completo():
    r = analizar("Mi cédula es 0102345675", modo="reglas")
    assert "0102345675" not in str(r.hallazgos)
    assert r.hallazgos[0]["vista"] == "01••••••75"
    assert vista_parcial("abc") == "•••"


def test_usuario_puede_desmarcar_un_hallazgo_i7():
    texto = "Mi cédula es 0102345675"
    h = analizar(texto, modo="reglas").hallazgos[0]
    r = analizar(texto, modo="reglas", desmarcados=[(h["inicio"], h["fin"])])
    assert r.texto_protegido == texto


def test_advertencias_por_grupo():
    r = analizar("Juan Pérez, cédula 0102345675", detector_ner=NOMBRES)
    assert [a["grupo"] for a in r.advertencias] == ["Identificadores", "Nombres"]


# ---------- Reglas de integración ----------

def _h(cat, ini, fin, texto, metodo="reglas", conf=0.95, certeza="ALTA", validado=True, senales=None):
    return Hallazgo(categoria=cat, fragmento=texto[ini:fin], inicio=ini, fin=fin, metodos=[metodo],
                    confianza=conf, certeza=certeza, validado=validado, senales=senales or [])


def test_i1_fusion_combina_confianzas():
    t = "Juan Pérez"
    res = combinar(t, [_h("NOMBRE", 0, 10, t, conf=0.75)], [_h("NOMBRE", 0, 10, t, "ner", conf=0.9)])
    assert len(res) == 1 and res[0].metodos == ["ner", "reglas"] and res[0].confianza == 0.975


def test_i3_nombre_dentro_de_correo_se_descarta():
    t = "escribe a juan.perez@mail.com"
    res = combinar(t, [_h("CORREO", 10, 29, t)], [_h("NOMBRE", 10, 20, t, "ner", certeza="BAJA")])
    assert [h.categoria for h in res] == ["CORREO"]


def test_i4_solape_parcial_recorta_el_ner():
    t = "Ana 0102345675"
    res = combinar(t, [_h("CEDULA", 4, 14, t)], [_h("NOMBRE", 0, 8, t, "ner", certeza="BAJA")])
    assert [(h.categoria, h.fragmento) for h in res] == [("NOMBRE", "Ana"), ("CEDULA", "0102345675")]


def test_i5_entidades_son_informativas_por_defecto():
    t = "Trabajo en Quito"
    hall = entidades_a_hallazgos(t, [EntidadNER("LOC", 11, 16, 0.99)])
    salida = integrar(t, [], hall, "hibrido")
    assert salida[0].categoria == "ENTIDAD" and salida[0].enmascarar is False


def test_i6_umbrales_revision_y_descarte():
    t = "Hola Luis y Pedro"
    hall = entidades_a_hallazgos(t, [EntidadNER("PER", 5, 9, 0.65), EntidadNER("PER", 12, 17, 0.40)])
    salida = integrar(t, [], hall, "ner")
    assert [(h.fragmento, h.revisar) for h in salida] == [("Luis", True)]


def test_ner_une_nombres_contiguos_y_quita_tratamientos():
    t = "La Ing. Ana Torres llamó"
    ents = [EntidadNER("PER", 3, 11, 0.9), EntidadNER("PER", 12, 18, 0.92)]
    hall = entidades_a_hallazgos(t, ents)
    assert [(h.fragmento, h.certeza) for h in hall] == [("Ana Torres", "ALTA")]   # sube por el tratamiento


def test_sensible_sin_vinculo_es_informativo():
    r = analizar("La diabetes es una enfermedad común", modo="reglas")
    assert r.texto_protegido == "La diabetes es una enfermedad común"


def test_titulo_separado_no_baja_la_confianza_del_nombre():
    # Salida real del modelo BERTIN para esta frase (estrategia "simple").
    t = "La Ing. Patricia Guamán aprobó el informe de Diego Salazar."
    ents = [EntidadNER("PER", 3, 6, 0.587), EntidadNER("PER", 6, 23, 0.862), EntidadNER("PER", 45, 58, 0.999)]
    hall = entidades_a_hallazgos(t, ents)
    assert [(h.fragmento, h.confianza, h.certeza) for h in hall] == [
        ("Patricia Guamán", 0.862, "ALTA"), ("Diego Salazar", 0.999, "MEDIA")]
