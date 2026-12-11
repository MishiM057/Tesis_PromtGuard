from promptguard.contexto import hay_palabra, normalizar


def test_normalizar_quita_tildes_y_mayusculas():
    assert normalizar("Cédula CI") == "cedula ci"


def test_hay_palabra_cerca_del_rango():
    texto = "Mi cédula es 0102345675"
    inicio = texto.index("0102")
    assert hay_palabra(texto, inicio, inicio + 10, ["cedula"])


def test_hay_palabra_no_aparece():
    texto = "El pedido es 0102345675"
    inicio = texto.index("0102")
    assert not hay_palabra(texto, inicio, inicio + 10, ["cedula"])
