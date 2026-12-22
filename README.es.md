<div align="center">

# Embed AI Assistant

**Una skill de Claude que pone un asistente de IA dentro de tu app.**<br>
Funciona con la cuenta de IA de cada usuario y actúa con las herramientas de tu propia app.

[Instalar](#instalar) · [Probar el ejemplo](#probar-el-ejemplo) · [Qué IAs](#qué-ias) · [Límites](#límites) · [English](README.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark.png">
  <img src="assets/light.png" width="820" alt="Una app de tareas. En su chat, el asistente agregó dos tareas y pide permiso antes de borrar otra.">
</picture>

</div>

Le pides a Claude que agregue un asistente a tu app. La skill lo guía para elegir las herramientas y le da un kit probado para todo lo demás. Tus usuarios conectan la IA que ya tienen y piden las cosas con sus palabras. El asistente las hace dentro de la app.

## Qué trae

- **Acciones reales.** Una herramienta es una función de Python con tipos. El asistente llama al mismo código que tus botones.
- **La IA de cada uno.** ChatGPT, GitHub Copilot, Claude, Gemini, un modelo local o cualquier API compatible con OpenAI. Se puede cambiar a mitad de una conversación.
- **Permiso cuando importa.** Marca una herramienta con `confirm` y tu app pregunta antes. El modelo no se lo puede saltar.
- **Un chat que aguanta.** Si recargas la página a mitad de una respuesta, sigue. Detener funciona. Las conversaciones sobreviven a un reinicio.
- **Un panel para cualquier página.** Un componente web sin dependencias ni compilación, con tus colores, tu idioma y modo oscuro.

## Instalar

En Claude Code:

```
/plugin marketplace add JuanBenatuil/embed-ai-assistant
/plugin install embed-ai-assistant@embed-ai-assistant
```

O copia la skill a mano:

```bash
git clone https://github.com/JuanBenatuil/embed-ai-assistant
mkdir -p ~/.claude/skills
cp -r embed-ai-assistant/skills/embed-ai-assistant ~/.claude/skills/
```

Después abre tu proyecto y pide:

> Agrega un asistente de IA a esta app. Tiene que crear, editar y buscar facturas, y preguntarme antes de enviar una.

## Probar el ejemplo

Una app de tareas con cinco herramientas, toda en [un archivo](examples/todo-app/app.py).

```bash
git clone https://github.com/JuanBenatuil/embed-ai-assistant
cd embed-ai-assistant/examples/todo-app
pip install -r requirements.txt
python app.py
```

Abre http://127.0.0.1:8000, conecta una IA y pide algo. Los programas de las IAs son pesados, así que la instalación demora.

## Qué IAs

| IA | Cómo se conecta el usuario | Probada con el programa real | Probada con una cuenta real |
|---|---|:---:|:---:|
| Codex | Cuenta de ChatGPT | ✅ | Todavía no |
| GitHub Copilot | Cuenta de GitHub, también con el plan gratis | ✅ | Todavía no |
| Claude | Clave de API | ✅ | Todavía no |
| Gemini (beta) | Cuenta de Google, en el CLI de Antigravity | Todavía no | Todavía no |
| Cualquier API compatible con OpenAI | Clave de API, o ninguna si el modelo es local | Servidor simulado | Todavía no |

"Programa real" significa el software del proveedor con un modelo simulado. Usa una herramienta, responde, retoma después de un reinicio y se detiene.

Cada proveedor decide quién puede usar sus cuentas. Hay dos reglas que conviene saber antes de empezar:

- **Claude** va con clave de API. Anthropic no permite que las apps ofrezcan iniciar sesión con un plan Pro o Max. Para una app que usas solo tú, el Agent SDK puede funcionar con tu propio login de Claude Code. [Cómo activarlo y qué dice la regla](skills/embed-ai-assistant/references/providers.md#with-a-pro-or-max-plan-for-your-own-app-only).
- Los planes de **ChatGPT** sirven para proyectos personales locales, código abierto y algunas apps privadas. Las apps pagadas o alojadas en un servidor tienen que pedirle permiso antes a OpenAI.

Los detalles y enlaces, revisados en diciembre de 2026, están en [providers.md](skills/embed-ai-assistant/references/providers.md).

## Límites

- Está hecha para **apps que corren en el computador del usuario**, para una persona o un equipo chico. Un sitio público con muchos usuarios necesita más trabajo, descrito en [adapting.md](skills/embed-ai-assistant/references/adapting.md).
- El asistente solo hace lo que hacen tus herramientas. Escribirlas bien es el trabajo de verdad, y [tools.md](skills/embed-ai-assistant/references/tools.md) explica cómo.
- El kit es para Python y FastAPI. Las apps en otros lenguajes lo pueden usar como un servicio pequeño al lado.
- Codex y Copilot usan APIs experimentales, por eso sus versiones están fijas.

## Licencia

[MIT](LICENSE). Proyecto independiente, sin relación con OpenAI, GitHub, Anthropic ni Google.
