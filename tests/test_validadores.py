from promptguard.validadores import (
    entropia_shannon,
    es_cedula_valida,
    es_ruc_valido,
    es_telefono_ecuador,
    luhn_valido,
    prefijo_tarjeta_valido,
)


def test_cedulas_validas():
    for cedula in ["0102345675", "0103456786", "0101234565", "1702345677", "3012345678"]:
        assert es_cedula_valida(cedula), cedula


def test_cedulas_invalidas():
    # 9999999999: provincia 99. 0102345678: verificador incorrecto. 0106345675: tercer dígito 6.
    for cedula in ["9999999999", "0102345678", "0103456789", "0106345675", "010234567", "01023456A5"]:
        assert not es_cedula_valida(cedula), cedula


def test_ruc_persona_natural():
    assert es_ruc_valido("0102345675001")
    assert not es_ruc_valido("0102345678001")
    assert not es_ruc_valido("0102345675002")


def test_luhn_y_prefijos():
    assert luhn_valido("4111111111111111")
    assert not luhn_valido("4111111111111112")
    assert prefijo_tarjeta_valido("4111111111111111")
    assert prefijo_tarjeta_valido("5105105105105100")
    assert prefijo_tarjeta_valido("378282246310005")
    assert not prefijo_tarjeta_valido("6011111111111117")


def test_telefonos_ecuador():
    assert es_telefono_ecuador("0991234567")
    assert es_telefono_ecuador("+593 99 123 4567")
    assert es_telefono_ecuador("022345678")
    assert not es_telefono_ecuador("0812345678")
    assert not es_telefono_ecuador("12345")


def test_entropia():
    assert entropia_shannon("aaaa") == 0
    assert abs(entropia_shannon("abcdefgh") - 3.0) < 1e-9
    assert entropia_shannon("") == 0.0
