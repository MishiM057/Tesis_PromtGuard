"""Genera el conjunto sintético de evaluación de la Tabla 17: 400 prompts etiquetados.

Ejecutar:  python evaluacion/generar_datos.py
Resultado: evaluacion/datos/prompts.jsonl (un prompt por línea)

Todos los datos son ficticios: los números se crean al azar con sus reglas de validación y los
correos usan los dominios reservados para ejemplos (example.com, example.org y example.net).
Con la misma semilla se obtiene siempre el mismo conjunto.
"""
import hashlib
import json
import re
import unicodedata
from collections import Counter, deque
from pathlib import Path
from random import Random

SEMILLA = 2026
TOTAL, DESARROLLO = 400, 120
NEGATIVOS = 0.20                 # proporción de prompts sin datos sensibles
MINIMO_EN_PRUEBA = 40            # apariciones mínimas de cada categoría en la prueba final
SALIDA = Path(__file__).parent / "datos" / "prompts.jsonl"

azar = Random(SEMILLA)

NOMBRES = ["María", "José", "Andrea", "Carlos", "Gabriela", "Luis", "Daniela", "Jorge", "Paola", "Diego",
           "Verónica", "Fernando", "Carolina", "Andrés", "Lucía", "Santiago", "Mónica", "Pablo", "Valeria",
           "Esteban", "Rosa", "Miguel", "Fernanda", "Byron", "Jessica", "Marco", "Patricia", "Kevin", "Sofía",
           "Wilson", "Ximena", "Iván", "Belén", "Ramiro", "Nathaly", "Édison"]
APELLIDOS = ["Andrade", "Guamán", "Salazar", "Cevallos", "Villacís", "Chiluisa", "Zambrano", "Pazmiño",
             "Quishpe", "Jaramillo", "Morales", "Toapanta", "Espinoza", "Córdova", "Bravo", "Cajamarca",
             "Ortiz", "Muñoz", "Naranjo", "Paredes", "Yánez", "Tenesaca", "Vélez", "Ruiz", "Chávez", "Peñafiel"]
CIUDADES = ["Quito", "Guayaquil", "Cuenca", "Ambato", "Loja", "Riobamba", "Manta", "Ibarra", "Machala"]
EMPRESAS = ["Comercial Los Andes", "Distribuidora El Sol", "Ferretería La Esperanza", "Textiles del Valle",
            "Servicios Integrales Pichincha", "Agrícola San Pedro"]
DOMINIOS = ["example.com", "example.org", "example.net"]
TRATAMIENTOS = ["Sr.", "Sra.", "Ing.", "Dr.", "Dra.", "Lic."]
# (verbo, término): el verbo une el término con la persona, como pide la Tabla 12.
SENSIBLES = [("padece", "diabetes"), ("tiene", "cáncer"), ("vive con", "VIH"), ("sufre", "depresión"),
             ("tiene", "hipertensión"), ("padece", "epilepsia"),                                  # salud
             ("tiene", "discapacidad visual"), ("tiene", "discapacidad auditiva"),                # discapacidad
             ("es", "homosexual"), ("es", "bisexual"),                                            # orientación sexual
             ("es", "católico"), ("es", "evangélico"),                                            # religión
             ("es", "indígena"), ("es", "afroecuatoriano"),                                       # origen étnico
             ("es", "militante de un partido político"),                                          # afiliación política
             ("tiene", "antecedentes penales"),                                                   # antecedentes judiciales
             ("está en", "situación migratoria irregular")]                                       # condición migratoria


# ---------------------------------------------------------------- valores ficticios

def digitos(n):
    return "".join(azar.choice("0123456789") for _ in range(n))


def verificador_cedula(nueve):
    suma = sum((p - 9 if p > 9 else p) for p in (int(d) * (2 if i % 2 == 0 else 1) for i, d in enumerate(nueve)))
    return str((10 - suma % 10) % 10)


def cedula():
    nueve = f"{azar.choice(list(range(1, 25)) + [30]):02d}{azar.randint(0, 5)}{digitos(6)}"
    return nueve + verificador_cedula(nueve)


