> La versión de referencia es la inglesa ([usage-gui.md](usage-gui.md)); esta traducción la sigue.

# Uso de la aplicación de escritorio (Windows 10/11)

Inicie **RV HashInv** desde el menú Inicio (instalador) o haga doble clic en `rv-hashinv-gui.exe` (zip portable).
No hace falta instalar ningún otro programa; la aplicación también funciona en máquinas virtuales sin controlador
gráfico (renderizado por software).

![Ventana principal](images/gui-main.png)

## Cómo usar (ayuda en la aplicación)

El botón **Cómo usar** (barra superior, a la derecha) abre un panel sobre la ventana: para qué sirve, los pasos en
orden, una tabla de cada campo y botón (su etiqueta tal como se ve, qué significa, si es obligatorio y, si es
opcional, su valor por defecto, qué escribir, qué lo hace no válido), qué escribe la ejecución y dónde, y la ruta de la
guía completa en la carpeta de instalación (`docs\quick-guide.es.md`, en el idioma de la interfaz). **Cerrar** o
Escape lo cierra. En el formulario, los campos obligatorios terminan en ` *`, y al pasar el ratón sobre un campo se ve
el mismo significado. Abrir y cerrar el panel queda registrado con sus demás elecciones (`ui_help_opened`,
`ui_help_guide_opened`, `ui_help_closed`). El mismo texto, generado desde los mismos datos, está en
[quick-guide.es.md](quick-guide.es.md) ("Ayuda en la aplicación").

```mermaid
flowchart LR
    B["Cómo usar<br/>(barra superior)"] --> P["Panel de ayuda"]
    P --> S["para qué sirve · pasos"]
    P --> F["tabla de campos<br/>etiqueta · significado · obligatorio/defecto · qué escribir · no válido si"]
    P --> O["salidas<br/>logs + informes o runs/TOOL/RUN-ID"]
    P --> G["docs\quick-guide*.md<br/>en la carpeta de instalación"]
    D[("i18n/LANG.json<br/>sección help")] --> P
    D --> Q["tablas de la guía rápida<br/>(generadas, probadas)"]
    D --> T["texto al pasar el ratón y * en<br/>los campos obligatorios"]
```

El recorrido de carpetas omite los enlaces simbólicos, las uniones (junctions) y los archivos especiales. La advertencia y el informe estadístico muestran la cantidad. La aplicación enumera hasta tres ejemplos y `audit.jsonl` registra cada entrada omitida. Durante una ejecución, la ventana ignora los archivos y carpetas que se suelten en ella y muestra un aviso. Si el proceso de trabajo se detiene de forma inesperada, la aplicación marca la ejecución como fallida. Su carpeta está incompleta.

## Flujo de trabajo

```mermaid
flowchart TD
    A["1 · Evidencia<br/>Agregar archivos… / Agregar carpeta… / arrastrar y soltar / escribir una ruta"] --> B
    B["2 · Algoritmos de hash<br/>marque 1 o 2 (una tercera casilla queda desactivada)"] --> C
    C["3 · Informes<br/>idioma · carpeta de salida · perito · ID del caso"] --> D
    D["Iniciar revisión"] --> E{"En curso"}
    E -->|barra de progreso, transcurrido, restante| E
    E -->|Cancelar| F["Informes parciales + run_cancelled en el log"]
    E -->|terminado| G["Abrir informe · Abrir carpeta de logs"]
```

## La ventana

