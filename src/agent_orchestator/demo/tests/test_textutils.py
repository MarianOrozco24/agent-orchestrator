"""Especificacion de textutils. El worker tiene que hacer pasar estos tests."""
import pytest

from textutils import contar_palabras, es_palindromo, slugify


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Hola Mundo", "hola-mundo"),
        ("  Año Nuevo en Mendoza!  ", "ano-nuevo-en-mendoza"),
        ("Python---es   genial", "python-es-genial"),
        ("Ñandú & Cía.", "nandu-cia"),
        ("", ""),
    ],
)
def test_slugify(texto, esperado):
    assert slugify(texto) == esperado


def test_contar_palabras_basico():
    assert contar_palabras("el perro y el gato") == {"el": 2, "perro": 1, "y": 1, "gato": 1}


def test_contar_palabras_ignora_mayusculas_y_puntuacion():
    assert contar_palabras("Hola, hola. HOLA!") == {"hola": 3}


def test_contar_palabras_vacio():
    assert contar_palabras("   ") == {}


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Neuquén", True),
        ("Anita lava la tina", True),
        ("¿Acaso hubo búhos acá?", True),
        ("Mendoza", False),
        ("", True),
    ],
)
def test_es_palindromo(texto, esperado):
    assert es_palindromo(texto) is esperado