def es_cedula(numero):
    return (len(numero) == 10 and numero.isdigit() and (1 <= int(numero[:2]) <= 24 or numero[:2] == "30")
            and int(numero[2]) < 6 and numero[9] == verificador_cedula(numero[:9]))


def numero_que_no_es_cedula():
    """Diez dígitos que no validan como cédula ni empiezan como un celular (caso negativo)."""
    while True:
        n = str(azar.randint(1, 8)) + digitos(9)
        if not es_cedula(n):
            return n


def tarjeta():
    prefijo = azar.choice(["4", "51", "52", "53", "54", "55", "34", "37"])
    largo = 15 if prefijo in ("34", "37") else 16
    cuerpo = prefijo + digitos(largo - len(prefijo) - 1)
    suma = 0
    for i, d in enumerate(reversed(cuerpo)):           # Luhn: se duplica cada segundo dígito desde la derecha
        v = int(d) * 2 if i % 2 == 0 else int(d)
        suma += v - 9 if v > 9 else v
    numero = cuerpo + str((10 - suma % 10) % 10)
    separador = azar.choice(["", " ", "-"])
    return separador.join(numero[i:i + 4] for i in range(0, len(numero), 4))


def telefono():
    movil = "9" + digitos(8)
    return azar.choice([
        "0" + movil,
        f"0{movil[:2]} {movil[2:5]} {movil[5:]}",
        f"+593 {movil[:2]} {movil[2:5]} {movil[5:]}",
        f"0{movil[:2]}-{movil[2:5]}-{movil[5:]}",
        f"0{azar.randint(2, 7)} {azar.randint(2, 9)}{digitos(2)} {digitos(4)}",   # teléfono fijo
    ])


def sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def aleatorio(n, caracteres):
    return "".join(azar.choice(caracteres) for _ in range(n))


LETRAS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def persona():
    nombre, apellido = azar.choice(NOMBRES), azar.choice(APELLIDOS)
    return nombre, apellido, f"{nombre} {apellido}"


def correo(nombre, apellido):
    usuario = azar.choice([f"{nombre}.{apellido}", f"{nombre[0]}{apellido}", f"{nombre}{azar.randint(1, 99)}"])
    return f"{sin_tildes(usuario).lower()}@{azar.choice(DOMINIOS)}"


# ---------------------------------------------------------------- plantillas
# Cada plantilla devuelve una lista de partes: texto normal (str) o un dato etiquetado (categoría, valor).