| Zona | Qué hace |
| --- | --- |
| **1. Evidencia** | *Agregar archivos…* y *Agregar carpeta…* abren los selectores de Windows. También puede arrastrar archivos o carpetas a la ventana (o al icono de `rv-hashinv-gui.exe` antes de que arranque), o pegar una ruta y pulsar Enter. *Incluir subcarpetas* está activada por defecto. Quite una entrada con **x**. |
| **2. Algoritmos de hash** | Marque uno o dos. Con dos marcados, los demás se desactivan; no se puede desmarcar el último. |
| **3. Informes** | Idioma (English, Español, Français o los tres; el de la interfaz hasta que elija otro), carpeta de salida (nunca dentro de una carpeta de evidencia), nombre del perito (por defecto su usuario de Windows), ID del caso opcional. |
| **4. Confianza** | *Sello de tiempo confiable*: *Solicitarlo (envía solo un hash al servidor de abajo)*, activado por defecto; *Dirección de la TSA* se puede editar, *Certificate…* para elegir su `.p12`/`.pfx` y su contraseña (solo en memoria, nunca se registra) para firmar cada PDF, y *Jurisdicción* (Colombia / Francia) para el formato de custodia. |
| **Idioma de la interfaz** | Selector arriba a la derecha: English, Español, Français. Cambia todas las etiquetas de inmediato; es independiente del idioma de los informes. |
| **Iniciar revisión / Cancelar** | Iniciar se habilita en cuanto se agrega evidencia. Durante una ejecución los ajustes quedan bloqueados y el botón pasa a ser *Cancelar*. Cerrar la ventana durante una ejecución también la cancela: la ventana sigue abierta hasta completar los informes parciales y el registro de auditoría (una solicitud de sello de tiempo pendiente puede tardar hasta 15 segundos, y un archivo en un almacenamiento que no responde, más). Si la propia ejecución falla o no se puede completar el registro del caso, se muestra el error y hay que cerrar la ventana otra vez. |
| **Progreso** | Barra por bytes procesados, `archivos hechos / total`, tiempo transcurrido (siempre en movimiento) y tiempo restante estimado. Debajo se muestra el archivo que se está leyendo. |
| **Resultado** | Conteos por severidad, cada hallazgo de severidad alta y media con su archivo, el estado del sello de tiempo y la carpeta de logs, **Abrir informe** (página de estadísticas en su idioma) y **Abrir carpeta de logs**. |

## Carpeta del caso

Complete **Carpeta del caso** en la sección 1 para trabajar dentro de una carpeta compartida del caso (ver
[case-folder.md](case-folder.md), en inglés). Para una carpeta nueva, complete también **ID del caso** (y la
jurisdicción del formato de custodia): se escriben una sola vez en `case.json`. Mientras haya una carpeta del caso,
la **Carpeta de salida** muestra `<case>/runs/rv-hashinv/<RUN-ID>` y no se puede editar, y puede iniciar sin agregar
evidencia (se examina cada elemento registrado). Tras la ejecución, el panel de resultado lista el **ID de evidencia**
de cada elemento (E0001…) y su estado (registrado, verificado, no coincide, no está en el registro). El cambio se
audita como `ui_case_dir_changed`.

RV Hub abre la aplicación con la carpeta del caso ya completada: `rv-hashinv-gui.exe --case-dir <CASE> [FILES...]` (o
`--case-dir=<CASE>`). El log de auditoría empieza entonces con `ui_case_dir_from_launcher` (la ruta y `at_utc`); un
`--case-dir` sin carpeta se ignora, se indica en la ventana y se registra como `ui_launch_argument_ignored`.

## Lo que registra la GUI

Sus elecciones forman parte del registro de la evidencia. Antes de que empiece la ejecución, la GUI las escribe en el
log de auditoría:

| Acción | Registrada como |
| --- | --- |
| Agregar / quitar evidencia | `ui_input_added`, `ui_input_removed` |
| Cambiar la selección de hash | `ui_hash_selection_changed` |
| Cambiar idioma / subcarpetas | `ui_language_changed`, `ui_recursive_changed` |
| Abierta por RV Hub con `--case-dir` | `ui_case_dir_from_launcher`, `ui_case_dir_changed` (o `ui_launch_argument_ignored`) |
| Pulsar Iniciar | `ui_start_clicked` (ajustes finales) |
| Pulsar Cancelar | `item_cancelled`, `run_cancelled` |
| Cerrar la ventana durante una ejecución | `run_cancelled` si aún se procesaban archivos, y después `run_finished` |

Los errores durante la ejecución aparecen en **Advertencias** y en el log como `item_error`.
Los mensajes de validación mostrados *antes* de una ejecución (p. ej. "Add at least one file or folder") no se
registran, porque todavía no existe ninguna ejecución y, por tanto, ningún log.

## Mismos resultados que la línea de comandos

La GUI llama al mismo motor que `rv-hashinv scan`. Una ejecución en la GUI con la misma evidencia, los mismos
algoritmos y el mismo idioma da hashes y hallazgos idénticos; `environment.json` registra `"frontend": "gui"` y los
ajustes usados.
