---
tags: [reglas]
---
# Seguridad

- **Escritura acotada:** [[delegar_codigo]] solo escribe los archivos de `archivos_salida`, y siempre dentro de `raiz_proyecto`. Las rutas como `../` se rechazan.
- **Tests acotados:** [[correr_tests]] solo acepta runners conocidos y no permite encadenar ni redirigir comandos.
- **Key fuera del repo:** vive en `~/.agent-orchestator/.env`. Nunca se sube a git.
- **Código sensible:** el [[Ejecutor de tareas (Sonnet)]] lee completo todo lo que toque credenciales, borrado de datos, SQL armado con strings o red.
- **Los workers no ven la conversación:** solo los archivos que se les pasan. No les pases secretos en `archivos_contexto`.