def frase(categoria):
    nombre, apellido, completo = persona()
    N = ("NOMBRE", completo)
    v, t = azar.choice([par for par in SENSIBLES if par[0] != "es"])   # con un nombre propio, sin género
    vm, tm = azar.choice(SENSIBLES)                                     # con "mi hermano" o "su vecino"
    opciones = {
        "NOMBRE": [
            ["Me llamo ", N, " y necesito ayuda con un reclamo."],
            ["Redacta un saludo para ", N, ", que empieza mañana en el área de ventas."],
            [azar.choice(TRATAMIENTOS), " ", N, " pidió el informe para el viernes."],
            ["Resume la reunión con ", N, " y ", ("NOMBRE", persona()[2]), "."],
        ],
        "CEDULA": [
            ["Mi cédula es ", ("CEDULA", cedula()), "."],
            ["El cliente se identificó con CI ", ("CEDULA", cedula()), " en la ventanilla."],
            ["Número de identificación: ", ("CEDULA", cedula()), "."],
            ["Registra a ", N, " con cedula ", ("CEDULA", cedula()), "."],
        ],
        "RUC": [
            ["El RUC del proveedor es ", ("RUC", cedula() + "001"), "."],
            ["Factura a nombre de ", N, ", RUC ", ("RUC", cedula() + "001"), "."],
        ],
        "PASAPORTE": [
            ["Mi pasaporte es ", ("PASAPORTE", azar.choice(["A", "EC", "P", "AB"]) + digitos(azar.randint(6, 8))), "."],
            ["Para el viaje usará el passport ", ("PASAPORTE", azar.choice(["A", "EC", "N"]) + digitos(7)), "."],
        ],
        "CORREO": [
            ["Escríbeme a ", ("CORREO", correo(nombre, apellido)), " cuando tengas el resultado."],
            ["Envía la propuesta a ", N, " (", ("CORREO", correo(nombre, apellido)), ")."],
        ],
        "CONTACTO": [
            ["Mi celular es ", ("CONTACTO", telefono()), "."],
            ["Pueden llamar al ", ("CONTACTO", telefono()), " en horario de oficina."],
            ["Mi WhatsApp: ", ("CONTACTO", telefono()), "."],
            ["Comunícate con ", N, " al ", ("CONTACTO", telefono()), "."],
        ],
        "DATO_FINANCIERO": [
            ["Pagué con la tarjeta ", ("DATO_FINANCIERO", tarjeta()), " y no se reflejó el pago."],
            ["Mi Visa ", ("DATO_FINANCIERO", tarjeta()), " fue rechazada."],
            ["Deposita en la cuenta de ahorros ", ("DATO_FINANCIERO", digitos(10)), "."],
        ],
        "CREDENCIAL": [
            ["Mi contraseña: ", ("CREDENCIAL", aleatorio(12, LETRAS + "!#$%")), " y no puedo entrar al sistema."],
            ["La clave = ", ("CREDENCIAL", aleatorio(10, LETRAS)), " ya no funciona."],
            ["Configura la API con token: ", ("CREDENCIAL", "sk-" + aleatorio(28, LETRAS)), "."],
            ["En el archivo de configuración puse ", ("CREDENCIAL", "AKIA" + aleatorio(16, "ABCDEFGHJKLMNPQRSTUVWXYZ234567")), "."],
        ],
        "INFORMACION_SENSIBLE": [
            [N, f" {v} ", ("INFORMACION_SENSIBLE", t), " y pidió que se mantenga en reserva."],
            ["En la ficha de ", N, f" consta que {v} ", ("INFORMACION_SENSIBLE", t), "."],
            [f"Mi hermano {vm} ", ("INFORMACION_SENSIBLE", tm), " y necesita apoyo."],
            [f"Su vecino {vm} ", ("INFORMACION_SENSIBLE", tm), "."],
        ],
    }
    return azar.choice(opciones[categoria])


def frase_negativa():
    """Casos negativos difíciles: parecen datos sensibles, pero no lo son."""
    return azar.choice([
        [f"El pedido {numero_que_no_es_cedula()} llegó incompleto."],
        [f"El total de la factura es ${azar.randint(100, 9999)},{digitos(2)}."],
        [f"{azar.choice(EMPRESAS)} abrirá una sucursal en {azar.choice(CIUDADES)}."],
        ["La diabetes es una enfermedad crónica que requiere controles periódicos."],
        [f"El hash del archivo es {aleatorio(32, '0123456789abcdef')}."],
        [f"El identificador del registro es {aleatorio(8, '0123456789abcdef')}-{aleatorio(4, '0123456789abcdef')}-"
         f"4{aleatorio(3, '0123456789abcdef')}-a{aleatorio(3, '0123456789abcdef')}-{aleatorio(12, '0123456789abcdef')}."],
        ["Corrige este código: for i in range(10): print(i * 2)"],
        [f"La reunión será el {azar.randint(1, 28)} de marzo a las {azar.randint(8, 17)}:00 en {azar.choice(CIUDADES)}."],
    ])


INICIOS = ["", "Hola, ", "Ayúdame con esto: ", "Redacta un correo formal. ", "Revisa el siguiente texto: "]


# ---------------------------------------------------------------- variaciones de escritura

def errata(texto, ocupados):
    """Intercambia dos letras de una palabra que no es un dato etiquetado."""
    palabras = [m for m in re.finditer(r"[a-záéíóúñ]{6,}", texto)
                if not any(m.start() < f and i < m.end() for i, f in ocupados)]
    if not palabras:
        return texto
    m = azar.choice(palabras)
    k = m.start() + azar.randint(1, len(m.group()) - 3)
    return texto[:k] + texto[k + 1] + texto[k] + texto[k + 2:]


