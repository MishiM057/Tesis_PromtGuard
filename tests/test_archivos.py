"""Escenarios E7, E8 y E9 de la Tabla 18 y reglas de archivos de la sección 8.2."""
from ayudas import cedula, crear_xlsx, leer_xlsx

from promptguard.archivos import ErrorArchivo, analizar_archivo
from promptguard.ner import DetectorListaNombres

NOMBRES = DetectorListaNombres(["Juan Pérez", "María López", "Ana Torres"])
CED1 = "0102345675"
CED2 = cedula("170456789")


def esperar_error(contenido, nombre, codigo=422):
    try:
        analizar_archivo(contenido, nombre, modo="reglas")
    except ErrorArchivo as error:
        assert error.codigo == codigo, (str(error), error.codigo)
        return str(error)
    raise AssertionError("Debía fallar")


# ---------- E7: Excel de clientes ----------

def test_e7_excel_de_clientes_numera_y_conserva_compras():
    libro = crear_xlsx({"Clientes": [
        ["Nombre", "Cédula", "Compras"],
        ["Juan Pérez", CED1, 150.5],
        ["María López", CED2, 80],
        ["Juan Pérez", CED1, 20.75],
    ]})
    r = analizar_archivo(libro, "clientes.xlsx", modo="hibrido", detector_ner=NOMBRES)
    hoja = leer_xlsx(r.contenido)["Clientes"]
    assert hoja == [
        ["Nombre", "Cédula", "Compras"],
        ["[NOMBRE_1]", "[CEDULA_1]", 150.5],
        ["[NOMBRE_2]", "[CEDULA_2]", 80],
        ["[NOMBRE_1]", "[CEDULA_1]", 20.75],
    ]
    assert r.nombre_salida == "clientes_protegido.xlsx"
    assert r.nivel_global == "ALTO"
    assert r.resumen["celdas_con_hallazgos"] == 6 and r.resumen["filas_afectadas"] == 3


def test_nombre_y_cedula_en_la_misma_fila_activan_agravante():
    libro = crear_xlsx({"Hoja1": [["Nombre", "Cédula"], ["Ana Torres", CED1]]})
    r = analizar_archivo(libro, "datos.xlsx", detector_ner=NOMBRES)
    nombre = next(h for h in r.hallazgos if h["categoria"] == "NOMBRE")
    assert "agravante_combinacion" in nombre["senales"]
    assert nombre["ubicacion"]["celda"] == "A2"


def test_varias_hojas_comparten_numeracion():
    libro = crear_xlsx({"Enero": [["Cliente"], ["Juan Pérez"]], "Febrero": [["Cliente"], ["María López"]]})
    hojas = leer_xlsx(analizar_archivo(libro, "ventas.xlsx", detector_ner=NOMBRES).contenido)
    assert hojas["Enero"][1] == ["[NOMBRE_1]"] and hojas["Febrero"][1] == ["[NOMBRE_2]"]


def test_formulas_no_se_procesan_y_se_informan():
    libro = crear_xlsx({"Hoja1": [["Valor"], [10], ["=SUM(A2:A2)"]]})
    r = analizar_archivo(libro, "f.xlsx", modo="reglas")
    assert leer_xlsx(r.contenido)["Hoja1"][2] == ["=SUM(A2:A2)"]
    assert any("fórmula" in aviso for aviso in r.limitaciones)


def test_cedula_guardada_como_numero_en_columna_cedula():
    libro = crear_xlsx({"Hoja1": [["Cédula"], [102345675]]})   # Excel perdió el cero inicial
    r = analizar_archivo(libro, "c.xlsx", modo="reglas")
    assert leer_xlsx(r.contenido)["Hoja1"][1] == ["[CEDULA]"]


# ---------- E8: CSV con punto y coma, tildes y BOM ----------

def test_e8_csv_conserva_delimitador_bom_y_tildes():
    texto = "Nombre;Cédula;Ciudad\r\nJosé Ñúñez;0102345675;Quito\r\n"
    r = analizar_archivo(b"\xef\xbb\xbf" + texto.encode("utf-8"), "datos.csv", modo="reglas")
    assert r.contenido.startswith(b"\xef\xbb\xbf")
    assert r.contenido.decode("utf-8-sig") == "Nombre;Cédula;Ciudad\r\nJosé Ñúñez;[CEDULA];Quito\r\n"
    assert r.resumen["delimitador"] == ";" and r.resumen["codificacion"] == "utf-8 con BOM"


def test_csv_latin1_se_devuelve_en_latin1():
    contenido = "nombre,cédula\nPeña,0102345675\n".encode("latin-1")
    r = analizar_archivo(contenido, "viejo.csv", modo="reglas")
    assert r.contenido.decode("latin-1") == "nombre,cédula\nPeña,[CEDULA]\n"


def test_csv_sin_encabezado_tambien_se_analiza():
    r = analizar_archivo(b"0102345675,Quito\n", "s.csv", modo="reglas")
    assert r.contenido == b"[CEDULA],Quito\n"
    assert r.vista_previa[0]["con_encabezado"] is False


def test_valor_con_delimitador_conserva_comillas():
    r = analizar_archivo(b'nota,ced\n"hola, mundo",0102345675\n', "q.csv", modo="reglas")
    assert r.contenido == b'nota,ced\n"hola, mundo",[CEDULA]\n'


# ---------- Encabezados como contexto (sección 8.2) ----------

