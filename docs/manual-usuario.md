# Manual de Usuario — Sistema Trending

Este manual explica cómo iniciar y operar el **Sistema Trending para Instagram** desde su interfaz web, desde la obtención de tendencias hasta la revisión final de calidad y la consulta del historial.

> [!IMPORTANT]
> **Alcance de publicación:** La fase **Publicar** realiza una **publicación simulada local**. Guarda el borrador y genera un registro de auditoría en la base de datos del equipo, pero **no publica contenido en una cuenta real de Instagram**.

---

## 1. Qué hace el sistema

El sistema automatiza la creación de propuestas de posts para Instagram en un flujo de **6 pasos visibles**:

1. **Descubrir:** Obtiene temas en tendencia desde Google Trends (o una lista local de respaldo si no hay conexión).
2. **Filtrar:** Descarta temas repetidos o ya utilizados y guarda los válidos.
3. **Elegir:** Selecciona automáticamente el primer tema válido disponible.
4. **Crear:** Genera el titular, el texto (*caption*), los hashtags y la imagen del post usando Inteligencia Artificial (o contenido de prueba en modo *dry-run*).
5. **Publicar:** Guarda el post en la base de datos local como borrador (`draft`) y permite cerrarlo como publicación simulada (`published_simulated`).
6. **Medir:** Audita el post generado mediante **8 verificaciones locales** y calcula un puntaje de calidad (`0%` a `100%`).

Además, cuenta con una vista de **Historial** para revisar corridas anteriores, filtrarlas y reutilizar temas ya registrados.

---

## 2. Cómo abrir la aplicación

### Requisitos previos
* Tener el proyecto instalado según la [Guía de Instalación](operations/installation.md) (o la [Guía paso a paso para Windows](windows-setup-guide.md)).
* Un navegador web moderno (Chrome, Firefox, Safari o Edge).
* *(Opcional)* Si vas a generar textos e imágenes reales con IA, el servicio **Spartan Provider** debe estar ejecutándose en tu equipo (puerto `20128`) y configurado en `.env`.

### Inicio en macOS / Linux
En la carpeta raíz del proyecto, ejecutá:
```bash
./run.sh
# o con Make:
make dev
```

### Inicio en Windows (PowerShell)
Levantá backend y frontend en dos terminales (ver detalle completo en [Guía Windows](windows-setup-guide.md)):
```powershell
# Terminal 1 (Backend)
.\.venv\Scripts\Activate.ps1
python -m uvicorn python_backend.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 (Frontend)
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

### Acceso desde el navegador
Abrí:
* **Dashboard principal:** `http://127.0.0.1:5173`
* **Historial de ejecuciones:** `http://127.0.0.1:5173/history.html`

Para detener los servidores en macOS/Linux, presioná `Ctrl + C` en la terminal.

---

## 3. Panel Principal (`index.html`)

La pantalla principal reúne el control de ejecución, el estado en tiempo real y la vista previa del último post.

### 3.1. Barra lateral, barra superior y tema visual
* **Navegación lateral (`Sidebar`):**
  * `Pipeline`: lleva al panel de ejecución.
  * `Historial`: abre la página [history.html](../frontend/history.html).
  * `Posts`: desplaza la vista hasta el panel **Post finalizado**.
  * `Run pipeline`: ejecuta directamente todos los pasos habilitados.
  * `Open outputs` / `Export report`: refrescan en pantalla el estado del pipeline, el estado de IA, la auditoría del último post y las métricas.
* **Barra superior (`Topbar`):**
  * `+ Run`: ejecuta directamente todo el flujo habilitado.
  * `☾` / `☀`: alterna entre **modo claro** y **modo oscuro** (la preferencia se guarda en el navegador).
  * `IA`: inicia la conexión OAuth con el proveedor `codex`.

> [!NOTE]
> Algunos elementos de la barra superior y del panel lateral en `index.html` (`Buscar`, `Alertas`, `Logs`, accesos `Panel` / `Nuevo post`, y los botones `M` y `➜` junto a `Correr selección`) funcionan como referencias visuales o anclas de sección sin acción propia en la vista principal. En la vista de **Historial**, en cambio, el buscador superior y `Logs` sí filtran y actualizan los datos.

---

### 3.2. Tarjetas de estado de las 6 fases
En la parte superior del área principal aparecen 6 tarjetas: **Descubrir**, **Filtrar**, **Elegir**, **Crear**, **Publicar** y **Medir**. Cada tarjeta muestra su estado actual:
* `pendiente`: todavía no se ejecutó en el ciclo actual.
* `ejecutando`: está en curso o forma parte de la corrida activa.
* `siguiente`: es el próximo paso sugerido.
* `completo`: finalizó correctamente.