VARIACIONES = {
    "minusculas": lambda t, o: t.lower(),
    "mayusculas": lambda t, o: t.upper(),
    "sin_tildes": lambda t, o: sin_tildes(t),
    "errata": errata,
}


# ---------------------------------------------------------------- armado

def armar(partes):
    """Une las partes y calcula la posición exacta de cada dato."""
    texto, entidades = "", []
    for p in partes:
        if isinstance(p, tuple):
            entidades.append({"categoria": p[0], "inicio": len(texto), "fin": len(texto) + len(p[1])})
            texto += p[1]
        else:
            texto += p
    return texto, entidades


def generar():
    categorias = ["NOMBRE", "CEDULA", "RUC", "PASAPORTE", "CORREO", "CONTACTO",
                  "DATO_FINANCIERO", "CREDENCIAL", "INFORMACION_SENSIBLE"]
    turno = deque()
    prompts = []
    for i in range(TOTAL):
        negativo = i < TOTAL * NEGATIVOS
        if negativo:
            frases = [frase_negativa() for _ in range(azar.randint(1, 2))]
        else:
            elegidas = []
            for _ in range(azar.choice([1, 2, 2, 3])):       # categorías repartidas por turnos, para equilibrarlas
                if not turno:
                    turno.extend(azar.sample(categorias, len(categorias)))
                elegidas.append(turno.popleft())
            frases = [frase(c) for c in elegidas]
            if azar.random() < 0.3:
                frases.insert(azar.randint(0, len(frases)), frase_negativa())
        partes = [azar.choice(INICIOS)]
        for f in frases:
            partes += f + [" "]
        texto, entidades = armar(partes)
        texto = texto.strip()

        variacion = azar.choice(list(VARIACIONES)) if azar.random() < 0.25 else ""
        if variacion:
            nuevo = VARIACIONES[variacion](texto, [(e["inicio"], e["fin"]) for e in entidades])
            assert len(nuevo) == len(texto), "una variación no debe cambiar las posiciones"
            texto = nuevo
        for e in entidades:
            e["texto"] = texto[e["inicio"]:e["fin"]]
        prompts.append({"texto": texto, "variacion": variacion, "negativo": negativo, "entidades": entidades})

    azar.shuffle(prompts)
    for n, p in enumerate(prompts, 1):
        p.update(id=f"P{n:03d}", grupo="desarrollo" if n <= DESARROLLO else "prueba")
    return categorias, prompts


def main():
    categorias, prompts = generar()
    conteo = {g: Counter(e["categoria"] for p in prompts if p["grupo"] == g for e in p["entidades"])
              for g in ("desarrollo", "prueba")}
    faltan = [c for c in categorias if conteo["prueba"][c] < MINIMO_EN_PRUEBA]
    if faltan:
        raise SystemExit(f"Categorías con menos de {MINIMO_EN_PRUEBA} apariciones en prueba: {faltan}")

    lineas = [json.dumps({k: p[k] for k in ("id", "grupo", "negativo", "variacion", "texto", "entidades")},
                         ensure_ascii=False) for p in prompts]
    contenido = "\n".join(lineas) + "\n"
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(contenido, encoding="utf-8", newline="\n")   # mismo archivo en Windows y en Linux

    print(f"{len(prompts)} prompts guardados en {SALIDA}")
    print("Huella del conjunto:", hashlib.sha256(contenido.encode("utf-8")).hexdigest()[:12])
    print(f"{'Categoría':<22}{'Desarrollo':>11}{'Prueba':>8}")
    for c in categorias:
        print(f"{c:<22}{conteo['desarrollo'][c]:>11}{conteo['prueba'][c]:>8}")
    negativos = sum(p["negativo"] for p in prompts)
    print(f"Sin datos sensibles: {negativos} ({negativos / len(prompts):.0%})")
    print("Variaciones:", dict(Counter(p["variacion"] or "ninguna" for p in prompts)))


if __name__ == "__main__":
    main()
