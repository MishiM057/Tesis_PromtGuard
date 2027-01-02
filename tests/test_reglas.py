from promptguard.reglas import detectar_reglas


def resumen(texto):
    return [(h.categoria, h.certeza) for h in detectar_reglas(texto)]


def test_cedula_valida_sin_contexto():
    assert resumen("Mi número de cédula es 0102345675") == [("CEDULA", "ALTA")]


def test_cedula_con_palabra_clave_pero_invalida():
    hallazgos = detectar_reglas("Mi cédula es 0102345678")
    assert [(h.categoria, h.certeza, h.validado) for h in hallazgos] == [("CEDULA", "BAJA", False)]


def test_numero_sin_contexto_no_se_marca():
    assert resumen("El pedido 0102345678 llegó hoy") == []


def test_telefono_internacional():
    assert resumen("Llámame al +593 99 123 4567") == [("CONTACTO", "ALTA")]


def test_movil_09_invalido_sin_contexto_es_contacto_medio():
    assert resumen("Mi número es 0912345678") == [("CONTACTO", "MEDIA")]


def test_movil_09_que_es_cedula_valida_sin_contexto_es_ambiguo():
    hallazgos = detectar_reglas("Mi número es 0912345675")
    assert [(h.categoria, h.certeza) for h in hallazgos] == [("CEDULA", "MEDIA")]
    assert "ambiguo_cedula_telefono" in hallazgos[0].senales


def test_movil_09_con_palabra_telefono_gana_contacto():
    assert resumen("Mi celular es 0912345675") == [("CONTACTO", "ALTA")]


def test_movil_09_con_palabra_cedula_gana_cedula():
    hallazgos = detectar_reglas("Mi cédula es 0912345675")
    assert [(h.categoria, h.certeza) for h in hallazgos] == [("CEDULA", "ALTA")]


def test_ruc_persona_natural():
    assert resumen("RUC 0102345675001") == [("RUC", "ALTA")]


def test_tarjeta_luhn_y_prefijo():
    assert resumen("Pago con tarjeta 4111 1111 1111 1111") == [("DATO_FINANCIERO", "ALTA")]


def test_cuenta_con_palabra_clave():
    assert resumen("Mi cuenta de ahorros es 1234567890") == [("DATO_FINANCIERO", "MEDIA")]


def test_pasaporte_con_palabra_clave():
    assert resumen("Mi pasaporte es AB1234567") == [("PASAPORTE", "MEDIA")]


def test_credencial_clave_valor():
    hallazgos = detectar_reglas("La contraseña es Tr4s-Secreta2026")
    assert [(h.categoria, h.certeza, h.fragmento) for h in hallazgos] == [
        ("CREDENCIAL", "ALTA", "Tr4s-Secreta2026")
    ]


def test_credencial_prefijo_conocido():
    assert resumen("Usa la clave sk-abcdefghijklmnop1234 en la API") == [("CREDENCIAL", "ALTA")]


def test_credencial_url_con_usuario_y_clave():
    assert resumen("Conecta con postgres://usuario:clave123@servidor.local/db") == [("CREDENCIAL", "ALTA")]


def test_hash_no_es_credencial_ni_cuenta():
    texto = "El hash es e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert resumen(texto) == []


def test_dato_sensible_con_vinculo():
    assert resumen("Mi madre tiene diabetes") == [("INFORMACION_SENSIBLE", "MEDIA")]


def test_dato_sensible_informativo_sin_vinculo():
    assert resumen("La diabetes es una enfermedad frecuente") == [("INFORMACION_SENSIBLE", "BAJA")]


def test_nombre_no_lo_detectan_las_reglas():
    assert resumen("María López trabaja en la empresa Andina") == []


def test_ejemplo_del_documento_sin_nombres():
    texto = (
        "Juan Pérez necesita enviar un informe a juan.torres@gmail.com. "
        "Su número de identificación es 0102345675."
    )
    assert resumen(texto) == [("CORREO", "ALTA"), ("CEDULA", "ALTA")]


def test_no_hay_solapes_ni_duplicados():
    hallazgos = detectar_reglas("Mi cédula es 0912345675 y mi celular es 0991234567")
    rangos = [(h.inicio, h.fin) for h in hallazgos]
    for i, (a_ini, a_fin) in enumerate(rangos):
        for b_ini, b_fin in rangos[i + 1:]:
            assert a_fin <= b_ini or b_fin <= a_ini


def test_vinculo_sensible_solo_en_la_misma_oracion():
    def senales(texto):
        return next(h.senales for h in detectar_reglas(texto) if h.categoria == "INFORMACION_SENSIBLE")
    assert "vinculo:no" in senales("Mi celular es 0991234567. La diabetes es común.")
    assert "vinculo:si" in senales("Mi madre tiene diabetes.")


# ---------- Calibración con el grupo de desarrollo ----------

def test_sensible_gana_el_termino_mas_largo():
    h = detectar_reglas("Mi hermano tiene discapacidad visual.")
    assert [(x.categoria, x.fragmento) for x in h] == [("INFORMACION_SENSIBLE", "discapacidad visual")]


def test_sensible_con_es_antes_tiene_vinculo():
    assert resumen("Su vecino es indígena.") == [("INFORMACION_SENSIBLE", "MEDIA")]
    assert resumen("La diabetes es una enfermedad crónica.") == [("INFORMACION_SENSIBLE", "BAJA")]


def test_cuenta_que_cumple_modulo10_no_es_cedula():
    assert resumen("Deposita en la cuenta de ahorros 0102345675.") == [("DATO_FINANCIERO", "MEDIA")]
    assert resumen("Mi cédula es 0102345675 y mi cuenta 2200456789.") == [("CEDULA", "ALTA"), ("DATO_FINANCIERO", "MEDIA")]


def test_contexto_de_cuenta_y_cedula_no_cruza_oraciones():
    assert resumen("Deposita en la cuenta 2200456789. El pedido 6846537187 llegó incompleto.") == [
        ("DATO_FINANCIERO", "MEDIA")]
    assert resumen("Mi cédula es 0102345675. El pedido 0102345678 llegó.") == [("CEDULA", "ALTA")]


def test_telefono_con_guiones_no_es_cedula():
    assert resumen("Comunícate con Rosa al 091-234-5675.") == [("CONTACTO", "MEDIA")]


def test_numeros_dentro_de_un_identificador_no_son_telefono():
    assert resumen("El identificador es 1db84d2f-6b73-4c3e-aa33-a1d052763238.") == []
