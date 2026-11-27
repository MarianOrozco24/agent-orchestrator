---
tags: [herramienta, mcp]
---
# correr_tests

Corre los tests del proyecto y devuelve **solo un resumen**: la línea final y los errores clave, hasta ~2.500 caracteres. Lo usa el [[Ejecutor de tareas (Sonnet)]] en lugar de Bash.

| Parámetro | Qué es |
|---|---|
| `raiz_proyecto` | Ruta absoluta |
| `comando` | Opcional; si no va, lo detecta (pytest, npm test, go test, cargo test) |
| `timeout_seg` | Por defecto 600 |

## Ejemplo de salida
```
FALLARON (exit 1) | `python -m pytest -q --tb=short` | 0.4s
4 failed, 9 passed in 0.05s
E   AssertionError: assert False is True
FAILED tests/test_textutils.py::test_es_palindromo[...]
```

## Seguridad
- Solo acepta comandos que empiecen con un runner conocido: pytest, npm test, dbt test/build, go test, cargo test, ruff, etc. Se pueden sumar otros con `TESTS_PREFIJOS_EXTRA`.
- Rechaza `; & | $ < >` y comillas invertidas, para que no se encadenen comandos ([[Seguridad]]).

Lo que no se lee de la salida se registra como **entrada evitada** en [[Costos y medición]].