---

### 3.3. Conexión de Inteligencia Artificial (Spartan Provider)
Dentro del panel del pipeline encontrarás la tarjeta **Conexión IA**:

| Estado mostrado | Significado | Qué hacer |
|---|---|---|
| `checking` | Verificando conexión con Spartan Provider. | Esperar unos segundos. |
| `IA conectada` | Al menos un proveedor (Codex o Gemini) está autenticado. | Ya podés ejecutar **Crear** con contenido real (si `AI_DRY_RUN=false`). |
| `reconectar` | Spartan está activo pero requiere autenticación OAuth. | Hacé clic en **Conectar Codex** o **Conectar Gemini** y completá el acceso en la pestaña nueva. |
| `pendiente` | Sin estado de conexión confirmado todavía. | Hacé clic en **Conectar Codex** / **Conectar Gemini** o en **Inspeccionar**. |
| `sin conexión` | No se pudo contactar con Spartan Provider (`127.0.0.1:20128`). | Levantá Spartan Provider si querés IA real, o trabajá en modo offline (`AI_DRY_RUN=true`). |

Al hacer clic en **Conectar Codex** o **Conectar Gemini**, el navegador abre una pestaña externa para autenticar y consulta automáticamente cada 3 segundos hasta confirmar la conexión.

---

### 3.4. Cómo ejecutar el pipeline

Podés correr el flujo completo o solo los pasos que necesites:

#### Opción A: Ejecutar todo de una sola vez
* Hacé clic en **`+ Run`** (arriba a la derecha) o **`Run pipeline`** (abajo a la izquierda). Esto inicia de inmediato la secuencia completa (`Descubrir > Filtrar > Elegir > Crear > Publicar > Medir`).
* También podés usar **`Ejecutar todo`**: este botón **selecciona** todos los pasos disponibles; luego hacé clic en **`Correr selección`** para iniciar la ejecución.

#### Opción B: Ejecutar pasos puntuales
1. Hacé clic sobre cada botón de paso (**1 Descubrir** a **6 Medir**) para activarlo o desactivarlo.
2. Verificá debajo la etiqueta `Seleccionado: ...`.
3. Hacé clic en **`Correr selección`**.

#### Detener una ejecución en curso
Mientras el pipeline está corriendo, el botón **`Correr selección`** cambia a **`Detener flujo`**.
* Al presionarlo, la interfaz cancela la petición del navegador y envía la orden de detención al backend.

#### Reiniciar selección y estado
* Hacé clic en **`Seleccionar pasos`** para desmarcar todos los pasos y reiniciar el estado activo del pipeline en el servidor (`idle`). Esto también te permite salir del *modo reutilización* si venías desde el historial.

#### Actualizar vista (`Inspeccionar`)
* Hacé clic en **`Inspeccionar`** para recargar el estado actual del pipeline, el estado de la IA, el último post y su puntaje de calidad.

---

### 3.5. Seguimiento en `Progreso actual`
A la derecha del constructor de flujo verás el panel **Progreso actual**, con:
* **Insignia de estado global:** `idle`, `running`, `draft`, `completed`, `cancelled` o `error`.
* **Metadatos:** versión del estado, identificador corto de sesión (`Sesión xxxxxxxx`) y próximo paso.
* **Lista numerada de pasos:**
  * Número (`1`–`6`): paso pendiente.
  * Animación activa: paso en ejecución actual.
  * `✓`: paso completado correctamente.
  * `~`: paso completado en modo borrador (`draft`) usando respaldo (*fallback*).
  * `!`: paso detenido por error o cancelación.

---

### 3.6. Panel `Post finalizado` y `Calidad local`
Al bajar hasta la sección **Post finalizado** (o hacer clic en `Posts` en el menú), podés revisar el resultado generado:

* **Vista previa:** muestra la imagen generada (si `AI_IMAGE_ENABLED=true` y se generó correctamente), el texto (*caption*) y los *hashtags*.
* **Datos de auditoría:** ID del `post`, `tema`, ruta de `imagen` y `log` de publicación.
* **Botones de acción:**
  * **`Finalizar publicación falsa`:** si el post activo está en `draft` y tiene imagen, ejecuta la simulación de publicación, genera el registro en `publication_logs` y marca el tema como usado (`used = 1`).
  * **`Actualizar auditoría`:** vuelve a consultar el último post y sus métricas.

> [!TIP]
> Si ejecutás el paso **Medir** desde el constructor de flujo mientras el post activo está en `draft` (con imagen), el dashboard cierra automáticamente la publicación simulada antes de calcular el puntaje.