def test_columna_cedula_enmascara_valor_que_no_valida():
    r = analizar_archivo(b"Cedula\n1234567890\n", "c.csv", modo="reglas")
    assert r.contenido == b"Cedula\n[CEDULA]\n"
    assert r.hallazgos[0]["revisar"] is True and r.hallazgos[0]["certeza"] == "BAJA"


def test_columna_ruc_enmascara_aunque_no_tenga_formato():
    r = analizar_archivo(b"RUC\n12-34\n", "r.csv", modo="reglas")
    assert r.contenido == b"RUC\n[RUC]\n" and "no_valida" in r.hallazgos[0]["senales"]


def test_columna_celular_resuelve_el_caso_ambiguo():
    numero = "0912345675"                       # es cédula válida y también parece un móvil
    r = analizar_archivo(f"Celular\n{numero}\n".encode(), "t.csv", modo="reglas")
    assert r.contenido == b"Celular\n[CONTACTO]\n"


def test_columna_contrasena():
    r = analizar_archivo(b"usuario;clave\nmlopez;Qx7!pLm29zT\n", "u.csv", modo="reglas")
    assert r.contenido == b"usuario;clave\nmlopez;[CREDENCIAL]\n"


def test_columna_monto_no_cambia():
    texto = b"Producto,Monto\nLaptop,1500\nMouse,25\n"
    assert analizar_archivo(texto, "m.csv", modo="reglas").contenido == texto


# ---------- Agravante de volumen y prompt + archivo (M6) ----------

def test_alerta_de_volumen_desde_diez_filas():
    filas = "".join(f"{cedula(f'0102345{i:02d}')}\n" for i in range(10))
    r10 = analizar_archivo(("Cedula\n" + filas).encode(), "v.csv", modo="reglas")
    r9 = analizar_archivo(("Cedula\n" + "".join(filas.splitlines(True)[:9])).encode(), "v.csv", modo="reglas")
    assert r10.alerta_volumen is True and r9.alerta_volumen is False


def test_prompt_y_archivo_comparten_marcadores_m6():
    csv_ = "Cliente\nMaría López\nJuan Pérez\n".encode()
    r = analizar_archivo(csv_, "c.csv", detector_ner=NOMBRES, prompt="Resume las compras de Juan Pérez")
    assert r.texto_protegido == "Resume las compras de [NOMBRE_1]"
    assert r.contenido.decode() == "Cliente\n[NOMBRE_2]\n[NOMBRE_1]\n"


def test_la_respuesta_no_incluye_los_valores_originales():
    r = analizar_archivo(f"Nombre,Cédula\nAna Torres,{CED1}\n".encode(), "p.csv", detector_ner=NOMBRES)
    datos = str(r.a_diccionario(incluir_archivo=False))
    assert CED1 not in datos and "Ana Torres" not in datos


# ---------- E9: archivos vacíos, inválidos o demasiado grandes ----------

def test_e9_archivo_vacio():
    assert "vacío" in esperar_error(b"", "a.csv")
    assert "vacío" in esperar_error(b"   \n  ", "a.csv")


def test_e9_formato_no_permitido():
    assert "Formato no permitido" in esperar_error(b"%PDF-1.4", "informe.pdf")
    assert "macros" in esperar_error(b"PK\x03\x04", "libro.xlsm")


def test_e9_xlsx_falso_o_danado():
    assert "no es un libro" in esperar_error(b"esto no es excel", "falso.xlsx")
    assert "no es un libro" in esperar_error(b"PK\x03\x04basura", "danado.xlsx")


def test_e9_archivo_demasiado_grande():
    assert "5 MB" in esperar_error(b"a" * (5 * 1024 * 1024 + 1), "grande.csv", codigo=413)


def test_e9_demasiadas_hojas():
    libro = crear_xlsx({f"H{i}": [["x"]] for i in range(11)})
    assert "hojas" in esperar_error(libro, "h.xlsx", codigo=413)


def test_nombre_con_ruta_se_ignora():
    r = analizar_archivo(b"a,b\n", "C:\\carpeta\\..\\datos.csv", modo="reglas")
    assert r.nombre_salida == "datos_protegido.csv"


# ---------- Calibración: información sensible en tablas ----------

def test_encabezado_diagnostico_vincula_el_dato_de_salud():
    libro = crear_xlsx({"Pacientes": [["Paciente", "Diagnóstico"], ["Sin nombre", "hipertensión"]]})
    hoja = leer_xlsx(analizar_archivo(libro, "pacientes.xlsx", modo="reglas").contenido)["Pacientes"]
    assert hoja[1][1] == "[INFORMACION_SENSIBLE]"


def test_sin_encabezado_la_fila_con_cedula_vincula_el_dato_sensible():
    libro = crear_xlsx({"Hoja1": [["Ana Torres", CED1, "diabetes"], ["Informe anual", None, "diabetes"]]})
    r = analizar_archivo(libro, "datos.xlsx", modo="reglas")
    assert leer_xlsx(r.contenido)["Hoja1"] == [
        ["Ana Torres", "[CEDULA]", "[INFORMACION_SENSIBLE]"],
        ["Informe anual", None, "diabetes"],             # sin persona en la fila: término informativo
    ]
    sensible = next(h for h in r.hallazgos if h["categoria"] == "INFORMACION_SENSIBLE")
    assert sensible["revisar"] is True