* **Tarjeta `Calidad local`:** muestra el porcentaje global (`0%` a `100%`) y el detalle de las **8 comprobaciones**:
  1. Post publicado en modo simulado
  2. Imagen asociada al post
  3. Archivo de imagen disponible
  4. Caption listo
  5. Hashtags presentes
  6. Log de publicación creado
  7. Log confirma simulación exitosa
  8. Tema marcado como usado

---

## 4. Historial de Ejecuciones (`history.html`)

Hacé clic en **Historial** en la barra lateral para abrir `http://127.0.0.1:5173/history.html`.

### 4.1. Resumen superior
Muestra 4 tarjetas con el estado general:
* **corridas:** cantidad de ejecuciones registradas en la base de datos.
* **último estado:** estado e ID corto de la corrida más reciente.
* **steps OK:** cantidad de fases completadas sobre 6 (por ejemplo, `6/6`).
* **calidad:** puntaje porcentual de la última auditoría local.

### 4.2. Filtrar y buscar corridas
En el panel izquierdo (**Corridas recientes**, hasta 50 resultados):
* Filtrá por rango de fechas con **`Desde`** y **`Hasta`**, o por texto con **`Tema`**, y presioná **`Aplicar`**.
* Usá **`Limpiar`** para quitar todos los filtros y recargar la lista.
* También podés escribir en el buscador de la barra superior y presionar `Enter` para filtrar por tema, o pulsar **`Actualizar`** / **`Logs`** para refrescar.

### 4.3. Ver el detalle de una corrida
Al hacer clic en cualquier corrida de la lista izquierda, el panel derecho muestra:
* **Línea de tiempo (6 pasos):** qué pasos quedaron completos, cuál está actual y cuáles pendientes.
* **Evidencia correlacionada:** `post`, `imagen`, `publicación` (log) y `auditoría` pertenecientes exclusivamente a esa corrida.

### 4.4. Reutilizar un tema histórico
Si la corrida seleccionada tiene un tema asociado, aparece el botón **`Reutilizar tema`**. El flujo funciona en **dos clics por seguridad**:

1. **Primer clic:** el botón cambia a **`Confirmar reutilización`** y muestra un aviso indicando que se abrirá una rama nueva con **Crear** seleccionado (sin ejecutar todavía el pipeline).
2. **Segundo clic:** prepara el estado en el backend y te redirige automáticamente al Dashboard (`index.html?reuse_topic=ID#pipeline`).

En el Dashboard en **modo reutilización**:
* Los pasos **Descubrir**, **Filtrar** y **Elegir** quedan deshabilitados (el tema ya fue elegido).
* **Crear** aparece preseleccionado; también podés activar **Publicar** y **Medir** (o usar **`Ejecutar reutilización`** para seleccionar los tres).
* Hacé clic en **`Correr selección`** para generar un nuevo post sobre ese tema.
* Si querés abandonar la reutilización y empezar desde cero, hacé clic en **`Seleccionar pasos`**.

---

## 5. Preguntas frecuentes y solución de problemas

### El pipeline terminó en estado `draft` en lugar de `completed`
Ocurre cuando algún paso usó un mecanismo de respaldo (*fallback*) o faltó un requisito:
* No había conexión a Google Trends (se usaron temas locales de respaldo).
* `AI_DRY_RUN=true` en `.env` (modo offline) o Spartan Provider no estaba disponible.
* `AI_IMAGE_ENABLED=false` (no se generó imagen).
* Falta cerrar la publicación simulada en **Post finalizado**.

Revisá la lista **Calidad local** para ver qué verificación quedó pendiente, o consultá [troubleshooting.md](operations/troubleshooting.md).

### No aparece ninguna imagen en `Post finalizado`
Verificá que en el archivo `.env` estén configurados `AI_DRY_RUN=false` y `AI_IMAGE_ENABLED=true`, que Spartan Provider esté levantado y autenticado, y volvé a correr **Crear**.

### Error al intentar iniciar o reutilizar porque "el pipeline ya está ejecutándose"
* Si hay una corrida activa en pantalla, usá el botón **`Detener flujo`**.
* Si cerraste la pestaña durante una ejecución y el estado quedó trabado en `running`, hacé clic en **`Seleccionar pasos`** para reiniciar el estado, o ejecutá en terminal `make state-reset`.

### El navegador muestra error de conexión con la API
Verificá que el backend FastAPI esté corriendo en `http://127.0.0.1:8000` (en macOS/Linux con `./run.sh` o `make dev`; en Windows con `uvicorn`).
